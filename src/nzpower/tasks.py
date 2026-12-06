"""Ingestion units of work.

Each function is one idempotent extract-and-load step. The Airflow DAGs call
these, and so does the CLI (``python -m nzpower``), so the whole pipeline can
be run and debugged without Airflow.
"""

from __future__ import annotations

import logging
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

from nzpower import emi, http, openmeteo
from nzpower.config import WEATHER_POINTS
from nzpower.warehouse import connect, load_nsp, load_prices, load_storage, load_wide_tp_file, upsert_weather

log = logging.getLogger(__name__)


def month_start(d: date) -> date:
    return d.replace(day=1)


def add_months(d: date, n: int) -> date:
    y, m = divmod(d.month - 1 + n, 12)
    return date(d.year + y, m + 1, 1)


def months(start: date, end: date) -> list[date]:
    """First days of every month in [start, end)."""
    out, m = [], month_start(start)
    while m < end:
        out.append(m)
        m = add_months(m, 1)
    return out


def _download_and_load(path: str, load) -> int:
    tmp = http.download(emi.url(path))
    try:
        with connect() as con:
            return load(con, tmp)
    finally:
        Path(tmp).unlink(missing_ok=True)


# --------------------------------------------------------------------------
# Prices
# --------------------------------------------------------------------------


def ingest_monthly_prices(month: date) -> int:
    """Final prices for every node and trading period of one month."""
    path = emi.monthly_prices_path(month)
    return _download_and_load(path, lambda con, f: load_prices(con, f, "F", path))


def ingest_recent_prices(days: int = 14) -> int:
    """Daily price files for the last ``days`` days: final where published, interim otherwise.

    Re-loading the whole window every day is what picks up revisions: a day
    first loaded as interim is replaced by its final file once that exists.
    """
    today = datetime.now(UTC).date()
    since = today - timedelta(days=days)
    # List by month prefix (".../FinalEnergyPrices/202612") so the listing only
    # returns the root folder's recent daily files, not years of archives.
    names = []
    for m in months(since, today + timedelta(days=1)):
        names += emi.list_blobs(f"{emi.PRICES_DIR}/{m:%Y%m}")
    files = emi.pick_daily_price_files(names, since)
    total = 0
    for f in files:
        total += _download_and_load(f.path, lambda con, tmp, f=f: load_prices(con, tmp, f.status, f.path))
    log.info("recent prices: %d files, %d rows", len(files), total)
    return total


# --------------------------------------------------------------------------
# Generation and demand (monthly files, published about five weeks after month end)
# --------------------------------------------------------------------------


def ingest_monthly_market(month: date) -> int:
    """Generation by plant and grid exports (demand) for one month, if published."""
    total = 0
    for table, path in (
        ("raw.emi_generation", emi.generation_path(month)),
        ("raw.emi_grid_export", emi.grid_export_path(month)),
    ):
        try:
            total += _download_and_load(path, lambda con, f, t=table, p=path: load_wide_tp_file(con, t, f, p))
        except http.NotFound:
            log.warning("%s not published yet", path)
    return total


def ingest_month(month: date) -> int:
    """Everything EMI publishes per month: the unit of the historical backfill."""
    month = month_start(month)
    try:
        n = ingest_monthly_prices(month)
    except http.NotFound:
        log.warning("no monthly price file for %s yet; the daily DAG covers recent days", month)
        n = 0
    return n + ingest_monthly_market(month)


def ingest_recent_market(n_months: int = 3) -> int:
    """Re-load the last few months of generation and demand to pick up revisions."""
    this_month = month_start(datetime.now(UTC).date())
    return sum(ingest_monthly_market(add_months(this_month, -k)) for k in range(1, n_months + 1))


# --------------------------------------------------------------------------
# Reference data and hydro storage
# --------------------------------------------------------------------------


def ingest_nodes() -> int:
    """The latest network supply points table (node names, regions, coordinates)."""
    path = emi.latest_nsp_path(emi.list_blobs(f"{emi.NSP_DIR}/"))
    return _download_and_load(path, lambda con, f: load_nsp(con, f, path))


def ingest_hydro_storage() -> int:
    """Daily storage per hydro lake from the newest Hydrological Modelling Dataset release."""
    files = emi.pick_storage_files(emi.list_blobs(f"{emi.HMD_DIR}/3_StorageAndSpill_"))
    total = 0
    for f in files:

        def load(con, tmp, f=f):
            return load_storage(con, tmp, f.lake_code, f.island, f.lake_name, f.release)

        total += _download_and_load(f.path, load)
    return total


# --------------------------------------------------------------------------
# Weather
# --------------------------------------------------------------------------


def ingest_weather_archive(start: date, end: date) -> int:
    """ERA5 reanalysis for UTC dates [start, end], one request per point and year."""
    rows: list[dict] = []
    for point in WEATHER_POINTS:
        chunk = start
        while chunk <= end:
            chunk_end = min(date(chunk.year, 12, 31), end)
            rows += openmeteo.fetch_archive(point, chunk, chunk_end)
            chunk = chunk_end + timedelta(days=1)
    with connect() as con:
        return upsert_weather(con, rows)


def ingest_weather_recent(archive_days: int = 14) -> int:
    """Recent reanalysis plus the live forecast (last week and next three days)."""
    today = datetime.now(UTC).date()
    n = ingest_weather_archive(today - timedelta(days=archive_days), today - timedelta(days=1))
    rows: list[dict] = []
    for point in WEATHER_POINTS:
        rows += openmeteo.fetch_forecast(point)
    with connect() as con:
        return n + upsert_weather(con, rows)


# --------------------------------------------------------------------------
# Whole-history load without Airflow
# --------------------------------------------------------------------------


def backfill(start: date, end: date) -> None:
    """Load months [start, end) of EMI data and the matching weather, then reference data."""
    ingest_nodes()
    ingest_hydro_storage()
    for m in months(start, end):
        log.info("backfilling %s", m)
        ingest_month(m)
    ingest_weather_archive(start, min(end, datetime.now(UTC).date()) - timedelta(days=1))
    ingest_recent_prices()
    ingest_weather_recent()

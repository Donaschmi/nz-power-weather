"""DuckDB raw layer: DDL plus idempotent loads.

The raw schema is "land what the source said": columns are renamed to
snake_case and typed, nothing else. Reshaping (the wide TP1..TP50 files),
time zones, units and joins all live in dbt.

Two load patterns, both safe to re-run:

* **Partition overwrite** for EMI files. A file is the source's complete
  statement about some trading dates, so we delete those dates and insert the
  file in one transaction. A revised file replaces the old rows entirely,
  including rows that disappeared from it (an upsert would leave those behind).
* **Upsert** (``INSERT OR REPLACE`` on the primary key) for Open-Meteo, where
  overlapping windows return the same hours again.
"""

from __future__ import annotations

import csv
import json
import logging
import tempfile
from collections.abc import Sequence
from contextlib import contextmanager
from datetime import UTC, date, datetime
from pathlib import Path

import duckdb

from nzpower import nztm
from nzpower.config import warehouse_path

log = logging.getLogger(__name__)

TP_COLS = ", ".join(f"tp{i} DOUBLE" for i in range(1, 51))

DDL = f"""
CREATE SCHEMA IF NOT EXISTS raw;

CREATE TABLE IF NOT EXISTS raw.emi_final_prices (
    trading_date      DATE     NOT NULL,  -- NZ local date
    trading_period    SMALLINT NOT NULL,  -- 1..50, half hours from local midnight
    poc               VARCHAR  NOT NULL,  -- grid node (point of connection)
    price_nzd_mwh     DOUBLE   NOT NULL,
    price_status      VARCHAR  NOT NULL,  -- F = final, I = interim
    source_file       VARCHAR  NOT NULL,
    _loaded_at        TIMESTAMP NOT NULL,
    PRIMARY KEY (trading_date, trading_period, poc)
);

CREATE TABLE IF NOT EXISTS raw.emi_generation (
    trading_date  DATE    NOT NULL,
    site_code     VARCHAR,
    poc_code      VARCHAR NOT NULL,
    nwk_code      VARCHAR,
    gen_code      VARCHAR NOT NULL,
    fuel_code     VARCHAR,
    tech_code     VARCHAR,
    {TP_COLS},                          -- kWh per trading period
    source_file   VARCHAR NOT NULL,
    _loaded_at    TIMESTAMP NOT NULL
);

CREATE TABLE IF NOT EXISTS raw.emi_grid_export (
    trading_date     DATE    NOT NULL,
    poc              VARCHAR NOT NULL,
    nwk_code         VARCHAR,
    generation_type  VARCHAR,
    trader           VARCHAR,
    unit_measure     VARCHAR,
    flow_direction   VARCHAR,
    status           VARCHAR,             -- F final, E estimated (revised later)
    {TP_COLS},                            -- kWh per trading period
    source_file      VARCHAR NOT NULL,
    _loaded_at       TIMESTAMP NOT NULL
);

CREATE TABLE IF NOT EXISTS raw.emi_network_supply_points (
    current_flag     INTEGER,
    nsp              VARCHAR NOT NULL,
    poc              VARCHAR NOT NULL,
    network_participant VARCHAR,
    description      VARCHAR,
    nztm_easting     DOUBLE,
    nztm_northing    DOUBLE,
    latitude         DOUBLE,              -- converted from NZTM on load
    longitude        DOUBLE,
    region_id        INTEGER,
    region           VARCHAR,
    zone             VARCHAR,
    island           VARCHAR,
    start_date       DATE,
    end_date         DATE,
    source_file      VARCHAR NOT NULL,
    _loaded_at       TIMESTAMP NOT NULL
);

CREATE TABLE IF NOT EXISTS raw.emi_hydro_storage (
    lake_code          VARCHAR NOT NULL,
    island             VARCHAR NOT NULL,
    lake_name          VARCHAR NOT NULL,
    observed_date      DATE    NOT NULL,
    observed_time      VARCHAR NOT NULL,
    lake_level_m       DOUBLE,
    active_storage_mm3 DOUBLE,             -- millions of cubic metres
    contingent_storage_mm3 DOUBLE,
    quality_code       INTEGER,
    release            VARCHAR NOT NULL,   -- dataset release, e.g. 20251231
    _loaded_at         TIMESTAMP NOT NULL,
    PRIMARY KEY (lake_code, observed_date, observed_time)
);

CREATE TABLE IF NOT EXISTS raw.openmeteo_weather (
    point_id             VARCHAR   NOT NULL,
    source               VARCHAR   NOT NULL,  -- archive | forecast
    valid_at             TIMESTAMP NOT NULL,  -- UTC, end of the hour for precipitation
    temperature_2m       DOUBLE,
    wind_speed_10m       DOUBLE,
    wind_speed_100m      DOUBLE,
    precipitation        DOUBLE,
    shortwave_radiation  DOUBLE,
    _loaded_at           TIMESTAMP NOT NULL,
    PRIMARY KEY (point_id, source, valid_at)
);
"""

RAW_TABLES = (
    "raw.emi_final_prices",
    "raw.emi_generation",
    "raw.emi_grid_export",
    "raw.emi_network_supply_points",
    "raw.emi_hydro_storage",
    "raw.openmeteo_weather",
)


@contextmanager
def connect(path: Path | str | None = None):
    path = Path(path or warehouse_path())
    path.parent.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect(str(path))
    try:
        con.execute(DDL)
        yield con
    finally:
        con.close()


def _now() -> datetime:
    return datetime.now(UTC).replace(tzinfo=None)


@contextmanager
def _transaction(con: duckdb.DuckDBPyConnection):
    con.execute("BEGIN TRANSACTION")
    try:
        yield
        con.execute("COMMIT")
    except Exception:
        con.execute("ROLLBACK")
        raise


def _header(path: Path) -> list[str]:
    with open(path, encoding="utf-8-sig", newline="") as fh:
        return next(csv.reader(fh))


# --------------------------------------------------------------------------
# EMI final prices
# --------------------------------------------------------------------------


def load_prices(con: duckdb.DuckDBPyConnection, path: Path, status: str, source_file: str) -> int:
    """Replace the trading dates in ``path`` with its rows.

    Interim prices never overwrite final ones: if a date already has final
    prices, an interim file for it is ignored.
    """
    con.execute(
        """
        CREATE OR REPLACE TEMP TABLE _prices AS
        SELECT TradingDate AS trading_date, TradingPeriod AS trading_period,
               PointOfConnection AS poc, DollarsPerMegawattHour AS price_nzd_mwh
        FROM read_csv(?, header = true, columns = {
            'TradingDate': 'DATE', 'TradingPeriod': 'SMALLINT',
            'PointOfConnection': 'VARCHAR', 'DollarsPerMegawattHour': 'DOUBLE'})
        """,
        [str(path)],
    )
    if status == "I":
        con.execute(
            """
            DELETE FROM _prices WHERE trading_date IN (
                SELECT DISTINCT trading_date FROM raw.emi_final_prices WHERE price_status = 'F')
            """
        )
    n = con.execute("SELECT count(*) FROM _prices").fetchone()[0]
    with _transaction(con):
        con.execute(
            "DELETE FROM raw.emi_final_prices "
            "WHERE trading_date IN (SELECT DISTINCT trading_date FROM _prices)"
        )
        con.execute(
            """
            INSERT INTO raw.emi_final_prices
            SELECT trading_date, trading_period, poc, price_nzd_mwh, ?, ?, ?
            FROM _prices
            QUALIFY row_number() OVER (PARTITION BY trading_date, trading_period, poc) = 1
            """,
            [status, source_file, _now()],
        )
    log.info("raw.emi_final_prices: %d rows from %s (%s)", n, source_file, status)
    return n


# --------------------------------------------------------------------------
# EMI wide half-hourly files (Generation_MD, Grid_export)
# --------------------------------------------------------------------------

# raw column -> CSV header. Older files can lack a column (e.g. Site_Code),
# which then loads as NULL instead of failing the whole month.
_WIDE_COLUMNS = {
    "raw.emi_generation": {
        "trading_date": "Trading_Date",
        "site_code": "Site_Code",
        "poc_code": "POC_Code",
        "nwk_code": "Nwk_Code",
        "gen_code": "Gen_Code",
        "fuel_code": "Fuel_Code",
        "tech_code": "Tech_Code",
    },
    "raw.emi_grid_export": {
        "trading_date": "Trading_Date",
        "poc": "POC",
        "nwk_code": "Nwk_Code",
        "generation_type": "Generation_Type",
        "trader": "Trader",
        "unit_measure": "Unit_Measure",
        "flow_direction": "Flow_Direction",
        "status": "Status",
    },
}


def load_wide_tp_file(con: duckdb.DuckDBPyConnection, table: str, path: Path, source_file: str) -> int:
    """Replace the trading dates in a Generation_MD or Grid_export file."""
    header = set(_header(path))
    select = []
    for col, src in _WIDE_COLUMNS[table].items():
        if src in header:
            select.append(f'"{src}"::{"DATE" if col == "trading_date" else "VARCHAR"} AS {col}')
        else:
            select.append(f"NULL::VARCHAR AS {col}")
    for i in range(1, 51):
        select.append(f'TRY_CAST("TP{i}" AS DOUBLE) AS tp{i}' if f"TP{i}" in header else f"NULL AS tp{i}")
    con.execute(
        f"""
        CREATE OR REPLACE TEMP TABLE _wide AS
        SELECT {", ".join(select)}
        FROM read_csv(?, header = true, all_varchar = true)
        """,
        [str(path)],
    )
    n = con.execute("SELECT count(*) FROM _wide").fetchone()[0]
    with _transaction(con):
        con.execute(f"DELETE FROM {table} WHERE trading_date IN (SELECT DISTINCT trading_date FROM _wide)")
        con.execute(f"INSERT INTO {table} SELECT *, ?, ? FROM _wide", [source_file, _now()])
    log.info("%s: %d rows from %s", table, n, source_file)
    return n


# --------------------------------------------------------------------------
# Network supply points (node reference data)
# --------------------------------------------------------------------------


def _num(value: str | None) -> float | None:
    try:
        return float(value) if value not in (None, "") else None
    except ValueError:
        return None


def parse_nsp(path: Path) -> list[dict]:
    rows = []
    with open(path, encoding="utf-8-sig", newline="") as fh:
        for rec in csv.DictReader(fh):
            e, n = _num(rec.get("NZTM easting")), _num(rec.get("NZTM northing"))
            lat, lon = nztm.to_latlon(e, n) if e and n else (None, None)
            rows.append(
                {
                    "current_flag": int(_num(rec.get("Current flag")) or 0),
                    "nsp": rec["NSP"],
                    "poc": rec["POC code"],
                    "network_participant": rec.get("Network participant") or None,
                    "description": rec.get("Description") or None,
                    "nztm_easting": e,
                    "nztm_northing": n,
                    "latitude": lat,
                    "longitude": lon,
                    "region_id": int(_num(rec.get("Network reporting region ID")) or 0) or None,
                    "region": rec.get("Network reporting region") or None,
                    "zone": rec.get("Zone") or None,
                    "island": rec.get("Island") or None,
                    "start_date": rec.get("Start date") or None,
                    "end_date": rec.get("End date") or None,
                }
            )
    return rows


def load_nsp(con: duckdb.DuckDBPyConnection, path: Path, source_file: str) -> int:
    """Full refresh: the table is a complete snapshot of current reference data.

    History of changes is kept by the dbt snapshot ``snap_nodes`` (SCD type 2).
    """
    rows = parse_nsp(path)
    with _transaction(con):
        con.execute("DELETE FROM raw.emi_network_supply_points")
        _insert_json(con, "raw.emi_network_supply_points", rows, {"source_file": source_file})
    log.info("raw.emi_network_supply_points: %d rows from %s", len(rows), source_file)
    return len(rows)


# --------------------------------------------------------------------------
# Hydro lake storage
# --------------------------------------------------------------------------


def load_storage(
    con: duckdb.DuckDBPyConnection, path: Path, lake_code: str, island: str, lake_name: str, release: str
) -> int:
    """Replace one lake's full history (each release re-publishes all of it)."""
    names = _header(path)  # Date,Time,Lake level (m),Active storage (Mm³),Active contingent storage (Mm³),..
    col = {n.split(" (")[0].strip().lower(): n for n in names}
    level, storage = col.get("lake level"), col.get("active storage")
    contingent, quality = col.get("active contingent storage"), col.get("qualitycode")

    def q(name: str | None, cast: str) -> str:
        return f'TRY_CAST("{name}" AS {cast})' if name else f"NULL::{cast}"

    with _transaction(con):
        con.execute("DELETE FROM raw.emi_hydro_storage WHERE lake_code = ?", [lake_code])
        con.execute(
            f"""
            INSERT INTO raw.emi_hydro_storage
            SELECT ?, ?, ?, "Date"::DATE, "Time", {q(level, "DOUBLE")}, {q(storage, "DOUBLE")},
                   {q(contingent, "DOUBLE")}, {q(quality, "INTEGER")}, ?, ?
            FROM read_csv(?, header = true, all_varchar = true)
            WHERE "Date" IS NOT NULL
            QUALIFY row_number() OVER (PARTITION BY "Date", "Time") = 1
            """,
            [lake_code, island, lake_name, release, _now(), str(path)],
        )
    sql = "SELECT count(*) FROM raw.emi_hydro_storage WHERE lake_code = ?"
    n = con.execute(sql, [lake_code]).fetchone()[0]
    log.info("raw.emi_hydro_storage: %d rows for %s", n, lake_name)
    return n


# --------------------------------------------------------------------------
# Upserts (Open-Meteo)
# --------------------------------------------------------------------------


def _json_default(o):
    if isinstance(o, datetime | date):
        return o.isoformat()
    raise TypeError(f"not JSON serialisable: {type(o)}")


def _insert_json(
    con: duckdb.DuckDBPyConnection, table: str, rows: Sequence[dict], extra: dict, replace: bool = False
) -> None:
    """Bulk insert dicts by staging them as newline-delimited JSON.

    DuckDB reads an NDJSON file far faster than row-by-row ``executemany``.
    """
    col_types = {
        name: dtype for name, dtype, *_ in con.execute(f"DESCRIBE {table}").fetchall() if name != "_loaded_at"
    }
    cols = list(col_types)
    with tempfile.NamedTemporaryFile("w", suffix=".ndjson", delete=False) as fh:
        for row in rows:
            fh.write(json.dumps({c: {**row, **extra}.get(c) for c in cols}, default=_json_default) + "\n")
        tmp = fh.name
    try:
        spec = "{" + ", ".join(f"'{c}': '{col_types[c]}'" for c in cols) + "}"
        verb = "INSERT OR REPLACE" if replace else "INSERT"
        con.execute(
            f"""
            {verb} INTO {table} ({", ".join(cols)}, _loaded_at)
            SELECT {", ".join(cols)}, ?::TIMESTAMP
            FROM read_json(?, format = 'newline_delimited', columns = {spec})
            """,
            [_now(), tmp],
        )
    finally:
        Path(tmp).unlink(missing_ok=True)


def upsert_weather(con: duckdb.DuckDBPyConnection, rows: Sequence[dict]) -> int:
    if not rows:
        return 0
    # Collapse duplicate keys within the batch before the upsert.
    unique = {(r["point_id"], r["source"], r["valid_at"]): r for r in rows}
    _insert_json(con, "raw.openmeteo_weather", list(unique.values()), {}, replace=True)
    log.info("raw.openmeteo_weather: upserted %d rows", len(unique))
    return len(unique)

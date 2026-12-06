"""Helpers for the public website and its scheduled refresh.

* ``export_site_data`` writes the dbt marts as small JSON files that the
  static site in ``site/`` reads.
* ``dump_raw`` / ``load_raw`` move the warehouse state in and out of Parquet.
  The GitHub Actions refresh keeps only these between runs: the raw tables
  (the source of truth) and the dbt snapshots (history that cannot be rebuilt
  from raw, because raw only holds the latest version of each price).
"""

from __future__ import annotations

import json
import logging
from datetime import UTC, date, datetime
from pathlib import Path

from nzpower.warehouse import RAW_TABLES, connect

log = logging.getLogger(__name__)

SNAPSHOT_TABLES = ("snapshots.snap_final_prices", "snapshots.snap_nodes")


def _value(v):
    if isinstance(v, datetime):
        return v.isoformat(timespec="minutes")
    if isinstance(v, date):
        return v.isoformat()
    if isinstance(v, float):
        return round(v, 4)
    return v


def _rows(con, sql: str) -> dict:
    """Column-oriented result: {"columns": [...], "rows": [[...], ...]} keeps JSON small."""
    cur = con.execute(sql)
    cols = [d[0] for d in cur.description]
    return {"columns": cols, "rows": [[_value(v) for v in r] for r in cur.fetchall()]}


SITE_QUERIES = {
    "daily.json": """
        select island, trading_date, round(avg_price_nzd_mwh, 1) as price, round(max_price_nzd_mwh) as max_price,
               spike_periods, round(load_temperature_c, 1) as temperature, round(wind_100m_ms, 2) as wind,
               round(catchment_precip_28d_mm) as rain_28d, round(storage_anomaly_pct, 3) as storage_anomaly,
               round(demand_gwh, 1) as demand_gwh, round(hydro_share, 3) as hydro_share,
               round(wind_share, 3) as wind_share, round(thermal_share, 3) as thermal_share, season,
               prices_final
        from marts.mart_daily_market
        order by island, trading_date
    """,
    "heatmap.json": """
        select island, month, hour_nz, round(avg_price_nzd_mwh, 1) as price, round(spike_share, 4) as spike_share
        from marts.mart_seasonal_heatmap order by island, month, hour_nz
    """,
    "nodes.json": """
        select poc, node_name, island, region, round(latitude, 3) as lat, round(longitude, 3) as lon,
               year(month) as year, round(sum(avg_price_nzd_mwh * periods) / sum(periods), 1) as price
        from marts.mart_node_prices_monthly
        group by all
        order by year, poc
    """,
    "regimes.json": """
        select island, grouping, sort_key, weeks, round(avg_price_nzd_mwh, 1) as price,
               round(avg_price_vs_month_norm, 4) as vs_norm, round(share_of_weeks_with_spikes, 4) as spike_weeks
        from marts.mart_regime_summary order by island, sort_key, grouping
    """,
    "dry.json": """
        select island, week_start, year, round(avg_price_nzd_mwh, 1) as price, round(storage_gwh) as storage_gwh,
               round(storage_anomaly_pct, 4) as storage_anomaly, round(thermal_share, 4) as thermal_share
        from marts.mart_dry_years order by island, week_start
    """,
    "forecast.json": """
        select island, target_date, round(actual_price_nzd_mwh, 1) as actual, round(pred_model, 1) as model,
               round(pred_naive, 1) as naive, round(pred_seasonal_naive, 1) as seasonal_naive, is_future
        from marts.ml_price_forecast
        where target_date >= (select max(target_date) from marts.ml_price_forecast) - 120
        order by island, target_date
    """,
    "scores.json": """
        select island, period, method, days, round(mae, 2) as mae, round(rmse, 2) as rmse,
               round(skill_vs_naive, 4) as skill_vs_naive, round(skill_vs_seasonal_naive, 4) as skill_vs_seasonal
        from marts.mart_forecast_scores order by island, period, method
    """,
    "drivers.json": """
        select island, driver, description, unit, round(pct_effect, 4) as effect, round(pct_effect_low, 4) as low,
               round(pct_effect_high, 4) as high, n_days, round(r_squared, 3) as r2, first_date, last_date
        from marts.ml_price_drivers order by island, driver
    """,
    "revisions.json": """
        select trading_date, prices_tracked, prices_revised, interim_to_final,
               round(mean_abs_change_nzd_mwh, 2) as mean_abs_change, round(max_abs_change_nzd_mwh, 2) as max_abs_change
        from marts.mart_price_revisions
        order by trading_date desc limit 30
    """,
}


def export_site_data(out_dir: Path | str) -> None:
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    with connect() as con:
        n_rows, n_nodes, first, last = con.execute(
            "select count(*), count(distinct poc), min(trading_date), max(trading_date) from marts.fct_spot_prices"
        ).fetchone()
        storage_start, storage_end = con.execute(
            "select min(storage_date), max(storage_date) from intermediate.int_hydro__daily_storage"
        ).fetchone()
        meta = {
            "generated_at": datetime.now(UTC).isoformat(timespec="minutes"),
            "price_rows": n_rows,
            "nodes": n_nodes,
            "first_date": _value(first),
            "last_date": _value(last),
            "storage_from": _value(storage_start),
            "storage_until": _value(storage_end),
        }
        files = {"meta.json": meta} | {name: _rows(con, sql) for name, sql in SITE_QUERIES.items()}
    for name, payload in files.items():
        (out / name).write_text(json.dumps(payload, separators=(",", ":")))
        log.info("wrote %s (%.0f kB)", out / name, (out / name).stat().st_size / 1024)


def _parquet_name(table: str) -> str:
    return table.replace(".", "__") + ".parquet"


def dump_raw(out_dir: Path | str) -> None:
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    with connect() as con:
        existing = {
            f"{s}.{t}"
            for s, t in con.execute(
                "select table_schema, table_name from information_schema.tables"
            ).fetchall()
        }
        for table in RAW_TABLES + SNAPSHOT_TABLES:
            if table not in existing:
                continue
            path = out / _parquet_name(table)
            con.execute(f"COPY {table} TO '{path}' (FORMAT parquet, COMPRESSION zstd)")
            log.info("dumped %s -> %s (%.1f MB)", table, path, path.stat().st_size / 1e6)


def load_raw(in_dir: Path | str) -> None:
    src = Path(in_dir)
    with connect() as con:
        for table in RAW_TABLES + SNAPSHOT_TABLES:
            path = src / _parquet_name(table)
            if not path.exists():
                log.warning("no dump for %s", table)
                continue
            if table in RAW_TABLES:
                con.execute(f"DELETE FROM {table}")
                # BY NAME: dumps made before a column was added still load.
                con.execute(f"INSERT INTO {table} BY NAME SELECT * FROM read_parquet('{path}')")
            else:
                # Snapshots are created by dbt; restore them as-is so the next
                # `dbt snapshot` continues their history.
                con.execute(f"CREATE SCHEMA IF NOT EXISTS {table.split('.')[0]}")
                con.execute(f"CREATE OR REPLACE TABLE {table} AS SELECT * FROM read_parquet('{path}')")
            log.info("restored %s", table)

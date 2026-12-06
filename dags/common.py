"""Shared Airflow objects for the nz-power-weather DAGs."""

from __future__ import annotations

from datetime import timedelta

import pendulum
from airflow.sdk import Asset

NZ = pendulum.timezone("Pacific/Auckland")

# DuckDB allows a single writer process at a time. Every task that writes to
# the warehouse (ingestion and dbt) runs in this one-slot pool, so Airflow
# queues them instead of letting them fail on the file lock.
DUCKDB_POOL = "duckdb_writer"

# One asset per raw table. The dbt DAG is scheduled on these, so it runs when
# new data lands rather than on a clock that guesses when ingestion finished.
RAW_PRICES = Asset("duckdb://warehouse/raw/emi_final_prices")
RAW_GENERATION = Asset("duckdb://warehouse/raw/emi_generation")
RAW_DEMAND = Asset("duckdb://warehouse/raw/emi_grid_export")
RAW_NODES = Asset("duckdb://warehouse/raw/emi_network_supply_points")
RAW_HYDRO = Asset("duckdb://warehouse/raw/emi_hydro_storage")
RAW_WEATHER = Asset("duckdb://warehouse/raw/openmeteo_weather")


def alert_on_failure(context) -> None:
    """Task failure callback: one alert per failed task, after its last retry."""
    from nzpower.alerts import notify

    ti = context["task_instance"]
    notify(
        f"Airflow task failed: {ti.dag_id}.{ti.task_id}",
        f"run {context['run_id']}, try {ti.try_number}. Logs: {getattr(ti, 'log_url', '')}",
    )


DEFAULT_ARGS = {
    "owner": "nzpower",
    "retries": 3,
    "retry_delay": timedelta(minutes=5),
    "retry_exponential_backoff": True,
    "max_retry_delay": timedelta(hours=1),
    "pool": DUCKDB_POOL,
    "on_failure_callback": alert_on_failure,
}

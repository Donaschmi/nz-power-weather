"""Weekly: hydro lake storage from the Hydrological Modelling Dataset.

The dataset is re-released once a year with the full history, so a weekly
check is plenty. It finds the newest release and reloads every lake.
"""

from __future__ import annotations

from datetime import datetime, timedelta

from airflow.sdk import dag, task
from common import DEFAULT_ARGS, NZ, RAW_HYDRO


@dag(
    schedule="0 7 * * 1",
    start_date=datetime(2026, 12, 1, tzinfo=NZ),
    catchup=False,
    max_active_runs=1,
    default_args=DEFAULT_ARGS,
    dagrun_timeout=timedelta(minutes=30),
    tags=["ingest", "emi", "hydro"],
    doc_md=__doc__,
)
def nzpower_hydro_weekly():
    @task(outlets=[RAW_HYDRO])
    def load_storage() -> int:
        from nzpower.tasks import ingest_hydro_storage

        return ingest_hydro_storage()

    load_storage()


nzpower_hydro_weekly()

"""Daily: recent ERA5 reanalysis and the live forecast for the 12 weather points.

ERA5 arrives about five days late, so each run re-loads the last 14 days
(upserts make the overlap harmless) and stores the current forecast for the
last week and next three days to fill the gap.
"""

from __future__ import annotations

from datetime import datetime, timedelta

from airflow.sdk import dag, task
from common import DEFAULT_ARGS, NZ, RAW_WEATHER


@dag(
    schedule="0 6 * * *",
    start_date=datetime(2026, 12, 1, tzinfo=NZ),
    catchup=False,
    max_active_runs=1,
    default_args=DEFAULT_ARGS,
    dagrun_timeout=timedelta(minutes=30),
    tags=["ingest", "weather"],
    doc_md=__doc__,
)
def nzpower_weather_daily():
    @task(outlets=[RAW_WEATHER])
    def load_recent_weather() -> int:
        from nzpower.tasks import ingest_weather_recent

        return ingest_weather_recent()

    load_recent_weather()


nzpower_weather_daily()

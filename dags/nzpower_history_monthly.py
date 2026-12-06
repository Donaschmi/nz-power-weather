"""Monthly partition: one calendar month of EMI files and its weather.

Each run owns exactly one month: the calendar month before its logical date
(a run on 7 December loads November). On a schedule it loads the month that
just finished. History is loaded with a backfill, which the scheduler runs as
ordinary DAG runs, at most two at a time:

    airflow backfill create --dag-id nzpower_history_monthly \\
        --from-date 2020-02-01 --to-date 2026-12-08 \\
        --max-active-runs 2 --reprocess-behavior completed

``catchup=False`` is deliberate: switching the DAG on must not queue 80
monthly runs at once. History is an explicit backfill, never a side effect.
Every load is a partition overwrite or an upsert, so re-running a month is safe.
"""

from __future__ import annotations

from datetime import datetime, timedelta

from airflow.sdk import dag, get_current_context, task
from common import DEFAULT_ARGS, NZ, RAW_DEMAND, RAW_GENERATION, RAW_PRICES, RAW_WEATHER


def _month():
    """First day of the month this run is responsible for: the one before its logical date.

    Airflow 3 cron schedules have a zero-length data interval by default
    (logical date = trigger time), so the month is derived from the logical date.
    """
    import pendulum

    from nzpower.tasks import add_months

    logical = pendulum.instance(get_current_context()["logical_date"]).in_timezone(NZ).date()
    return add_months(logical.replace(day=1), -1)


@dag(
    # 09:00 on the 7th: the monthly price file for last month is out by then.
    schedule="0 9 7 * *",
    start_date=datetime(2020, 1, 7, tzinfo=NZ),
    catchup=False,
    max_active_runs=2,
    default_args=DEFAULT_ARGS,
    dagrun_timeout=timedelta(hours=2),
    tags=["ingest", "emi", "backfill"],
    doc_md=__doc__,
)
def nzpower_history_monthly():
    @task(outlets=[RAW_PRICES, RAW_GENERATION, RAW_DEMAND])
    def load_month() -> int:
        from nzpower.tasks import ingest_month

        return ingest_month(_month())

    @task(outlets=[RAW_WEATHER])
    def load_month_weather() -> int:
        from nzpower.tasks import add_months, ingest_weather_archive

        start = _month()
        return ingest_weather_archive(start, add_months(start, 1) - timedelta(days=1))

    load_month() >> load_month_weather()


nzpower_history_monthly()

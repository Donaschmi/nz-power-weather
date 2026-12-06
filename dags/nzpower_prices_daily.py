"""Daily: recent spot prices, node reference data, revised generation and demand.

Runs at 16:30 NZ time. Interim prices for yesterday exist by then, and final
prices are declared by 2 pm the next business day, so each run re-loads the
last 14 days: days first loaded as interim are replaced by their final file,
and the dbt snapshot records the revision.

Generation and demand are monthly files, published about five weeks after the
month ends and sometimes revised, so the last three months are re-loaded too.
"""

from __future__ import annotations

from datetime import datetime, timedelta

from airflow.sdk import dag, task
from common import DEFAULT_ARGS, NZ, RAW_DEMAND, RAW_GENERATION, RAW_NODES, RAW_PRICES


@dag(
    schedule="30 16 * * *",
    start_date=datetime(2026, 12, 1, tzinfo=NZ),
    catchup=False,  # missed days are covered by the 14-day window, not by catch-up runs
    max_active_runs=1,
    default_args=DEFAULT_ARGS,
    dagrun_timeout=timedelta(hours=1),
    tags=["ingest", "emi"],
    doc_md=__doc__,
)
def nzpower_prices_daily():
    @task(outlets=[RAW_PRICES])
    def load_recent_prices() -> int:
        from nzpower.tasks import ingest_recent_prices

        return ingest_recent_prices(days=14)

    @task(outlets=[RAW_NODES])
    def load_nodes() -> int:
        from nzpower.tasks import ingest_nodes

        return ingest_nodes()

    @task(outlets=[RAW_GENERATION, RAW_DEMAND])
    def load_recent_market() -> int:
        from nzpower.tasks import ingest_recent_market

        return ingest_recent_market(n_months=3)

    load_recent_prices() >> load_nodes() >> load_recent_market()


nzpower_prices_daily()

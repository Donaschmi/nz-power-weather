"""Command-line entry point: run any ingestion step without Airflow.

python -m nzpower backfill --start 2020-01-01        # months of EMI data + weather
python -m nzpower month 2026-10                      # one month of EMI files
python -m nzpower recent                             # last 14 days of prices, recent weather
python -m nzpower nodes | hydro                      # reference data, lake storage
python -m nzpower weather --start 2024-01-01 --end 2024-12-31
python -m nzpower holidays-seed                      # rebuild dbt/seeds/nz_public_holidays.csv
python -m nzpower export-site site/data
python -m nzpower dump-raw DIR / load-raw DIR
"""

from __future__ import annotations

import argparse
import logging
from datetime import UTC, date, datetime, timedelta

from nzpower import tasks
from nzpower.config import HISTORY_START


def _month(value: str) -> date:
    return date.fromisoformat(value + "-01" if len(value) == 7 else value).replace(day=1)


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="nzpower")
    sub = parser.add_subparsers(dest="cmd", required=True)

    bf = sub.add_parser("backfill", help="load months of EMI data and weather")
    bf.add_argument("--start", type=_month, default=HISTORY_START, help="first month (YYYY-MM)")
    bf.add_argument("--end", type=_month, help="exclusive end month (default: next month)")

    m = sub.add_parser("month", help="load one month of EMI files")
    m.add_argument("month", type=_month)

    r = sub.add_parser("recent", help="recent daily prices, revised generation/demand, recent weather")
    r.add_argument("--days", type=int, default=14)

    w = sub.add_parser("weather", help="load ERA5 reanalysis for a date range")
    w.add_argument("--start", type=date.fromisoformat, required=True)
    w.add_argument("--end", type=date.fromisoformat, required=True)

    sub.add_parser("nodes", help="load the latest network supply points table")
    sub.add_parser("hydro", help="load hydro lake storage")
    sub.add_parser("holidays-seed", help="rebuild the public holidays seed")

    for name, help_text in (
        ("export-site", "write the marts as JSON for the static website"),
        ("dump-raw", "save the raw tables as Parquet"),
        ("load-raw", "restore the raw tables from Parquet"),
    ):
        sub.add_parser(name, help=help_text).add_argument("directory")

    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

    if args.cmd == "backfill":
        end = args.end or tasks.add_months(datetime.now(UTC).date().replace(day=1), 1)
        tasks.backfill(args.start, end)
    elif args.cmd == "month":
        tasks.ingest_month(args.month)
    elif args.cmd == "recent":
        tasks.ingest_recent_prices(args.days)
        tasks.ingest_recent_market()
        tasks.ingest_weather_recent()
    elif args.cmd == "weather":
        tasks.ingest_weather_archive(args.start, min(args.end, datetime.now(UTC).date() - timedelta(days=1)))
    elif args.cmd == "nodes":
        tasks.ingest_nodes()
    elif args.cmd == "hydro":
        tasks.ingest_hydro_storage()
    elif args.cmd == "holidays-seed":
        from nzpower import holidays_seed

        holidays_seed.build_seed()
    else:
        from nzpower import publish

        {"export-site": publish.export_site_data, "dump-raw": publish.dump_raw, "load-raw": publish.load_raw}[
            args.cmd
        ](args.directory)


if __name__ == "__main__":
    main()

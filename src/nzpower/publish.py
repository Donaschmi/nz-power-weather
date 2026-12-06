"""Helpers for the scheduled GitHub Actions refresh.

``dump_raw`` / ``load_raw`` move the raw tables in and out of Parquet. The
refresh keeps only these between runs: raw data is the source of truth, and
dbt rebuilds everything else from it.
"""

from __future__ import annotations

import logging
from pathlib import Path

from nzpower.warehouse import RAW_TABLES, connect

log = logging.getLogger(__name__)


def dump_raw(out_dir: Path | str) -> None:
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    with connect() as con:
        for table in RAW_TABLES:
            path = out / f"{table.split('.')[1]}.parquet"
            con.execute(f"COPY {table} TO '{path}' (FORMAT parquet, COMPRESSION zstd)")
            log.info("dumped %s -> %s (%.1f MB)", table, path, path.stat().st_size / 1e6)


def load_raw(in_dir: Path | str) -> None:
    src = Path(in_dir)
    with connect() as con:
        for table in RAW_TABLES:
            path = src / f"{table.split('.')[1]}.parquet"
            if not path.exists():
                log.warning("no snapshot for %s", table)
                continue
            con.execute(f"DELETE FROM {table}")
            con.execute(f"INSERT INTO {table} SELECT * FROM read_parquet('{path}')")
            log.info("restored %s", table)

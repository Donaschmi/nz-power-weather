"""Build ``dbt/seeds/nz_public_holidays.csv`` from the ``holidays`` package.

Demand drops on public holidays, much like a Sunday, so the price models
need to know about them. National holidays only: regional anniversary days
move little load. The seed is committed, so dbt never needs the network.
"""

from __future__ import annotations

import csv
import logging
from pathlib import Path

log = logging.getLogger(__name__)

SEED = Path(__file__).resolve().parents[2] / "dbt" / "seeds" / "nz_public_holidays.csv"
YEARS = range(2019, 2028)


def build_seed(path: Path = SEED) -> int:
    import holidays  # dev dependency only

    nz = holidays.country_holidays("NZ", years=YEARS)
    rows = sorted(nz.items())
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["holiday_date", "holiday_name"])
        for day, name in rows:
            w.writerow([day.isoformat(), name])
    log.info("wrote %d holidays to %s", len(rows), path)
    return len(rows)

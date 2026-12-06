import csv
from pathlib import Path

from nzpower.config import WEATHER_POINTS

SEEDS = Path(__file__).parents[1] / "dbt" / "seeds"


def test_weather_points_seed_matches_config():
    with open(SEEDS / "weather_points.csv", newline="") as fh:
        seed = {r["point_id"]: r for r in csv.DictReader(fh)}
    assert set(seed) == {p.point_id for p in WEATHER_POINTS}
    for p in WEATHER_POINTS:
        row = seed[p.point_id]
        assert (row["role"], row["island"]) == (p.role, p.island)
        assert float(row["latitude"]) == p.latitude and float(row["longitude"]) == p.longitude

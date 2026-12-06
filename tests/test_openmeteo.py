import json
from datetime import datetime

from nzpower.config import WEATHER_VARIABLES
from nzpower.openmeteo import parse_hourly


def test_parse_hourly_skips_hours_beyond_the_reanalysis(fixtures):
    payload = json.loads((fixtures / "openmeteo_archive_sample.json").read_text())
    rows = parse_hourly(payload, "hydro_waitaki", "archive", WEATHER_VARIABLES)
    assert len(rows) == 2  # the third hour is all nulls
    assert rows[1] == {
        "point_id": "hydro_waitaki",
        "source": "archive",
        "valid_at": datetime(2026, 11, 1, 1),
        "temperature_2m": 9.4,
        "wind_speed_10m": 4.0,
        "wind_speed_100m": 7.1,
        "precipitation": 0.4,
        "shortwave_radiation": 420.0,
    }

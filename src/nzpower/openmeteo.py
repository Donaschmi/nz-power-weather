"""Open-Meteo weather: historical reanalysis and the live forecast.

* The **archive** API serves ERA5 reanalysis: a consistent hourly record back
  to 1940, available about five days after the fact. This is the history.
* The **forecast** API fills the last few days (where ERA5 is not out yet)
  and the next three days, which the next-day price forecast needs.

Both land in one raw table, tagged with ``source``; staging prefers the
archive wherever both exist.
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import date, datetime

from nzpower import http
from nzpower.config import WEATHER_VARIABLES, WeatherPoint

ARCHIVE_URL = "https://archive-api.open-meteo.com/v1/archive"
FORECAST_URL = "https://api.open-meteo.com/v1/forecast"


def _params(point: WeatherPoint, variables: Sequence[str]) -> dict:
    return {
        "latitude": point.latitude,
        "longitude": point.longitude,
        "hourly": ",".join(variables),
        "timezone": "GMT",  # everything is stored in UTC
        "wind_speed_unit": "ms",
    }


def parse_hourly(payload: dict, point_id: str, source: str, variables: Sequence[str]) -> list[dict]:
    hourly = payload["hourly"]
    series = {v: hourly.get(v) or [None] * len(hourly["time"]) for v in variables}
    rows = []
    for i, t in enumerate(hourly["time"]):
        values = {v: series[v][i] for v in variables}
        if all(x is None for x in values.values()):
            continue  # beyond the end of the reanalysis
        rows.append({"point_id": point_id, "source": source, "valid_at": datetime.fromisoformat(t), **values})
    return rows


def fetch_archive(point: WeatherPoint, start: date, end: date) -> list[dict]:
    """Hourly reanalysis for UTC dates [start, end] (inclusive)."""
    params = _params(point, WEATHER_VARIABLES)
    params.update(start_date=start.isoformat(), end_date=end.isoformat())
    return parse_hourly(http.get(ARCHIVE_URL, params).json(), point.point_id, "archive", WEATHER_VARIABLES)


def fetch_forecast(point: WeatherPoint, past_days: int = 7, forecast_days: int = 3) -> list[dict]:
    params = _params(point, WEATHER_VARIABLES)
    params.update(past_days=past_days, forecast_days=forecast_days)
    return parse_hourly(http.get(FORECAST_URL, params).json(), point.point_id, "forecast", WEATHER_VARIABLES)

"""Static configuration: which weather points and date ranges the pipeline tracks.

The weather point list is also shipped to dbt as a seed
(``dbt/seeds/weather_points.csv``); a unit test keeps the two in sync.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from datetime import date
from pathlib import Path


@dataclass(frozen=True)
class WeatherPoint:
    point_id: str
    name: str
    role: str  # load | wind | hydro
    island: str  # NI | SI
    latitude: float
    longitude: float


# Weather is sampled where it moves the market, not where people live:
#
# * load: the five biggest cities. Cold evenings raise heating demand.
# * wind: the main wind farm clusters. Wind at 100 m (hub height) drives output.
# * hydro: the headwaters of the big storage catchments. Rain and snowmelt
#   here become lake inflows weeks later, which is what sets the "water value".
WEATHER_POINTS: tuple[WeatherPoint, ...] = (
    WeatherPoint("akl", "Auckland", "load", "NI", -36.85, 174.76),
    WeatherPoint("ham", "Hamilton", "load", "NI", -37.79, 175.28),
    WeatherPoint("wlg", "Wellington", "load", "NI", -41.29, 174.78),
    WeatherPoint("chc", "Christchurch", "load", "SI", -43.53, 172.64),
    WeatherPoint("dud", "Dunedin", "load", "SI", -45.87, 170.50),
    WeatherPoint("wind_manawatu", "Manawatu / Tararua wind farms", "wind", "NI", -40.32, 175.80),
    WeatherPoint("wind_taranaki", "South Taranaki wind farms", "wind", "NI", -39.80, 174.55),
    WeatherPoint("wind_southland", "Southland wind farms", "wind", "SI", -45.75, 168.40),
    WeatherPoint("hydro_waitaki", "Waitaki headwaters (Tekapo, Pukaki, Ohau)", "hydro", "SI", -43.60, 170.20),
    WeatherPoint("hydro_clutha", "Clutha headwaters (Hawea, Wanaka)", "hydro", "SI", -44.30, 169.10),
    WeatherPoint("hydro_manapouri", "Manapouri / Te Anau catchment", "hydro", "SI", -45.35, 167.50),
    WeatherPoint("hydro_waikato", "Lake Taupo catchment", "hydro", "NI", -38.95, 175.75),
)

# Open-Meteo variables, all hourly. Wind in m/s (Open-Meteo's default is km/h).
WEATHER_VARIABLES: tuple[str, ...] = (
    "temperature_2m",  # deg C
    "wind_speed_10m",  # m/s
    "wind_speed_100m",  # m/s, roughly wind turbine hub height
    "precipitation",  # mm over the preceding hour
    "shortwave_radiation",  # W/m2, for solar output
)

# First month of history. Starting in 2020 covers the 2021 and 2024 dry
# winters and two years either side of the move to real-time pricing on
# 1 November 2022.
HISTORY_START = date(2020, 1, 1)


def warehouse_path() -> Path:
    """Location of the DuckDB warehouse file (overridable for tests and Docker)."""
    return Path(os.environ.get("NZPOWER_DUCKDB_PATH", "data/warehouse.duckdb"))

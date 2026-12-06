"""Electricity Authority EMI datasets: where the files are and which ones to load.

EMI publishes plain CSV files in an Azure blob container. The website URLs
(``www.emi.ea.govt.nz/Wholesale/Datasets/...``) redirect there, so we talk
to the container directly and use its list API to see what exists.

File layouts (checked against real files, December 2026):

* Final energy prices, one row per node and trading period:
  ``TradingDate,TradingPeriod,PointOfConnection,DollarsPerMegawattHour``.
  Daily files ``YYYYMMDD_FinalEnergyPrices.csv`` (``_I`` suffix while the
  prices are still interim) and monthly files under ``ByMonth/``.
* Generation_MD and Grid_export: one row per plant (or grid exit point) and
  day, with ``TP1`` .. ``TP50`` columns of kWh. 46 or 50 periods on daylight
  saving change days, 48 otherwise.
* Network supply points table: reference data for every grid node, a new
  full copy most days.
* Hydrological modelling dataset: one CSV per lake, re-released every year.
"""

from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from datetime import date

from nzpower import http

BLOB = "https://emidatasets.blob.core.windows.net/publicdata"
PRICES_DIR = "Datasets/Wholesale/DispatchAndPricing/FinalEnergyPrices"
GENERATION_DIR = "Datasets/Wholesale/Generation/Generation_MD"
GRID_EXPORT_DIR = "Datasets/Wholesale/Metered_data/Grid_export"
NSP_DIR = "Datasets/Wholesale/MappingsAndGeospatial/NetworkSupplyPointsTable"
HMD_DIR = "Datasets/Environment/HydrologicalModellingDataset"


def url(path: str) -> str:
    return f"{BLOB}/{path}"


def monthly_prices_path(month: date) -> str:
    return f"{PRICES_DIR}/ByMonth/{month:%Y%m}_FinalEnergyPrices.csv"


def generation_path(month: date) -> str:
    return f"{GENERATION_DIR}/{month:%Y%m}_Generation_MD.csv"


def grid_export_path(month: date) -> str:
    return f"{GRID_EXPORT_DIR}/{month:%Y%m}_Grid_export.csv"


# --------------------------------------------------------------------------
# Blob listing
# --------------------------------------------------------------------------


def parse_blob_list(xml_text: str) -> tuple[list[str], str | None]:
    """Blob names and the continuation marker from one page of the list API."""
    root = ET.fromstring(xml_text.lstrip("﻿"))
    names = [el.text for el in root.iter("Name") if el.text]
    marker = root.findtext("NextMarker") or None
    return names, marker


def list_blobs(prefix: str) -> list[str]:
    names: list[str] = []
    marker = None
    while True:
        params = {"restype": "container", "comp": "list", "prefix": prefix}
        if marker:
            params["marker"] = marker
        page, marker = parse_blob_list(http.get(BLOB, params).text)
        names += page
        if not marker:
            return names


# --------------------------------------------------------------------------
# Daily price files: final if published, interim otherwise
# --------------------------------------------------------------------------


@dataclass(frozen=True)
class PriceFile:
    trading_date: date
    path: str
    status: str  # F = final, I = interim


_DAILY_PRICES = re.compile(r"/(\d{8})_FinalEnergyPrices(_I)?\.csv$")


def pick_daily_price_files(names: list[str], since: date) -> list[PriceFile]:
    """One file per trading date on or after ``since``: the final one if it exists.

    Interim prices become final by 2 pm the next business day, unless a pricing
    error is claimed. Until then only the ``_I`` file exists, and we load it so
    the latest days are not missing; the final file later replaces it.
    """
    best: dict[date, PriceFile] = {}
    for name in names:
        m = _DAILY_PRICES.search(name)
        if not m or "/ByMonth/" in name:
            continue
        d = date(int(m[1][:4]), int(m[1][4:6]), int(m[1][6:]))
        if d < since:
            continue
        f = PriceFile(d, name, "I" if m[2] else "F")
        if d not in best or (best[d].status == "I" and f.status == "F"):
            best[d] = f
    return [best[d] for d in sorted(best)]


def latest_nsp_path(names: list[str]) -> str:
    """The newest dated network supply points table."""
    tables = sorted(n for n in names if n.endswith("_NetworkSupplyPointsTable.csv"))
    if not tables:
        raise http.NotFound(NSP_DIR)
    return tables[-1]


# --------------------------------------------------------------------------
# Hydro lake storage: the newest annual release of the modelling dataset
# --------------------------------------------------------------------------

_STORAGE = re.compile(r"3_StorageAndSpill_(\d{8})/3[._]1_Storage/(NI|SI)_([A-Z]{3})_Storage_(\w+)\.csv$")


@dataclass(frozen=True)
class StorageFile:
    release: str  # e.g. 20251231, the last day the release covers
    island: str
    lake_code: str
    lake_name: str
    path: str


def pick_storage_files(names: list[str]) -> list[StorageFile]:
    """Per-lake storage files of the newest release only.

    Each release re-publishes the full history, so older releases add nothing.
    """
    files = []
    for name in names:
        m = _STORAGE.search(name)
        if m:
            files.append(StorageFile(m[1], m[2], m[3], re.sub(r"^Lake", "", m[4]), name))
    if not files:
        return []
    newest = max(f.release for f in files)
    return sorted((f for f in files if f.release == newest), key=lambda f: f.lake_code)

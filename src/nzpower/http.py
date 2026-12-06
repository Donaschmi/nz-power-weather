"""HTTP plumbing shared by every source: one session with retries and backoff.

Retries happen at two levels, on purpose:

* here, for transient network errors and 429/5xx answers (seconds to minutes);
* in Airflow, where a failed task is retried with exponential backoff
  (minutes to an hour), for longer outages.
"""

from __future__ import annotations

import logging
import tempfile
from pathlib import Path

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

log = logging.getLogger(__name__)

USER_AGENT = "nz-power-weather/0.1 (+https://github.com/Donaschmi/nz-power-weather)"

# (connect, read) timeouts in seconds. EMI monthly price files are ~10 MB.
TIMEOUT = (30, 300)


class NotFound(Exception):
    """The file does not exist (yet). Callers decide whether that is an error."""


def session() -> requests.Session:
    # 6 attempts with exponential backoff (2, 4, 8, 16, 32 s) spans about a minute.
    retry = Retry(
        total=6,
        backoff_factor=2,
        backoff_max=60,
        status_forcelist=(429, 500, 502, 503, 504),
        allowed_methods=("GET",),
        respect_retry_after_header=True,
    )
    s = requests.Session()
    s.mount("https://", HTTPAdapter(max_retries=retry))
    s.headers["User-Agent"] = USER_AGENT
    return s


def get(url: str, params: dict | None = None) -> requests.Response:
    resp = session().get(url, params=params, timeout=TIMEOUT)
    if resp.status_code == 404:
        raise NotFound(url)
    resp.raise_for_status()
    return resp


def download(url: str, suffix: str = ".csv") -> Path:
    """Stream ``url`` to a temporary file and return its path (caller deletes it).

    Big CSVs go to disk rather than memory, and DuckDB reads them from there.
    """
    with session().get(url, stream=True, timeout=TIMEOUT) as resp:
        if resp.status_code == 404:
            raise NotFound(url)
        resp.raise_for_status()
        with tempfile.NamedTemporaryFile("wb", suffix=suffix, delete=False) as fh:
            for chunk in resp.iter_content(chunk_size=1 << 20):
                fh.write(chunk)
    log.info("downloaded %s (%.1f MB)", url, Path(fh.name).stat().st_size / 1e6)
    return Path(fh.name)

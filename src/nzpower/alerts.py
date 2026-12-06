"""Data quality and pipeline alerts.

One function, ``notify``, used by Airflow failure callbacks and by the dbt
freshness/test steps. If ``NZPOWER_ALERT_WEBHOOK`` is set, the alert is
POSTed there as ``{"text": ...}``, which Slack, Microsoft Teams (workflows)
and Discord (``/slack`` suffix) incoming webhooks all accept. Otherwise it is
only logged, so local runs need no setup.
"""

from __future__ import annotations

import logging
import os

import requests

log = logging.getLogger(__name__)


def notify(title: str, details: str = "") -> bool:
    """Send an alert; returns True if a webhook accepted it. Never raises."""
    text = f":rotating_light: *{title}*\n{details}".strip()
    log.warning("ALERT: %s %s", title, details)
    url = os.environ.get("NZPOWER_ALERT_WEBHOOK")
    if not url:
        return False
    try:
        requests.post(url, json={"text": text}, timeout=10).raise_for_status()
        return True
    except requests.RequestException as exc:  # an alert must never fail the task itself
        log.error("could not deliver alert: %s", exc)
        return False

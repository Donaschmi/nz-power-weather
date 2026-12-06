from nzpower import alerts


def test_without_webhook_alerts_are_only_logged(monkeypatch, caplog):
    monkeypatch.delenv("NZPOWER_ALERT_WEBHOOK", raising=False)
    assert alerts.notify("prices are stale", "last trading date 2026-12-01") is False
    assert "prices are stale" in caplog.text


def test_webhook_failure_does_not_raise(monkeypatch):
    monkeypatch.setenv("NZPOWER_ALERT_WEBHOOK", "https://127.0.0.1:9/nothing-listens-here")
    assert alerts.notify("x") is False

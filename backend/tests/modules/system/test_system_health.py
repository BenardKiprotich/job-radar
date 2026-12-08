import smtplib
from typing import Any

import pytest
from fastapi.testclient import TestClient

from job_radar.modules.system import service


def _settings(client: TestClient) -> Any:
    """The Settings object this test app actually uses."""
    from job_radar.config.settings import get_settings

    return client.app.dependency_overrides[get_settings]()  # type: ignore[attr-defined]


def _by_id(client: TestClient, **params: Any) -> dict[str, dict[str, Any]]:
    body = client.get("/api/v1/system/health", params=params).json()
    return {c["id"]: c for c in body["checks"]}


def test_health_reports_database_schema_and_off_services(client: TestClient) -> None:
    body = client.get("/api/v1/system/health").json()
    checks = {c["id"]: c for c in body["checks"]}

    assert body["overall"] in ("ok", "degraded")
    assert body["uptime_seconds"] >= 0
    assert checks["api"]["status"] == "ok"
    assert checks["database"]["status"] == "ok"
    assert "PostgreSQL" in checks["database"]["facts"]["Server"]
    assert (
        checks["migrations"]["status"] == "ok" and checks["migrations"]["summary"] == "Up to date"
    )
    assert checks["smtp"]["status"] == "off"  # tests run without SMTP settings
    assert checks["desktop"]["status"] == "off"  # system pop-ups are opt-in
    assert checks["scans"]["status"] == "warn"  # nothing has been scanned in a fresh database


def test_smtp_check_logs_in_without_sending_and_is_cached(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls: list[str] = []

    class FakeSMTP:
        def __init__(self, host: str, port: int, timeout: float) -> None:
            calls.append(f"connect {host}:{port}")

        def __enter__(self) -> "FakeSMTP":
            return self

        def __exit__(self, *args: object) -> None:
            return None

        def starttls(self) -> None:
            calls.append("starttls")

        def login(self, user: str, password: str) -> None:
            calls.append("login")

        def noop(self) -> None:
            calls.append("noop")

        def send_message(self, message: object) -> None:
            raise AssertionError("the health check must never send mail")

    settings = _settings(client)
    monkeypatch.setattr(settings, "smtp_host", "smtp.example.com")
    monkeypatch.setattr(settings, "smtp_username", "me@example.com")
    monkeypatch.setattr(settings, "smtp_password", "secret")
    monkeypatch.setattr(service, "_smtp_cache", None)
    monkeypatch.setattr(smtplib, "SMTP", FakeSMTP)
    client.put("/api/v1/preferences", json={"notify_email_to": "me@example.com"})

    first = _by_id(client)["smtp"]
    assert first["status"] == "ok" and first["facts"]["Alerts go to"] == "me@example.com"
    assert "secret" not in str(first)  # the password never leaves the server
    assert calls == ["connect smtp.example.com:587", "starttls", "login", "noop"]

    _by_id(client)  # cached: no new connection
    assert len(calls) == 4
    _by_id(client, refresh=True)
    assert len(calls) == 8


def test_smtp_failure_is_reported_as_an_error(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    def refuse(*args: Any, **kwargs: Any) -> None:
        raise smtplib.SMTPAuthenticationError(535, b"bad credentials")

    settings = _settings(client)
    monkeypatch.setattr(settings, "smtp_host", "smtp.example.com")
    monkeypatch.setattr(service, "_smtp_cache", None)
    monkeypatch.setattr(smtplib, "SMTP", refuse)

    smtp = _by_id(client, refresh=True)["smtp"]

    assert smtp["status"] == "error"
    assert "SMTPAuthenticationError" in smtp["detail"]

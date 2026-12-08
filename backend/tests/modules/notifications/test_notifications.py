from typing import Any

import pytest
from fastapi.testclient import TestClient

from job_radar.config.settings import Settings
from job_radar.modules.ingestion.models import IngestionRun, RunStatus
from job_radar.modules.notifications import service
from job_radar.modules.notifications.schemas import ChannelResult
from job_radar.shared import preferences as prefs
from job_radar.shared.utils import utcnow
from tests.factories import make_employer, make_job


@pytest.fixture
def sent(monkeypatch: pytest.MonkeyPatch) -> list[tuple[str, str]]:
    calls: list[tuple[str, str]] = []

    def fake_desktop(title: str, body: str) -> ChannelResult:
        calls.append((title, body))
        return ChannelResult(channel="desktop", ok=True, detail="sent")

    monkeypatch.setattr(service, "send_desktop", fake_desktop)
    return calls


def _seed_run_with_match(db: Any) -> int:
    run = IngestionRun(started_at=utcnow(), status=RunStatus.success)
    db.add(run)
    db.commit()
    emp = make_employer(db, "bank", country="Kenya")
    make_job(
        db, emp, "j", "Senior Java Developer", is_kenya=True, location="Nairobi",
        description_text="Spring Boot, REST APIs, PostgreSQL. Hybrid.",
    )  # fmt: skip
    return run.id


def test_new_strong_match_is_announced(db: Any, sent: list[tuple[str, str]]) -> None:
    run_id = _seed_run_with_match(db)
    prefs.set_override(db, prefs.NOTIFY_MIN_SCORE, 50)
    prefs.set_override(db, prefs.NOTIFY_DESKTOP, True)
    db.commit()
    factory = lambda: db  # noqa: E731 - a session is its own context manager here

    results = service.notify_after_run(factory, Settings(), run_id)  # type: ignore[arg-type]

    assert [(r.channel, r.ok) for r in results] == [("app", True), ("desktop", True)]
    assert service.list_notifications(db).unread == 1  # also in the bell
    title, body = sent[0]
    assert title == "Job Radar: 1 new match"
    assert "Senior Java Developer — Bank" in body


def test_nothing_is_sent_when_notifications_are_off(db: Any, sent: list[tuple[str, str]]) -> None:
    run_id = _seed_run_with_match(db)
    factory = lambda: db  # noqa: E731

    assert service.notify_after_run(factory, Settings(), run_id) == []  # type: ignore[arg-type]
    assert sent == []


def test_test_endpoint_reports_channels(client: TestClient, sent: list[tuple[str, str]]) -> None:
    client.put("/api/v1/preferences", json={"notify_desktop": True})
    body = client.post("/api/v1/notifications/test").json()
    assert [r["channel"] for r in body["results"]] == ["app", "desktop"]
    assert sent[0][0] == "Test notification"


def test_preferences_expose_notification_settings(client: TestClient) -> None:
    updated = client.put("/api/v1/preferences", json={"notify_min_score": 65}).json()
    assert updated["notify_min_score"] == 65
    assert updated["notify_email"] is False
    assert updated["notify_email_configured"] is False


def test_alert_address_is_editable_and_used_for_email(
    client: TestClient, db: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    sent: list[tuple[str, str | None]] = []

    def fake_email(
        settings: Settings,
        subject: str,
        body: str,
        recipient: str | None = None,
        html: str | None = None,
    ) -> ChannelResult:
        sent.append((subject, recipient))
        return ChannelResult(channel="email", ok=True, detail=f"sent to {recipient}")

    monkeypatch.setattr(service, "send_email", fake_email)
    monkeypatch.setattr(
        service,
        "send_desktop",
        lambda t, b: ChannelResult(channel="desktop", ok=True, detail="sent"),
    )
    client.put(
        "/api/v1/preferences", json={"notify_email": True, "notify_email_to": "me@example.com"}
    )

    prefs_out = client.get("/api/v1/preferences").json()
    assert prefs_out["notify_email_to"] == "me@example.com"

    results = client.post("/api/v1/notifications/test").json()["results"]
    assert {"channel": "email", "ok": True, "detail": "sent to me@example.com"} in results
    assert sent[0][1] == "me@example.com"

    bad = client.put("/api/v1/preferences", json={"notify_email_to": "not-an-address"})
    assert bad.status_code == 422


def test_bell_lists_marks_read_and_clears(client: TestClient) -> None:
    client.post("/api/v1/notifications/test")
    client.post("/api/v1/notifications/test")

    listed = client.get("/api/v1/notifications").json()
    assert listed["unread"] == 2 and len(listed["items"]) == 2
    assert listed["items"][0]["kind"] == "test" and listed["items"][0]["read"] is False

    first = listed["items"][0]["id"]
    after_one = client.post("/api/v1/notifications/read", json={"ids": [first]}).json()
    assert after_one["unread"] == 1

    after_all = client.post("/api/v1/notifications/read", json={}).json()
    assert after_all["unread"] == 0 and all(i["read"] for i in after_all["items"])

    assert client.delete("/api/v1/notifications").status_code == 204
    assert client.get("/api/v1/notifications").json() == {"unread": 0, "items": []}


def test_best_matches_are_sent_even_when_not_new(
    client: TestClient, db: Any, sent: list[tuple[str, str]]
) -> None:
    from datetime import timedelta

    emp = make_employer(db, "bankco", country="Kenya")
    old = utcnow() - timedelta(days=30)
    make_job(
        db, emp, "j", "Senior Java Developer", is_kenya=True, location="Nairobi",
        description_text="Spring Boot, REST APIs, PostgreSQL. Hybrid.", now=old,
    )  # fmt: skip
    client.put("/api/v1/preferences", json={"notify_desktop": True, "notify_min_score": 40})

    body = client.post("/api/v1/notifications/best-matches").json()

    assert [m["title"] for m in body["matches"]] == ["Senior Java Developer"]
    assert [r["channel"] for r in body["results"]] == ["app", "desktop"]
    title, text = sent[0]
    assert title == "Job Radar: your 1 best match right now"
    assert (
        "Senior Java Developer — Bankco (Nairobi)" in text and "https://bankco.example.com" in text
    )
    assert client.get("/api/v1/notifications").json()["unread"] == 1


def test_best_matches_respect_the_threshold_and_your_decisions(
    client: TestClient, db: Any, sent: list[tuple[str, str]]
) -> None:
    emp = make_employer(db, "bank2", country="Kenya")
    job = make_job(db, emp, "k", "Branch Teller", is_kenya=True)
    client.put("/api/v1/preferences", json={"notify_min_score": 95})
    assert client.post("/api/v1/notifications/best-matches").json() == {
        "matches": [],
        "results": [],
    }

    client.put("/api/v1/preferences", json={"notify_min_score": 1})
    client.put("/api/v1/hunt/decisions", json={"job_id": job.id, "decision": "ruled_out"})
    assert client.post("/api/v1/notifications/best-matches").json()["matches"] == []
    assert sent == [] and client.get("/api/v1/notifications").json()["items"] == []


def test_email_is_retried_once_after_a_timeout(monkeypatch: pytest.MonkeyPatch) -> None:
    import smtplib

    attempts: list[str] = []

    class FlakySMTP:
        def __init__(self, host: str, port: int, timeout: float) -> None:
            attempts.append("connect")
            if len(attempts) == 1:
                raise TimeoutError("timed out")

        def __enter__(self) -> "FlakySMTP":
            return self

        def __exit__(self, *args: object) -> None:
            return None

        def starttls(self) -> None: ...

        def login(self, user: str, password: str) -> None: ...

        def send_message(self, message: object) -> None:
            attempts.append("sent")

    monkeypatch.setattr(smtplib, "SMTP", FlakySMTP)
    settings = Settings(smtp_host="smtp.example.com", smtp_from="me@example.com")

    result = service.send_email(settings, "Subject", "Body")

    assert result.ok and attempts == ["connect", "connect", "sent"]


def test_refused_login_is_not_retried(monkeypatch: pytest.MonkeyPatch) -> None:
    import smtplib

    attempts: list[int] = []

    def refuse(*args: Any, **kwargs: Any) -> None:
        attempts.append(1)
        raise smtplib.SMTPAuthenticationError(535, b"bad credentials")

    monkeypatch.setattr(smtplib, "SMTP", refuse)
    settings = Settings(smtp_host="smtp.example.com", smtp_from="me@example.com")

    result = service.send_email(settings, "Subject", "Body")

    assert not result.ok and "Login refused" in result.detail and len(attempts) == 1

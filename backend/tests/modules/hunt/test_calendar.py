from datetime import UTC, date, datetime, timedelta
from typing import Any

from fastapi.testclient import TestClient

from job_radar.modules.hunt.calendar import CalendarEvent, build_ics
from job_radar.shared.utils import utcnow
from tests.factories import make_employer, make_job


def test_ics_escapes_and_folds_lines() -> None:
    event = CalendarEvent(
        uid="job-1-deadline",
        day=date(2026, 11, 3),
        summary="Deadline: Dev, Backend; Payments",
        description="Line one\nline two " + "x" * 120,
        url="https://example.com/j/1",
    )
    ics = build_ics([event], datetime(2026, 10, 12, 9, 0, tzinfo=UTC))

    assert ics.startswith("BEGIN:VCALENDAR\r\n")
    assert "DTSTART;VALUE=DATE:20261103\r\n" in ics
    assert "DTEND;VALUE=DATE:20261104\r\n" in ics
    assert "SUMMARY:Deadline: Dev" + chr(92) + ", Backend" + chr(92) + "; Payments\r\n" in ics
    assert "\\n" in ics
    assert all(len(line.encode()) <= 75 for line in ics.split("\r\n"))


def test_calendar_endpoint_lists_deadlines_and_follow_ups(client: TestClient, db: Any) -> None:
    now = utcnow()
    emp = make_employer(db, "bank")
    job = make_job(db, emp, "1", "Java Developer", now=now, expires_at=now + timedelta(days=5)).id
    client.put(
        "/api/v1/hunt/decisions",
        json={"job_id": job, "decision": "saved", "follow_up_on": "2030-01-02"},
    )

    response = client.get("/api/v1/hunt/calendar.ics")

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/calendar")
    assert response.text.count("BEGIN:VEVENT") == 2
    assert "Deadline: Java Developer (Bank)" in response.text
    assert "Follow up: Java Developer (Bank)" in response.text

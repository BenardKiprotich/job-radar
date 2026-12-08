"""Closed and expired jobs must never be returned, listed or counted by the API."""

from datetime import timedelta
from typing import Any

from fastapi.testclient import TestClient

from job_radar.modules.jobs.models import JobStatus
from job_radar.shared.utils import utcnow
from tests.factories import make_employer, make_job


def seed(db: Any) -> dict[str, int]:
    now = utcnow()
    today = now.replace(hour=0, minute=0, second=0, microsecond=0)
    emp = make_employer(db, "bank", country="Kenya")
    ids = {
        "live": make_job(db, emp, "live", "Live Engineer", is_kenya=True).id,
        "ends-today": make_job(db, emp, "t", "Ends Today", is_kenya=True, expires_at=today).id,
        "closed": make_job(
            db, emp, "c", "Closed Engineer", is_kenya=True, status=JobStatus.closed, closed_at=now
        ).id,
        # still "open" in the table (next ingestion would close it) but past its deadline
        "expired": make_job(
            db, emp, "e", "Expired Engineer", is_kenya=True, expires_at=today - timedelta(days=1)
        ).id,
    }
    return ids


def test_list_never_contains_closed_or_expired(client: TestClient, db: Any) -> None:
    seed(db)
    body = client.get("/api/v1/jobs?limit=100").json()
    assert {j["title"] for j in body["items"]} == {"Live Engineer", "Ends Today"}
    assert body["total"] == 2
    assert all(j["status"] == "open" for j in body["items"])


def test_status_cannot_be_used_to_see_closed_jobs(client: TestClient, db: Any) -> None:
    seed(db)
    for query in ("status=closed", "status=all", "region=other&status=closed"):
        titles = {j["title"] for j in client.get(f"/api/v1/jobs?{query}").json()["items"]}
        assert "Closed Engineer" not in titles
        assert "Expired Engineer" not in titles


def test_detail_of_closed_or_expired_job_is_404(client: TestClient, db: Any) -> None:
    ids = seed(db)
    assert client.get(f"/api/v1/jobs/{ids['live']}").status_code == 200
    assert client.get(f"/api/v1/jobs/{ids['ends-today']}").status_code == 200
    for key in ("closed", "expired"):
        response = client.get(f"/api/v1/jobs/{ids[key]}")
        assert response.status_code == 404
        assert response.json()["error"]["code"] == "NOT_FOUND"


def test_new_jobs_exclude_closed_and_expired(client: TestClient, db: Any) -> None:
    seed(db)
    titles = {j["title"] for j in client.get("/api/v1/jobs/new").json()["items"]}
    assert titles == {"Live Engineer", "Ends Today"}


def test_stats_ignore_closed_and_expired(client: TestClient, db: Any) -> None:
    seed(db)
    titles = {t["title"] for t in client.get("/api/v1/stats/top-titles").json()["items"]}
    assert titles == {"live engineer", "ends today"}
    employers = client.get("/api/v1/stats/top-employers").json()["items"]
    assert [(e["employer_name"], e["count"]) for e in employers] == [("Bank", 2)]
    buckets = client.get("/api/v1/stats/postings-over-time").json()["items"]
    assert sum(b["count"] for b in buckets) == 2
    summary = client.get("/api/v1/stats/summary").json()
    assert summary["open_jobs"] == 2
    assert summary["kenya_open_jobs"] == 2
    assert summary["new_today"] == 2


def test_detail_of_closed_job_stays_readable_once_you_track_it(client: TestClient, db: Any) -> None:
    ids = seed(db)
    assert client.get(f"/api/v1/jobs/{ids['closed']}").status_code == 404
    decided = client.put(
        "/api/v1/hunt/decisions", json={"job_id": ids["closed"], "decision": "applied"}
    )
    assert decided.status_code in (200, 201), decided.text
    shown = client.get(f"/api/v1/jobs/{ids['closed']}")
    assert shown.status_code == 200
    assert shown.json()["status"] == "closed"
    # tracking one job does not expose the other closed or expired ones
    assert client.get(f"/api/v1/jobs/{ids['expired']}").status_code == 404

from datetime import datetime, timedelta
from typing import Any

from fastapi.testclient import TestClient

from job_radar.modules.ingestion.models import IngestionRun, RunStatus
from job_radar.modules.jobs.models import JobStatus
from job_radar.shared.utils import utcnow
from tests.factories import make_employer, make_job


def iso(value: datetime) -> str:
    return value.strftime("%Y-%m-%dT%H:%M:%SZ")


def seed(db: Any) -> None:
    now = utcnow()
    acme, globex = make_employer(db, "acme"), make_employer(db, "globex")
    make_job(
        db,
        acme,
        "1",
        "Java Developer",
        description_text="Spring Boot, JavaScript",
        now=now - timedelta(days=1),
    )
    make_job(
        db,
        acme,
        "2",
        "java  developer",
        description_text="We use C++ and Docker",
        now=now - timedelta(days=2),
    )
    make_job(
        db, globex, "3", "Data Analyst", description_text="Python, SQL", now=now - timedelta(days=9)
    )
    make_job(db, globex, "4", "Old", now=now - timedelta(days=60))


def test_top_titles_ranks_normalised_titles_in_range(client: TestClient, db: Any) -> None:
    seed(db)
    body = client.get("/api/v1/stats/top-titles?limit=5").json()
    assert [(i["title"], i["count"]) for i in body["items"]] == [
        ("java developer", 2),
        ("data analyst", 1),
    ]  # "old" is outside the default 30-day range
    assert "from" in body and "to" in body


def test_explicit_range_includes_older_jobs(client: TestClient, db: Any) -> None:
    seed(db)
    start = iso(utcnow() - timedelta(days=90))
    body = client.get(f"/api/v1/stats/top-titles?from={start}").json()
    assert {i["title"] for i in body["items"]} == {"java developer", "data analyst", "old"}


def test_top_employers(client: TestClient, db: Any) -> None:
    seed(db)
    items = client.get("/api/v1/stats/top-employers").json()["items"]
    assert [(i["employer_name"], i["count"]) for i in items] == [("Acme", 2), ("Globex", 1)]


def test_postings_over_time_is_zero_filled(client: TestClient, db: Any) -> None:
    seed(db)
    end = utcnow()
    start = end - timedelta(days=3)
    items = client.get(
        f"/api/v1/stats/postings-over-time?from={iso(start)}&to={iso(end)}&interval=day"
    ).json()["items"]
    assert len(items) >= 4
    assert sum(i["count"] for i in items) == 2
    assert any(i["count"] == 0 for i in items) or len(items) == 4
    starts = [datetime.fromisoformat(i["bucket_start"].replace("Z", "+00:00")) for i in items]
    assert all(s.hour == 0 and s.minute == 0 for s in starts)


def test_postings_over_time_weekly_buckets_start_on_monday(client: TestClient, db: Any) -> None:
    seed(db)
    start = iso(utcnow() - timedelta(days=30))
    items = client.get(f"/api/v1/stats/postings-over-time?from={start}&interval=week").json()[
        "items"
    ]
    assert sum(i["count"] for i in items) == 3
    for item in items:
        assert datetime.fromisoformat(item["bucket_start"].replace("Z", "+00:00")).weekday() == 0


def test_summary(client: TestClient, db: Any) -> None:
    now = utcnow()
    acme = make_employer(db, "acme")
    make_employer(db, "dormant", is_active=False)
    make_job(db, acme, "1", now=now)
    make_job(db, acme, "2", status=JobStatus.closed, closed_at=now, now=now - timedelta(days=5))
    make_job(
        db,
        acme,
        "3",
        status=JobStatus.closed,
        closed_at=now - timedelta(days=3),
        now=now - timedelta(days=9),
    )
    finished = now - timedelta(hours=1)
    db.add(IngestionRun(status=RunStatus.success, finished_at=finished))
    db.add(IngestionRun(status=RunStatus.failed, finished_at=now))
    db.commit()

    body = client.get("/api/v1/stats/summary").json()
    midnight_passed = now.hour == 0 and now.minute < 1  # tolerate running right at midnight
    assert body["open_jobs"] == 1
    assert body["employers_count"] == 1
    assert body["new_today"] == (0 if midnight_passed else 1)
    assert body["closed_today"] == 1 if not midnight_passed else True
    assert datetime.fromisoformat(body["last_successful_run_at"].replace("Z", "+00:00")) == finished


def test_summary_on_empty_database(client: TestClient) -> None:
    assert client.get("/api/v1/stats/summary").json() == {
        "open_jobs": 0,
        "new_today": 0,
        "kenya_open_jobs": 0,
        "kenya_new_today": 0,
        "closed_today": 0,
        "employers_count": 0,
        "last_successful_run_at": None,
    }


def test_invalid_range_and_limit(client: TestClient) -> None:
    bad = client.get("/api/v1/stats/top-titles?from=2026-10-10T00:00:00Z&to=2026-10-01T00:00:00Z")
    assert bad.status_code == 400
    assert client.get("/api/v1/stats/top-titles?limit=0").status_code == 422
    assert client.get("/api/v1/stats/postings-over-time?interval=month").status_code == 422

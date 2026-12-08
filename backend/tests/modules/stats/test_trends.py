from datetime import timedelta
from typing import Any

from fastapi.testclient import TestClient

from job_radar.modules.jobs.models import JobStatus
from job_radar.shared.utils import utcnow
from tests.factories import make_employer, make_job


def test_trends_count_new_and_closed_per_week(client: TestClient, db: Any) -> None:
    now = utcnow()
    emp = make_employer(db, "co", name="Co Ltd")
    make_job(db, emp, "a", "A", now=now)
    make_job(db, emp, "b", "B", now=now)
    make_job(db, emp, "c", "C", now=now - timedelta(weeks=2))
    make_job(
        db, emp, "d", "D", now=now - timedelta(weeks=2), status=JobStatus.closed, closed_at=now
    )

    body = client.get("/api/v1/stats/trends", params={"weeks": 4}).json()

    assert len(body["weeks"]) == 4
    assert sum(body["new_per_week"]) == 4
    assert body["new_per_week"][-1] == 2  # this week
    assert sum(body["closed_per_week"]) == 1
    assert body["employers"][0]["employer_name"] == "Co Ltd"
    assert body["employers"][0]["total"] == 4
    assert body["employers"][0]["new_per_week"] == body["new_per_week"]


def test_time_to_close_needs_three_closed_jobs(client: TestClient, db: Any) -> None:
    now = utcnow()
    busy = make_employer(db, "busy", name="Busy")
    few = make_employer(db, "few", name="Few")
    for i, days in enumerate((10, 20, 30)):
        make_job(
            db, busy, str(i), f"T{i}", now=now - timedelta(days=days),
            status=JobStatus.closed, closed_at=now,
        )  # fmt: skip
    make_job(db, few, "x", "X", now=now - timedelta(days=5), status=JobStatus.closed, closed_at=now)

    items = client.get("/api/v1/stats/time-to-close").json()["items"]

    assert [i["employer_name"] for i in items] == ["Busy"]
    assert items[0]["closed_jobs"] == 3
    assert items[0]["median_days"] == 20.0

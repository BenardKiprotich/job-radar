from datetime import timedelta
from typing import Any

from fastapi.testclient import TestClient

from job_radar.modules.jobs.models import JobStatus
from job_radar.shared.utils import utcnow
from tests.factories import make_employer, make_job


def _decide(client: TestClient, job_id: int, decision: str, **extra: Any) -> None:
    r = client.put("/api/v1/hunt/decisions", json={"job_id": job_id, "decision": decision, **extra})
    assert r.status_code == 200


def test_digest_lists_new_closing_followups_and_gone(client: TestClient, db: Any) -> None:
    now = utcnow()
    emp = make_employer(db, "bank", country="Kenya")
    fresh = make_job(db, emp, "fresh", "Java Developer", is_kenya=True, now=now).id
    closing = make_job(
        db, emp, "closing", "Integration Engineer", is_kenya=True, now=now,
        expires_at=now + timedelta(days=2),
    ).id  # fmt: skip
    applied = make_job(db, emp, "applied", "Backend Engineer", is_kenya=True, now=now).id
    gone = make_job(db, emp, "gone", "Platform Engineer", is_kenya=True, now=now).id
    _decide(client, closing, "saved")
    _decide(client, applied, "applied", follow_up_on=(now - timedelta(days=1)).date().isoformat())
    _decide(client, gone, "saved")
    # the saved posting disappears from the employer's page
    from job_radar.modules.jobs.models import Job

    row = db.get(Job, gone)
    row.status, row.closed_at = JobStatus.closed, now
    db.commit()

    body = client.get("/api/v1/digest").json()

    assert body["previous_visit_at"] is None
    assert fresh in {j["job_id"] for j in body["new_jobs"]}
    assert [j["job_id"] for j in body["closing_soon"]] == [closing]
    assert body["closing_soon"][0]["days_left"] == 2
    assert [j["job_id"] for j in body["follow_ups"]] == [applied]
    assert [j["job_id"] for j in body["gone"]] == [gone]


def test_marking_seen_moves_the_window(client: TestClient, db: Any) -> None:
    emp = make_employer(db, "co")
    make_job(db, emp, "a", "Developer")
    assert client.get("/api/v1/digest").json()["new_total"] == 1

    seen = client.post("/api/v1/digest/seen")
    assert seen.status_code == 200

    after = client.get("/api/v1/digest").json()
    assert after["new_total"] == 0
    assert after["previous_visit_at"] is not None
    # an explicit `since` still wins
    long_ago = (utcnow() - timedelta(days=3)).isoformat()
    assert client.get("/api/v1/digest", params={"since": long_ago}).json()["new_total"] == 1


def test_stale_applications_and_upcoming_interviews(client: TestClient, db: Any) -> None:
    from sqlalchemy import select

    from job_radar.modules.hunt.models import JobDecision

    now = utcnow()
    emp = make_employer(db, "bank2", country="Kenya")
    waiting = make_job(db, emp, "w", "Backend Engineer", is_kenya=True, now=now).id
    fresh = make_job(db, emp, "f", "Java Developer", is_kenya=True, now=now).id
    _decide(client, waiting, "applied")
    _decide(client, fresh, "applied")
    soon = (now + timedelta(days=2)).replace(microsecond=0).isoformat()
    client.put(
        "/api/v1/hunt/decisions",
        json={
            "job_id": fresh,
            "decision": "applied",
            "interviews": [{"at": soon, "kind": "Panel"}],
        },
    )
    # make the first application old
    row = db.scalars(select(JobDecision).where(JobDecision.external_id == "w")).one()
    row.history = [{"stage": "applied", "at": (now - timedelta(days=20)).isoformat()}]
    db.commit()

    body = client.get("/api/v1/digest").json()

    assert [j["job_id"] for j in body["stale_applications"]] == [waiting]
    assert body["stale_applications"][0]["days_in_stage"] >= 20
    assert [(i["job_id"], i["kind"]) for i in body["upcoming_interviews"]] == [(fresh, "Panel")]
    assert (
        client.get("/api/v1/digest", params={"stale_after_days": 30}).json()["stale_applications"]
        == []
    )

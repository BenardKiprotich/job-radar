from datetime import timedelta

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from job_radar.modules.jobs import service as jobs
from job_radar.modules.jobs.history import diff_lines
from job_radar.modules.sources.base import RawJob
from job_radar.shared.utils import utcnow
from tests.factories import make_employer


def _raw(description: str, title: str = "Engineer", location: str | None = "Nairobi") -> RawJob:
    return RawJob(
        external_id="1",
        title=title,
        url="https://x/1",
        description_text=description,
        location=location,
    )


def test_diff_lines_mark_added_and_removed() -> None:
    lines = diff_lines("a\nb\nc", "a\nB\nc\nd")
    assert [(line.op, line.text) for line in lines if line.op != " "] == [
        ("-", "b"),
        ("+", "B"),
        ("+", "d"),
    ]


def test_editing_a_posting_records_what_changed(client: TestClient, db: Session) -> None:
    emp = make_employer(db, "co")
    t0 = utcnow() - timedelta(days=2)
    jobs.sync_employer_jobs(db, emp.id, [_raw("Java\nSpring")], t0)
    db.commit()
    job_id = client.get("/api/v1/jobs").json()["items"][0]["id"]
    assert client.get(f"/api/v1/jobs/{job_id}/history").json()["changes"] == []

    jobs.sync_employer_jobs(
        db, emp.id, [_raw("Java\nSpring\nKafka", "Senior Engineer", "Mombasa")], utcnow()
    )
    db.commit()

    changes = client.get(f"/api/v1/jobs/{job_id}/history").json()["changes"]
    assert len(changes) == 1
    fields = {f["field"]: (f["before"], f["after"]) for f in changes[0]["fields"]}
    assert fields["title"] == ("Engineer", "Senior Engineer")
    assert fields["location"] == ("Nairobi", "Mombasa")
    assert {"op": "+", "text": "Kafka"} in changes[0]["description_diff"]


def test_unchanged_posting_adds_no_revision(client: TestClient, db: Session) -> None:
    emp = make_employer(db, "co2")
    for _ in range(2):
        jobs.sync_employer_jobs(db, emp.id, [_raw("same")], utcnow())
        db.commit()
    job_id = client.get("/api/v1/jobs").json()["items"][0]["id"]
    assert client.get(f"/api/v1/jobs/{job_id}/history").json()["changes"] == []

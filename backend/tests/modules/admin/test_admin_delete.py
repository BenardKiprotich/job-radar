from datetime import timedelta
from typing import Any

from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from job_radar.config.database import get_db
from job_radar.config.settings import Settings, get_settings
from job_radar.main import create_app
from job_radar.modules.employers.models import Employer
from job_radar.modules.hunt.models import DecisionType, JobDecision
from job_radar.modules.ingestion.models import (
    EmployerRunStatus,
    IngestionRun,
    IngestionRunEmployer,
    JobSighting,
    RunStatus,
)
from job_radar.modules.jobs.models import Job, JobStatus
from job_radar.shared.utils import utcnow
from tests.factories import make_employer, make_job


def count(db: Session, model: Any) -> int:
    db.expire_all()
    return int(db.scalar(select(func.count()).select_from(model)) or 0)


def seed(db: Session) -> dict[str, Any]:
    now = utcnow()
    a = make_employer(db, "alpha")
    b = make_employer(db, "beta")
    run = IngestionRun(status=RunStatus.success, finished_at=now)
    db.add(run)
    db.commit()
    db.add(
        IngestionRunEmployer(
            run_id=run.id, employer_id=a.id, status=EmployerRunStatus.success, duration_ms=5
        )
    )
    jobs = {
        "old_a": make_job(db, a, "1", "Old A", now=now - timedelta(days=40)),
        "mid_a": make_job(db, a, "2", "Mid A", now=now - timedelta(days=20),
                          status=JobStatus.closed, closed_at=now - timedelta(days=5)),
        "new_a": make_job(db, a, "3", "New A", now=now - timedelta(days=1)),
        "old_b": make_job(db, b, "4", "Old B", now=now - timedelta(days=40)),
    }  # fmt: skip
    for job in jobs.values():
        db.add(JobSighting(job_id=job.id, run_id=run.id, seen_at=now))
    db.add(JobDecision(employer_id=a.id, external_id="1", decision=DecisionType.applied))
    db.add(JobDecision(employer_id=b.id, external_id="4", decision=DecisionType.saved))
    db.commit()
    return {"a": a, "b": b, "run": run, "jobs": jobs, "now": now}


def day(offset: int) -> str:
    return (utcnow() + timedelta(days=offset)).date().isoformat()


# ---------------------------------------------------------------- DELETE /admin/jobs


def test_dry_run_reports_counts_and_deletes_nothing(client: TestClient, db: Session) -> None:
    seed(db)
    body = client.delete(f"/api/v1/admin/jobs?to={day(-30)}&dry_run=true").json()
    assert body == {
        "dry_run": True, "jobs_matched": 2, "jobs_deleted": 0,
        "sightings_deleted": 2, "decisions_deleted": 0,
    }  # fmt: skip
    assert count(db, Job) == 4


def test_date_range_delete_cascades_to_sightings_but_keeps_decisions_by_default(
    client: TestClient, db: Session
) -> None:
    seed(db)
    body = client.delete(f"/api/v1/admin/jobs?to={day(-30)}&confirm=true").json()
    assert (body["jobs_deleted"], body["sightings_deleted"], body["decisions_deleted"]) == (2, 2, 0)
    assert {j.title for j in db.scalars(select(Job))} == {"Mid A", "New A"}
    assert count(db, JobSighting) == 2  # the surviving jobs' sightings are untouched
    assert count(db, JobDecision) == 2  # your applied / saved history is kept


def test_include_decisions_removes_marks_for_the_deleted_jobs_only(
    client: TestClient, db: Session
) -> None:
    seed(db)
    body = client.delete(
        f"/api/v1/admin/jobs?to={day(-30)}&include_decisions=true&confirm=true"
    ).json()
    assert body["decisions_deleted"] == 2
    assert count(db, JobDecision) == 0
    seeded = client.delete(
        "/api/v1/admin/jobs?employer_id=999&include_decisions=true&confirm=true"
    ).json()
    assert seeded["jobs_deleted"] == 0


def test_filters_combine(client: TestClient, db: Session) -> None:
    ctx = seed(db)
    # only employer alpha, only closed jobs
    body = client.delete(
        f"/api/v1/admin/jobs?employer_id={ctx['a'].id}&status=closed&confirm=true"
    ).json()
    assert body["jobs_deleted"] == 1
    assert {j.title for j in db.scalars(select(Job))} == {"Old A", "New A", "Old B"}


def test_range_is_inclusive_of_whole_days_and_by_field(client: TestClient, db: Session) -> None:
    seed(db)
    # closed_at is only set on "Mid A" (5 days ago)
    body = client.delete(
        f"/api/v1/admin/jobs?by=closed_at&from={day(-5)}&to={day(-5)}&dry_run=true"
    ).json()
    assert body["jobs_matched"] == 1


def test_requires_a_filter_or_everything(client: TestClient, db: Session) -> None:
    seed(db)
    refused = client.delete("/api/v1/admin/jobs?confirm=true")
    assert refused.status_code == 400
    assert count(db, Job) == 4
    ok = client.delete("/api/v1/admin/jobs?everything=true&confirm=true").json()
    assert ok["jobs_deleted"] == 4
    assert count(db, Job) == 0
    assert count(db, JobSighting) == 0


def test_requires_confirm(client: TestClient, db: Session) -> None:
    seed(db)
    response = client.delete(f"/api/v1/admin/jobs?to={day(-30)}")
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "BAD_REQUEST"
    assert count(db, Job) == 4


def test_from_after_to_is_rejected(client: TestClient) -> None:
    assert (
        client.delete(f"/api/v1/admin/jobs?from={day(0)}&to={day(-3)}&dry_run=true").status_code
        == 400
    )


# ---------------------------------------------------------------- DELETE /admin/data


def test_wipe_jobs_scope_keeps_runs_employers_and_decisions(
    client: TestClient, db: Session
) -> None:
    seed(db)
    body = client.delete("/api/v1/admin/data?scope=jobs&confirm=true").json()
    assert (body["jobs"], body["sightings"]) == (4, 4)
    assert count(db, Job) == 0
    assert count(db, JobSighting) == 0
    assert count(db, IngestionRun) == 1
    assert count(db, Employer) == 2
    assert count(db, JobDecision) == 2


def test_wipe_history_also_removes_runs_and_their_rows(client: TestClient, db: Session) -> None:
    seed(db)
    body = client.delete("/api/v1/admin/data?scope=history&confirm=true").json()
    assert (body["ingestion_runs"], body["ingestion_run_employers"]) == (1, 1)
    assert count(db, IngestionRun) == 0
    assert count(db, IngestionRunEmployer) == 0
    assert count(db, Employer) == 2


def test_wipe_all_needs_the_phrase_and_removes_everything(client: TestClient, db: Session) -> None:
    seed(db)
    assert client.delete("/api/v1/admin/data?scope=all&confirm=true").status_code == 400
    assert count(db, Employer) == 2
    wrong = client.delete("/api/v1/admin/data?scope=all&confirm=true&confirm_text=yes")
    assert wrong.status_code == 400
    ok = client.delete(
        "/api/v1/admin/data?scope=all&confirm=true&confirm_text=DELETE%20EVERYTHING"
    ).json()
    assert (ok["employers"], ok["jobs"], ok["decisions"], ok["ingestion_runs"]) == (2, 4, 2, 1)
    for model in (Employer, Job, JobSighting, JobDecision, IngestionRun, IngestionRunEmployer):
        assert count(db, model) == 0


def test_wipe_dry_run_previews_without_deleting_even_for_all(
    client: TestClient, db: Session
) -> None:
    seed(db)
    body = client.delete("/api/v1/admin/data?scope=all&dry_run=true").json()
    assert body["dry_run"] is True
    assert (body["employers"], body["jobs"], body["decisions"]) == (2, 4, 2)
    assert count(db, Employer) == 2


def test_wipe_requires_confirm_and_a_valid_scope(client: TestClient, db: Session) -> None:
    seed(db)
    assert client.delete("/api/v1/admin/data?scope=jobs").status_code == 400
    assert client.delete("/api/v1/admin/data?scope=nope&confirm=true").status_code == 422
    assert client.delete("/api/v1/admin/data").status_code == 422
    assert count(db, Job) == 4


def test_admin_endpoints_require_the_api_key_when_configured(
    settings: Settings, db: Session
) -> None:
    seed(db)
    locked = settings.model_copy(update={"api_key": "k"})
    app = create_app(locked)
    app.dependency_overrides[get_settings] = lambda: locked
    app.dependency_overrides[get_db] = lambda: db
    client = TestClient(app)
    for url in (
        "/api/v1/admin/jobs?everything=true&confirm=true",
        "/api/v1/admin/data?scope=jobs&confirm=true",
    ):
        assert client.delete(url).status_code == 401
    assert count(db, Job) == 4
    ok = client.delete("/api/v1/admin/data?scope=jobs&confirm=true", headers={"X-API-Key": "k"})
    assert ok.status_code == 200

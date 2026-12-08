from datetime import timedelta
from typing import Any

from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import sessionmaker
from typer.testing import CliRunner

from job_radar import cli
from job_radar.config.database import get_db
from job_radar.config.settings import Settings, get_settings
from job_radar.main import create_app
from job_radar.modules.ingestion.models import IngestionRun, JobSighting
from job_radar.modules.jobs.models import Job, JobStatus
from job_radar.shared.utils import utcnow
from tests.factories import make_employer, make_job


def seed(db: Any) -> dict[str, int]:
    now = utcnow()
    emp = make_employer(db)
    run = IngestionRun()
    db.add(run)
    db.commit()
    old_closed = make_job(
        db, emp, "old", status=JobStatus.closed, closed_at=now - timedelta(days=100)
    )
    recent_closed = make_job(
        db, emp, "recent", status=JobStatus.closed, closed_at=now - timedelta(days=2)
    )
    still_open = make_job(db, emp, "open")
    for job in (old_closed, recent_closed, still_open):
        db.add(JobSighting(job_id=job.id, run_id=run.id, seen_at=now))
    db.commit()
    return {"old": old_closed.id, "recent": recent_closed.id, "open": still_open.id}


def cutoff(days_ago: int) -> str:
    return (utcnow() - timedelta(days=days_ago)).date().isoformat()


def test_requires_confirm(client: TestClient, db: Any) -> None:
    seed(db)
    response = client.delete(f"/api/v1/admin/jobs/purge?before={cutoff(30)}")
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "BAD_REQUEST"
    assert db.scalar(select(func.count()).select_from(Job)) == 3


def test_deletes_only_old_closed_jobs_and_their_sightings(client: TestClient, db: Any) -> None:
    ids = seed(db)
    response = client.delete(f"/api/v1/admin/jobs/purge?before={cutoff(30)}&confirm=true")
    assert response.status_code == 200
    assert response.json()["jobs_deleted"] == 1
    assert response.json()["sightings_deleted"] == 1
    db.expire_all()
    remaining = {j.id for j in db.scalars(select(Job))}
    assert remaining == {ids["recent"], ids["open"]}
    assert db.scalar(select(func.count()).select_from(JobSighting)) == 2


def test_open_jobs_are_never_purged(client: TestClient, db: Any) -> None:
    seed(db)
    tomorrow = (utcnow() + timedelta(days=1)).date().isoformat()
    body = client.delete(f"/api/v1/admin/jobs/purge?before={tomorrow}&confirm=true").json()
    assert body["jobs_deleted"] == 2  # both closed jobs, never the open one
    db.expire_all()
    assert db.scalar(select(func.count()).select_from(Job).where(Job.status == JobStatus.open)) == 1


def test_validation_and_auth(settings: Settings, db: Any) -> None:
    locked = settings.model_copy(update={"api_key": "k"})
    app = create_app(locked)
    app.dependency_overrides[get_settings] = lambda: locked
    app.dependency_overrides[get_db] = lambda: db
    client = TestClient(app)
    url = f"/api/v1/admin/jobs/purge?before={cutoff(30)}&confirm=true"
    assert client.delete(url).status_code == 401
    assert client.delete(url, headers={"X-API-Key": "k"}).status_code == 200
    bad = client.delete(
        "/api/v1/admin/jobs/purge?before=yesterday&confirm=true", headers={"X-API-Key": "k"}
    )
    assert bad.status_code == 422


def test_cli_purge(db: Any, engine: Any, monkeypatch: Any, tmp_path: Any) -> None:
    seed(db)
    monkeypatch.setattr(
        cli, "get_sessionmaker", lambda: sessionmaker(bind=engine, expire_on_commit=False)
    )
    monkeypatch.setattr(cli, "configure_logging", lambda settings: None)
    runner = CliRunner()

    refused = runner.invoke(cli.app, ["purge", "--before", cutoff(30)])
    assert refused.exit_code == 2

    ok = runner.invoke(cli.app, ["purge", "--before", cutoff(30), "--confirm"])
    assert ok.exit_code == 0
    assert "purged 1 closed jobs and 1 sightings" in ok.output

    bad = runner.invoke(cli.app, ["purge", "--before", "nonsense", "--confirm"])
    assert bad.exit_code != 0

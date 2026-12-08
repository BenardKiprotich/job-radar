import json
from pathlib import Path
from typing import Any

import httpx
import pytest
import respx
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from job_radar.config.database import get_sessionmaker
from job_radar.config.settings import Settings, get_settings
from job_radar.main import create_app
from job_radar.modules.employers.models import AtsType
from job_radar.modules.ingestion import service as ingestion
from job_radar.modules.ingestion.models import JobSighting
from job_radar.modules.jobs.models import Job, JobStatus
from tests.factories import make_employer

FIXTURES = Path(__file__).parents[2] / "fixtures"

# These tests are about run orchestration, not the age limit: keep every fixture job.
pytestmark = pytest.mark.usefixtures("no_age_limit")
GREENHOUSE = json.loads((FIXTURES / "greenhouse.json").read_text())


def _client(settings: Settings, db: Session, engine: Any) -> TestClient:
    from sqlalchemy.orm import sessionmaker

    from job_radar.config.database import get_db

    fast = settings.model_copy(
        update={
            "scrape_host_delay_seconds": 0,
            "scrape_backoff_seconds": 0,
            "scrape_max_retries": 0,
        }
    )
    app = create_app(fast)
    app.dependency_overrides[get_settings] = lambda: fast
    app.dependency_overrides[get_db] = lambda: db
    app.dependency_overrides[get_sessionmaker] = lambda: sessionmaker(
        bind=engine, expire_on_commit=False
    )
    return TestClient(app, raise_server_exceptions=False)


@respx.mock
def test_run_via_api_ingests_and_records_sightings(
    db: Session, engine: Any, settings: Settings
) -> None:
    emp = make_employer(db, "acme")
    respx.get("https://boards-api.greenhouse.io/v1/boards/acme/jobs").mock(
        return_value=httpx.Response(200, json=GREENHOUSE)
    )
    client = _client(settings, db, engine)

    started = client.post("/api/v1/ingestion/runs")
    assert started.status_code == 202
    run_id = started.json()["id"]

    db.expire_all()
    detail = client.get(f"/api/v1/ingestion/runs/{run_id}").json()
    assert detail["status"] == "success"
    assert (detail["employers_attempted"], detail["jobs_found"], detail["jobs_new"]) == (1, 2, 2)
    assert detail["finished_at"] is not None
    assert detail["employers"][0]["employer_slug"] == "acme"
    assert detail["employers"][0]["jobs_found"] == 2

    assert db.scalar(select(func.count()).select_from(Job).where(Job.employer_id == emp.id)) == 2
    assert db.scalar(select(func.count()).select_from(JobSighting)) == 2

    listing = client.get("/api/v1/ingestion/runs").json()
    assert listing["total"] == 1
    assert listing["items"][0]["id"] == run_id


@respx.mock
def test_one_failing_employer_does_not_abort_the_run(
    db: Session, engine: Any, settings: Settings
) -> None:
    make_employer(db, "good")
    make_employer(db, "bad", ats_type=AtsType.lever)
    respx.get("https://boards-api.greenhouse.io/v1/boards/good/jobs").mock(
        return_value=httpx.Response(200, json=GREENHOUSE)
    )
    respx.get("https://api.lever.co/v0/postings/bad").mock(return_value=httpx.Response(404))
    client = _client(settings, db, engine)

    run_id = client.post("/api/v1/ingestion/runs").json()["id"]
    db.expire_all()
    run = client.get(f"/api/v1/ingestion/runs/{run_id}").json()
    assert run["status"] == "partial"
    assert (run["employers_attempted"], run["employers_failed"], run["jobs_new"]) == (2, 1, 2)
    failed = next(e for e in run["employers"] if e["status"] == "failed")
    assert failed["employer_slug"] == "bad"
    assert "404" in failed["error_message"]


@respx.mock
def test_single_employer_run_and_unknown_slug(db: Session, engine: Any, settings: Settings) -> None:
    make_employer(db, "a")
    make_employer(db, "b")
    respx.get("https://boards-api.greenhouse.io/v1/boards/a/jobs").mock(
        return_value=httpx.Response(200, json=GREENHOUSE)
    )
    client = _client(settings, db, engine)
    assert client.post("/api/v1/ingestion/runs?employer_slug=nope").status_code == 404
    run_id = client.post("/api/v1/ingestion/runs?employer_slug=a").json()["id"]
    db.expire_all()
    assert client.get(f"/api/v1/ingestion/runs/{run_id}").json()["employers_attempted"] == 1


@respx.mock
def test_second_run_closes_removed_jobs(db: Session, engine: Any, settings: Settings) -> None:
    make_employer(db, "acme")
    route = respx.get("https://boards-api.greenhouse.io/v1/boards/acme/jobs")
    client = _client(settings, db, engine)

    route.mock(return_value=httpx.Response(200, json=GREENHOUSE))
    client.post("/api/v1/ingestion/runs")
    db.expire_all()

    one_left = {"jobs": GREENHOUSE["jobs"][:1]}
    route.mock(return_value=httpx.Response(200, json=one_left))
    second = client.post("/api/v1/ingestion/runs").json()["id"]
    db.expire_all()

    detail = client.get(f"/api/v1/ingestion/runs/{second}").json()
    assert (detail["jobs_found"], detail["jobs_new"], detail["jobs_closed"]) == (1, 0, 1)
    statuses = sorted(j.status.value for j in db.scalars(select(Job)))
    assert statuses == [JobStatus.closed.value, JobStatus.open.value]


def test_concurrent_run_is_rejected(db: Session, engine: Any, settings: Settings) -> None:
    ingestion.start_run(db)  # leaves a run in "running"
    client = _client(settings, db, engine)
    response = client.post("/api/v1/ingestion/runs")
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "CONFLICT"


def test_get_unknown_run_is_404(client: TestClient) -> None:
    assert client.get("/api/v1/ingestion/runs/999").json()["error"]["code"] == "NOT_FOUND"


@respx.mock
def test_partial_response_does_not_close_the_board_and_is_flagged(
    db: Session, engine: Any, settings: Settings
) -> None:
    from job_radar.modules.sources.base import RawJob
    from job_radar.shared.utils import utcnow

    emp = make_employer(db, "acme")
    from job_radar.modules.jobs import service as jobs_service

    jobs_service.sync_employer_jobs(
        db,
        emp.id,
        [RawJob(external_id=f"x{i}", title=f"Old {i}", url=f"https://x/{i}") for i in range(10)],
        utcnow(),
    )
    db.commit()
    respx.get("https://boards-api.greenhouse.io/v1/boards/acme/jobs").mock(
        return_value=httpx.Response(200, json=GREENHOUSE)  # only 2 jobs come back
    )
    client = _client(settings, db, engine)

    run_id = client.post("/api/v1/ingestion/runs").json()["id"]
    db.expire_all()
    detail = client.get(f"/api/v1/ingestion/runs/{run_id}").json()
    assert detail["status"] == "success"
    assert detail["jobs_closed"] == 0
    note = detail["employers"][0]["error_message"]
    assert note is not None
    assert note.startswith("Warning: source listed 2 of 10 open jobs")
    assert (
        db.scalar(select(func.count()).select_from(Job).where(Job.status == JobStatus.open)) == 12
    )


@respx.mock
def test_testing_a_source_reports_what_came_back_and_stores_nothing(
    db: Session, engine: Any, settings: Settings
) -> None:
    emp = make_employer(db, "acme")
    respx.get("https://boards-api.greenhouse.io/v1/boards/acme/jobs").mock(
        return_value=httpx.Response(200, json=GREENHOUSE)
    )
    client = _client(settings, db, engine)

    body = client.post(f"/api/v1/ingestion/employers/{emp.id}/test").json()

    assert body["ok"] is True and body["jobs_found"] == len(GREENHOUSE["jobs"])
    assert 1 <= len(body["sample_titles"]) <= 5
    assert body["skipped_old"] == 0
    assert body["error"] is None and body["suggestion"] is None
    assert db.scalar(select(func.count()).select_from(Job)) == 0  # nothing was stored


@respx.mock
def test_testing_a_broken_source_explains_what_to_try(
    db: Session, engine: Any, settings: Settings
) -> None:
    emp = make_employer(db, "gone")
    respx.get("https://boards-api.greenhouse.io/v1/boards/gone/jobs").mock(
        return_value=httpx.Response(404)
    )
    client = _client(settings, db, engine)

    body = client.post(f"/api/v1/ingestion/employers/{emp.id}/test").json()

    assert body["ok"] is False and body["jobs_found"] == 0
    assert body["error"] and "address no longer exists" in body["suggestion"]
    assert client.post("/api/v1/ingestion/employers/99999/test").status_code == 404


def test_fix_suggestions_by_health_and_error() -> None:
    assert ingestion.suggest_fix("healthy", None) is None
    assert "Not scanned yet" in (ingestion.suggest_fix("never_run", None) or "")
    assert "no vacancies" in (ingestion.suggest_fix("empty", None) or "")
    assert "selector" in (ingestion.suggest_fix("failing", "SourceError: item_selector 'x'") or "")
    assert "blocking" in (ingestion.suggest_fix("failing", "HTTP 403 Forbidden") or "")
    assert "temporary" in (ingestion.suggest_fix("failing", "ReadTimeout") or "")
    tail = ingestion.suggest_fix("failing", "weird", failures=6) or ""
    assert "Press Test" in tail and "consider pausing" in tail


def test_employer_default_location_fills_jobs_that_state_none() -> None:
    from job_radar.modules.sources.base import RawJob

    emp = make_employer_object({"default_location": "Nairobi, Kenya"})
    jobs = [
        RawJob(external_id="1", title="A", url="https://x/1"),
        RawJob(external_id="2", title="B", url="https://x/2", location="Mombasa"),
    ]

    filled = ingestion._with_default_location(emp, jobs)

    assert [j.location for j in filled] == ["Nairobi, Kenya", "Mombasa"]
    assert ingestion._with_default_location(make_employer_object({}), jobs) == jobs


def make_employer_object(config: dict[str, Any]) -> Any:
    from job_radar.modules.employers.models import Employer

    return Employer(
        name="X", slug="x", careers_url="https://x.example", ats_type=AtsType.greenhouse,
        selector_config=config,
    )  # fmt: skip

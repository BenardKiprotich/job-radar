from datetime import timedelta
from typing import Any

from fastapi.testclient import TestClient

from job_radar.modules.ingestion.models import (
    EmployerRunStatus,
    IngestionRun,
    IngestionRunEmployer,
    RunStatus,
)
from job_radar.shared.utils import utcnow
from tests.factories import make_employer, make_job


def _run(db: Any, results: dict[int, tuple[EmployerRunStatus, int, str | None]], age: int) -> None:
    run = IngestionRun(
        started_at=utcnow() - timedelta(days=age), status=RunStatus.success, employers_attempted=0
    )
    db.add(run)
    db.flush()
    for employer_id, (status, found, error) in results.items():
        db.add(
            IngestionRunEmployer(
                run_id=run.id,
                employer_id=employer_id,
                status=status,
                jobs_found=found,
                error_message=error,
            )
        )
    db.commit()


def test_health_classifies_and_orders_employers(client: TestClient, db: Any) -> None:
    ok = make_employer(db, "ok")
    broken = make_employer(db, "broken")
    empty = make_employer(db, "empty")
    make_employer(db, "fresh")
    make_employer(db, "off", is_active=False)
    make_job(db, ok, "1")
    S, F = EmployerRunStatus.success, EmployerRunStatus.failed
    _run(db, {ok.id: (S, 5, None), broken.id: (S, 3, None), empty.id: (S, 2, None)}, age=3)
    _run(db, {ok.id: (S, 6, None), broken.id: (F, 0, "timeout"), empty.id: (S, 0, None)}, age=2)
    _run(db, {ok.id: (S, 6, None), broken.id: (F, 0, "HTTP 404")}, age=1)

    rows = client.get("/api/v1/ingestion/employers/health").json()["items"]

    assert [r["employer_slug"] for r in rows] == ["broken", "empty", "fresh", "ok"]
    by = {r["employer_slug"]: r for r in rows}
    assert by["broken"]["health"] == "failing"
    assert by["broken"]["consecutive_failures"] == 2
    assert by["broken"]["last_error"] == "HTTP 404"
    assert by["broken"]["last_success_at"] is not None
    assert by["empty"]["health"] == "empty"
    assert by["fresh"]["health"] == "never_run"
    assert by["ok"]["health"] == "healthy"
    assert by["ok"]["open_jobs"] == 1
    assert by["ok"]["suggestion"] is None
    assert "address no longer exists" in by["broken"]["suggestion"]
    assert "no vacancies" in by["empty"]["suggestion"]
    assert "Not scanned yet" in by["fresh"]["suggestion"]
    assert [r["jobs_found"] for r in by["ok"]["recent"]] == [5, 6, 6]  # oldest first


def test_runs_can_be_searched_by_employer_error_id_and_status(client: TestClient, db: Any) -> None:
    a = make_employer(db, "safaricom")
    b = make_employer(db, "equity")
    S, F = EmployerRunStatus.success, EmployerRunStatus.failed
    _run(db, {a.id: (S, 3, None)}, age=2)
    _run(db, {b.id: (F, 0, "HTTP 503 from upstream")}, age=1)
    ids = [r["id"] for r in client.get("/api/v1/ingestion/runs").json()["items"]]
    first, second = sorted(ids)

    def found(**params: Any) -> list[int]:
        return [
            r["id"] for r in client.get("/api/v1/ingestion/runs", params=params).json()["items"]
        ]

    assert found(q="safari") == [first]
    assert found(q="503") == [second]
    assert found(q=f"#{second}") == [second]
    assert found(q="nope") == []
    assert set(found(status="success")) == {first, second}
    assert found(status="failed") == []

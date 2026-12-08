from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Depends, Path, Query
from sqlalchemy.orm import Session, sessionmaker

from job_radar.config.database import get_db, get_sessionmaker
from job_radar.config.settings import Settings, get_settings
from job_radar.modules.employers import service as employers_service
from job_radar.modules.ingestion import service
from job_radar.modules.ingestion.models import RunStatus
from job_radar.modules.ingestion.schemas import (
    EmployerHealthReport,
    IngestionRunDetail,
    IngestionRunOut,
    SourceTestOut,
)
from job_radar.shared.auth import require_api_key
from job_radar.shared.pagination import PageParams, page_params
from job_radar.shared.schemas import Page, error_responses

router = APIRouter(prefix="/ingestion", tags=["Ingestion"])

DbSession = Annotated[Session, Depends(get_db)]


@router.post(
    "/runs",
    operation_id="start_ingestion_run",
    summary="Start an ingestion run",
    description=(
        "Creates a run and executes it in the background; returns immediately with the run id. "
        "Poll `GET /ingestion/runs/{id}` for progress. Fails with 409 if a run is already in "
        "progress. Requires X-API-Key when auth is enabled."
    ),
    response_model=IngestionRunOut,
    status_code=202,
    dependencies=[Depends(require_api_key)],
    responses=error_responses(401, 404, 409, 422, 500),
)
def start_ingestion_run(
    db: DbSession,
    background_tasks: BackgroundTasks,
    session_factory: Annotated["sessionmaker[Session]", Depends(get_sessionmaker)],
    settings: Annotated[Settings, Depends(get_settings)],
    employer_slug: Annotated[
        str | None,
        Query(
            description="Only ingest this employer (default: all active employers).",
            examples=["stripe"],
        ),
    ] = None,
) -> IngestionRunOut:
    if employer_slug is not None:
        employers_service.employers_for_ingestion(db, employer_slug)  # 404 early if unknown
    run = service.start_run(db)
    # Sync background functions run in a worker thread after the response is sent.
    background_tasks.add_task(service.execute_run, run.id, employer_slug, session_factory, settings)
    return service.get_run_summary(db, run.id)


@router.get(
    "/runs",
    operation_id="list_ingestion_runs",
    summary="List ingestion runs",
    description="Paginated list of runs, newest first. Filter by status or search by run id, employer or error text.",
    response_model=Page[IngestionRunOut],
    responses=error_responses(422, 500),
)
def list_ingestion_runs(
    db: DbSession,
    params: Annotated[PageParams, Depends(page_params)],
    q: Annotated[
        str | None,
        Query(
            min_length=1,
            max_length=200,
            description=(
                "Runs whose id equals this number, or that fetched an employer whose name or "
                "slug contains this text, or that recorded an error containing it."
            ),
            examples=["safaricom"],
        ),
    ] = None,
    status: Annotated[
        RunStatus | None,
        Query(description="Only runs with this status.", examples=["failed"]),
    ] = None,
) -> Page[IngestionRunOut]:
    return service.list_runs(db, limit=params.limit, offset=params.offset, q=q, status=status)


@router.get(
    "/employers/health",
    operation_id="get_employer_health",
    summary="Employer source health",
    description=(
        "One row per active employer: whether its latest fetch worked, how many fetches in a "
        "row failed, when it last succeeded, and its recent job counts. Failing and empty "
        "sources come first — a source that silently returns nothing usually means a broken "
        "identifier or selector."
    ),
    response_model=EmployerHealthReport,
    responses=error_responses(500),
)
def get_employer_health(db: DbSession) -> EmployerHealthReport:
    return EmployerHealthReport(items=service.employer_health(db))


@router.post(
    "/employers/{employer_id}/test",
    operation_id="test_employer_source",
    summary="Test one employer's source",
    description=(
        "Fetches the employer's careers source right now and reports how many postings it "
        "returned, a few titles, any error and what to try next. Nothing is stored and no job "
        "is opened or closed, so it is safe to run while fixing a source. Can take up to a "
        "minute for slow sites. Requires X-API-Key when auth is enabled."
    ),
    response_model=SourceTestOut,
    dependencies=[Depends(require_api_key)],
    responses=error_responses(401, 404, 422, 500),
)
def test_employer_source(
    employer_id: Annotated[int, Path(description="Employer id.", examples=[35])],
    db: DbSession,
    settings: Annotated[Settings, Depends(get_settings)],
) -> SourceTestOut:
    return service.test_employer(db, employer_id, settings)


@router.get(
    "/runs/{run_id}",
    operation_id="get_ingestion_run",
    summary="Get an ingestion run",
    description="One run with its per-employer results.",
    response_model=IngestionRunDetail,
    responses=error_responses(404, 422, 500),
)
def get_ingestion_run(
    run_id: Annotated[int, Path(description="Run id.", examples=[12])], db: DbSession
) -> IngestionRunDetail:
    return service.get_run(db, run_id)

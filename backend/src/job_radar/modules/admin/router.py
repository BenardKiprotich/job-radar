from datetime import date
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from job_radar.config.database import get_db
from job_radar.modules.admin import service
from job_radar.modules.admin.schemas import DeleteJobsResult, WipeResult, WipeScope
from job_radar.modules.jobs.models import JobStatus
from job_radar.shared.auth import require_api_key
from job_radar.shared.schemas import error_responses

router = APIRouter(prefix="/admin", tags=["Admin"], dependencies=[Depends(require_api_key)])

DbSession = Annotated[Session, Depends(get_db)]


@router.delete(
    "/jobs",
    operation_id="delete_jobs",
    summary="Delete jobs by date range / employer / status",
    description=(
        "**Irreversible.** Deletes the jobs matching *all* given filters, cascading to their "
        "per-run sightings (and, with `include_decisions=true`, your saved / applied / "
        "ruled-out marks for them). `from` / `to` are whole days (UTC), inclusive, applied to "
        "the date selected by `by`. At least one filter, or `everything=true`, is required. "
        "Use `dry_run=true` first to see the counts without deleting; a real delete also needs "
        "`confirm=true`. Open jobs can be deleted too; they will reappear on the next "
        "ingestion run if the employer still lists them. Requires X-API-Key when auth is enabled."
    ),
    response_model=DeleteJobsResult,
    responses=error_responses(400, 401, 422, 500),
)
def delete_jobs(
    db: DbSession,
    from_date: Annotated[
        date | None,
        Query(
            alias="from",
            description="First day to include (UTC, YYYY-MM-DD).",
            examples=["2026-09-01"],
        ),
    ] = None,
    to_date: Annotated[
        date | None,
        Query(
            alias="to",
            description="Last day to include (UTC, YYYY-MM-DD), inclusive.",
            examples=["2026-09-30"],
        ),
    ] = None,
    by: Annotated[
        Literal["first_seen_at", "last_seen_at", "posted_at", "closed_at"],
        Query(description="Which date the range applies to.", examples=["first_seen_at"]),
    ] = "first_seen_at",
    employer_id: Annotated[
        int | None, Query(description="Only this employer's jobs.", examples=[3])
    ] = None,
    status: Annotated[
        JobStatus | None, Query(description="Only open or only closed jobs.", examples=["closed"])
    ] = None,
    everything: Annotated[
        bool,
        Query(
            description="Required to delete every job when no other filter is given.",
            examples=[False],
        ),
    ] = False,
    include_decisions: Annotated[
        bool,
        Query(
            description="Also delete your saved / applied / ruled-out marks for these jobs.",
            examples=[False],
        ),
    ] = False,
    dry_run: Annotated[
        bool, Query(description="Preview: return the counts and delete nothing.", examples=[True])
    ] = False,
    confirm: Annotated[
        bool, Query(description="Must be true for a real delete.", examples=[True])
    ] = False,
) -> DeleteJobsResult:
    return service.delete_jobs(
        db,
        by=by,
        from_date=from_date,
        to_date=to_date,
        employer_id=employer_id,
        status=status,
        everything=everything,
        include_decisions=include_decisions,
        dry_run=dry_run,
        confirm=confirm,
    )


@router.delete(
    "/data",
    operation_id="wipe_data",
    summary="Wipe stored data by scope",
    description=(
        "**Irreversible.** `scope=jobs` deletes all jobs and their sightings. `scope=history` "
        "also deletes ingestion runs and their per-employer results. `scope=all` is a full "
        "reset: additionally deletes every employer and every decision, and also requires "
        "`confirm_text=DELETE EVERYTHING`. Your saved / applied / ruled-out marks are kept for "
        "`jobs` and `history` unless `include_decisions=true`. Database migrations are never "
        "touched. Use `dry_run=true` to preview the counts. Requires X-API-Key when auth is enabled."
    ),
    response_model=WipeResult,
    responses=error_responses(400, 401, 422, 500),
)
def wipe_data(
    db: DbSession,
    scope: Annotated[
        WipeScope, Query(description="jobs | history | all (full reset).", examples=["history"])
    ],
    include_decisions: Annotated[
        bool, Query(description="Also delete saved / applied / ruled-out marks.", examples=[False])
    ] = False,
    dry_run: Annotated[
        bool, Query(description="Preview: return the counts and delete nothing.", examples=[True])
    ] = False,
    confirm: Annotated[
        bool, Query(description="Must be true for a real delete.", examples=[True])
    ] = False,
    confirm_text: Annotated[
        str | None,
        Query(
            description="For scope=all: must be exactly 'DELETE EVERYTHING'.",
            examples=["DELETE EVERYTHING"],
        ),
    ] = None,
) -> WipeResult:
    return service.wipe(
        db,
        scope=scope,
        include_decisions=include_decisions,
        dry_run=dry_run,
        confirm=confirm,
        confirm_text=confirm_text,
    )

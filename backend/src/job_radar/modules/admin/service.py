"""Destructive maintenance, orchestrated across modules through their services.

Every operation supports a dry run that returns the same counts without deleting anything.
Cascades are enforced by the database (ON DELETE CASCADE): deleting a job removes its
sightings, deleting a run removes its per-employer rows and sightings, deleting an employer
removes its jobs, run rows and decisions.
"""

import logging
from datetime import UTC, date, datetime, timedelta
from typing import Literal

from sqlalchemy.orm import Session

from job_radar.modules.admin.schemas import DeleteJobsResult, WipeResult, WipeScope
from job_radar.modules.employers import service as employers_service
from job_radar.modules.hunt import service as hunt_service
from job_radar.modules.ingestion import service as ingestion_service
from job_radar.modules.jobs import service as jobs_service
from job_radar.modules.jobs.models import JobStatus
from job_radar.modules.jobs.repository import JobSelector
from job_radar.shared.exceptions import BadRequestError

logger = logging.getLogger(__name__)

WIPE_ALL_PHRASE = "DELETE EVERYTHING"
DateField = Literal["first_seen_at", "last_seen_at", "posted_at", "closed_at"]


def _midnight(day: date) -> datetime:
    return datetime(day.year, day.month, day.day, tzinfo=UTC)


def delete_jobs(
    db: Session,
    *,
    by: DateField,
    from_date: date | None,
    to_date: date | None,
    employer_id: int | None,
    status: JobStatus | None,
    everything: bool,
    include_decisions: bool,
    dry_run: bool,
    confirm: bool,
) -> DeleteJobsResult:
    if not (from_date or to_date or employer_id is not None or status is not None or everything):
        raise BadRequestError(
            "Refusing to match every job: give at least one filter "
            "(from, to, employer_id, status) or pass everything=true."
        )
    if from_date and to_date and from_date > to_date:
        raise BadRequestError("'from' must not be after 'to'.")
    if not dry_run and not confirm:
        raise BadRequestError(
            "Refusing to delete data: pass confirm=true (or dry_run=true to preview)."
        )

    selector = JobSelector(
        field=by,
        start=_midnight(from_date) if from_date else None,
        # `to` is a whole day, inclusive: the range ends at the start of the next day
        end=_midnight(to_date) + timedelta(days=1) if to_date else None,
        employer_id=employer_id,
        status=status,
    )
    matched, sightings = jobs_service.count_selected(db, selector)
    keys = jobs_service.selected_keys(db, selector) if include_decisions else []
    decisions = hunt_service.count_decisions(db, keys) if include_decisions else 0

    if dry_run:
        return DeleteJobsResult(
            dry_run=True, jobs_matched=matched, jobs_deleted=0,
            sightings_deleted=sightings, decisions_deleted=decisions,
        )  # fmt: skip

    deleted, sightings_deleted = jobs_service.delete_selected(db, selector)
    decisions_deleted = hunt_service.delete_decisions(db, keys) if include_decisions else 0
    db.commit()
    logger.warning(
        "admin_delete_jobs",
        extra={
            "by": by,
            "from": from_date.isoformat() if from_date else None,
            "to": to_date.isoformat() if to_date else None,
            "employer_id": employer_id,
            "status": status.value if status else None,
            "jobs_deleted": deleted,
            "sightings_deleted": sightings_deleted,
            "decisions_deleted": decisions_deleted,
        },
    )
    return DeleteJobsResult(
        dry_run=False, jobs_matched=matched, jobs_deleted=deleted,
        sightings_deleted=sightings_deleted, decisions_deleted=decisions_deleted,
    )  # fmt: skip


def wipe(
    db: Session,
    *,
    scope: WipeScope,
    include_decisions: bool,
    dry_run: bool,
    confirm: bool,
    confirm_text: str | None,
) -> WipeResult:
    if not dry_run and not confirm:
        raise BadRequestError(
            "Refusing to delete data: pass confirm=true (or dry_run=true to preview)."
        )
    if scope == "all" and not dry_run and confirm_text != WIPE_ALL_PHRASE:
        raise BadRequestError(
            f"scope=all removes employers too. Pass confirm_text={WIPE_ALL_PHRASE!r} to proceed."
        )

    everything = JobSelector()
    jobs, sightings = jobs_service.count_selected(db, everything)
    runs, run_rows = ingestion_service.count_runs(db) if scope in ("history", "all") else (0, 0)
    wipe_decisions = scope == "all" or include_decisions
    decisions = hunt_service.count_decisions(db) if wipe_decisions else 0
    employers = employers_service.count_employers(db) if scope == "all" else 0
    # Deleting runs also cascades sightings of jobs that survive; for jobs-only it is the jobs'.
    result = WipeResult(
        dry_run=dry_run, scope=scope, jobs=jobs, sightings=sightings, ingestion_runs=runs,
        ingestion_run_employers=run_rows, decisions=decisions, employers=employers,
    )  # fmt: skip
    if dry_run:
        return result

    if wipe_decisions:
        hunt_service.delete_decisions(db)
    if scope == "all":
        employers_service.delete_all_employers(db)  # cascades jobs, sightings, run rows
    else:
        jobs_service.delete_selected(db, everything)
    if scope in ("history", "all"):
        ingestion_service.delete_all_runs(db)
    db.commit()
    logger.warning("admin_wipe", extra=result.model_dump())
    return result

"""Database access for ingestion runs and job sightings."""

from collections.abc import Sequence
from datetime import datetime

from sqlalchemy import delete, func, insert, or_, select
from sqlalchemy.orm import Session, selectinload
from sqlalchemy.sql.elements import ColumnElement

from job_radar.modules.employers.models import Employer
from job_radar.modules.ingestion.models import (
    EmployerRunStatus,
    IngestionRun,
    IngestionRunEmployer,
    JobSighting,
    RunStatus,
)


def add_run(db: Session, run: IngestionRun) -> None:
    db.add(run)
    db.flush()


def get_run(db: Session, run_id: int, *, with_employers: bool = False) -> IngestionRun | None:
    stmt = select(IngestionRun).where(IngestionRun.id == run_id)
    if with_employers:
        stmt = stmt.options(selectinload(IngestionRun.employers))
    return db.scalars(stmt).first()


def list_runs(
    db: Session,
    *,
    limit: int,
    offset: int,
    q: str | None = None,
    status: RunStatus | None = None,
) -> tuple[list[IngestionRun], int]:
    filters: list[ColumnElement[bool]] = []
    if status is not None:
        filters.append(IngestionRun.status == status)
    if q:
        like = "%" + q.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
        by_employer = (
            select(IngestionRunEmployer.run_id)
            .join(Employer, Employer.id == IngestionRunEmployer.employer_id)
            .where(
                or_(
                    Employer.name.ilike(like, escape="\\"),
                    Employer.slug.ilike(like, escape="\\"),
                    IngestionRunEmployer.error_message.ilike(like, escape="\\"),
                )
            )
        )
        match: list[ColumnElement[bool]] = [IngestionRun.id.in_(by_employer)]
        if q.strip().lstrip("#").isdigit():
            match.append(IngestionRun.id == int(q.strip().lstrip("#")))
        filters.append(or_(*match))
    total = db.scalar(select(func.count()).select_from(IngestionRun).where(*filters)) or 0
    stmt = (
        select(IngestionRun)
        .where(*filters)
        .order_by(IngestionRun.id.desc())
        .limit(limit)
        .offset(offset)
    )
    return list(db.scalars(stmt)), total


def find_running_since(db: Session, since: datetime) -> IngestionRun | None:
    stmt = select(IngestionRun).where(
        IngestionRun.status == RunStatus.running, IngestionRun.started_at >= since
    )
    return db.scalars(stmt).first()


def recent_employer_results(
    db: Session, per_employer: int
) -> list[tuple[int, EmployerRunStatus, int, str | None, datetime]]:
    """Each employer's latest `per_employer` results as
    (employer_id, status, jobs_found, error_message, run_started_at), newest first."""
    rank = (
        func.row_number()
        .over(
            partition_by=IngestionRunEmployer.employer_id, order_by=IngestionRun.started_at.desc()
        )
        .label("rank")
    )
    inner = (
        select(
            IngestionRunEmployer.employer_id,
            IngestionRunEmployer.status,
            IngestionRunEmployer.jobs_found,
            IngestionRunEmployer.error_message,
            IngestionRun.started_at,
            rank,
        )
        .join(IngestionRun, IngestionRun.id == IngestionRunEmployer.run_id)
        .subquery()
    )
    stmt = (
        select(
            inner.c.employer_id,
            inner.c.status,
            inner.c.jobs_found,
            inner.c.error_message,
            inner.c.started_at,
        )
        .where(inner.c.rank <= per_employer)
        .order_by(inner.c.employer_id, inner.c.started_at.desc())
    )
    return [(r[0], EmployerRunStatus(r[1]), r[2], r[3], r[4]) for r in db.execute(stmt)]


def last_success_by_employer(db: Session) -> dict[int, datetime]:
    stmt = (
        select(IngestionRunEmployer.employer_id, func.max(IngestionRun.started_at))
        .join(IngestionRun, IngestionRun.id == IngestionRunEmployer.run_id)
        .where(IngestionRunEmployer.status == EmployerRunStatus.success)
        .group_by(IngestionRunEmployer.employer_id)
    )
    return {employer_id: at for employer_id, at in db.execute(stmt)}


def add_run_employer(db: Session, row: IngestionRunEmployer) -> None:
    db.add(row)


def add_sightings(db: Session, run_id: int, job_ids: Sequence[int], seen_at: datetime) -> None:
    if job_ids:
        db.execute(
            insert(JobSighting),
            [{"job_id": job_id, "run_id": run_id, "seen_at": seen_at} for job_id in job_ids],
        )


def count_runs(db: Session) -> tuple[int, int]:
    """(runs, per-employer run rows)."""
    runs = db.scalar(select(func.count()).select_from(IngestionRun)) or 0
    rows = db.scalar(select(func.count()).select_from(IngestionRunEmployer)) or 0
    return int(runs), int(rows)


def delete_all_runs(db: Session) -> tuple[int, int]:
    """Deletes every run; per-employer rows and job sightings cascade."""
    runs, rows = count_runs(db)
    db.execute(delete(IngestionRun))
    return runs, rows


def last_success_at(db: Session) -> datetime | None:
    stmt = select(func.max(IngestionRun.finished_at)).where(
        IngestionRun.status.in_([RunStatus.success, RunStatus.partial])
    )
    return db.scalar(stmt)

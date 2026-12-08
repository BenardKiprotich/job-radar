"""Database access for jobs. No business rules here."""

from collections.abc import Sequence
from dataclasses import dataclass, replace
from datetime import datetime
from typing import Any, cast

from sqlalchemy import ColumnElement, Select, case, delete, func, or_, select, tuple_
from sqlalchemy.orm import Session, lazyload

from job_radar.modules.employers.models import Employer
from job_radar.modules.ingestion.models import JobSighting
from job_radar.modules.jobs.models import Job, JobRevision, JobStatus, live_filter
from job_radar.shared.preferences import max_undated_age_days
from job_radar.shared.schemas import Region
from job_radar.shared.utils import utcnow


@dataclass(frozen=True)
class JobFilters:
    q: str | None = None
    employer_id: int | None = None
    location: str | None = None
    remote: bool | None = None
    employment_type: str | None = None
    first_seen_from: datetime | None = None
    first_seen_to: datetime | None = None
    region: Region | None = None
    collapse_duplicates: bool = False


_SORTABLE = {
    "first_seen_at": Job.first_seen_at,
    "last_seen_at": Job.last_seen_at,
    "title": Job.title,
}


def _contains(column: Any, text: str) -> ColumnElement[bool]:
    escaped = text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return cast(ColumnElement[bool], column.ilike(f"%{escaped}%", escape="\\"))


def _apply_filters[S: Select[Any]](stmt: S, f: JobFilters, undated_days: int) -> S:
    # closed, expired and stale undated jobs are never returned
    stmt = stmt.where(live_filter(utcnow(), undated_days))
    if f.q:
        by_employer = select(Employer.id).where(_contains(Employer.name, f.q))
        stmt = stmt.where(
            or_(
                _contains(Job.title, f.q),
                _contains(Job.description_text, f.q),
                Job.employer_id.in_(by_employer),
            )
        )
    if f.employer_id is not None:
        stmt = stmt.where(Job.employer_id == f.employer_id)
    if f.location:
        stmt = stmt.where(_contains(Job.location, f.location))
    if f.remote is not None:
        stmt = stmt.where(Job.is_remote == f.remote)
    if f.employment_type:
        stmt = stmt.where(func.lower(Job.employment_type) == f.employment_type.lower())
    if f.region is not None:
        stmt = stmt.where(Job.is_kenya.is_(f.region == "kenya"))
    if f.first_seen_from is not None:
        stmt = stmt.where(Job.first_seen_at >= f.first_seen_from)
    if f.first_seen_to is not None:
        stmt = stmt.where(Job.first_seen_at <= f.first_seen_to)
    if f.collapse_duplicates:
        # One posting per vacancy (same employer, title and place): the newest of the matches.
        rank = func.row_number().over(partition_by=_vacancy_key(), order_by=Job.id.desc())
        ranked = _filtered_without_collapse(select(Job.id, rank.label("rank")), f, undated_days)
        newest = ranked.subquery()
        stmt = stmt.where(Job.id.in_(select(newest.c.id).where(newest.c.rank == 1)))
    return stmt


def _vacancy_key() -> tuple[Any, Any, Any]:
    return (Job.employer_id, Job.normalized_title, func.lower(func.coalesce(Job.location, "")))


def _filtered_without_collapse[S: Select[Any]](stmt: S, f: JobFilters, undated_days: int) -> S:
    return _apply_filters(stmt, replace(f, collapse_duplicates=False), undated_days)


def duplicate_counts(db: Session, f: JobFilters, rows: Sequence[Job]) -> dict[int, int]:
    """For collapsed results: how many other matching postings each returned job stands for."""
    if not f.collapse_duplicates or not rows:
        return {}
    key = _vacancy_key()
    keys = {(j.employer_id, j.normalized_title, (j.location or "").lower()) for j in rows}
    stmt = _filtered_without_collapse(
        select(*key, func.count()).group_by(*key).where(tuple_(*key).in_(keys)),
        f,
        max_undated_age_days(db),
    )
    counts = {(a, b, c): n for a, b, c, n in db.execute(stmt)}
    return {
        j.id: counts.get((j.employer_id, j.normalized_title, (j.location or "").lower()), 1) - 1
        for j in rows
    }


def get(db: Session, job_id: int) -> Job | None:
    return db.get(Job, job_id)


def get_live(db: Session, job_id: int) -> Job | None:
    """The job only if it is still open and not past its deadline."""
    live = live_filter(utcnow(), max_undated_age_days(db))
    return db.scalars(select(Job).where(Job.id == job_id, live)).first()


def search(
    db: Session,
    filters: JobFilters,
    *,
    sort: str,
    limit: int,
    offset: int,
    kenya_first: bool = True,
    role_pattern: str | None = None,
) -> tuple[list[Job], int]:
    stmt = _apply_filters(select(Job), filters, max_undated_age_days(db))
    total = db.scalar(select(func.count()).select_from(stmt.order_by(None).subquery())) or 0
    column = _SORTABLE[sort.lstrip("-")]
    ordering = column.desc() if sort.startswith("-") else column.asc()
    # id as tie-breaker keeps pagination stable when sort values are equal.
    order: list[Any] = [Job.is_kenya.desc()] if kenya_first else []
    if role_pattern:
        # 2 = keyword in title, 1 = only in description, 0 = unrelated (highest first)
        relevance = case(
            (Job.title.op("~*")(role_pattern), 2),
            (Job.description_text.op("~*")(role_pattern), 1),
            else_=0,
        )
        order.append(relevance.desc())
    page = stmt.order_by(*order, ordering, Job.id.desc()).limit(limit).offset(offset)
    # unique(): required by SQLAlchemy when a joined eager load (employer) is in the query.
    rows = db.execute(page).unique().scalars().all()
    return list(rows), total


def by_external_id(db: Session, employer_id: int) -> dict[str, Job]:
    """All jobs of one employer (any status), keyed by external id."""
    stmt = select(Job).where(Job.employer_id == employer_id).options(lazyload(Job.employer))
    return {job.external_id: job for job in db.scalars(stmt)}


def add_revision(db: Session, job: Job, recorded_at: datetime) -> None:
    """Keeps the version the posting is about to lose."""
    db.add(
        JobRevision(
            job_id=job.id,
            recorded_at=recorded_at,
            title=job.title,
            location=job.location,
            employment_type=job.employment_type,
            salary_text=job.salary_text,
            expires_at=job.expires_at,
            description_text=job.description_text,
        )
    )


def revisions(db: Session, job_id: int) -> list[JobRevision]:
    stmt = select(JobRevision).where(JobRevision.job_id == job_id).order_by(JobRevision.id)
    return list(db.scalars(stmt))


def add(db: Session, job: Job) -> None:
    db.add(job)


def purge_closed_before(db: Session, cutoff: datetime) -> tuple[int, int]:
    """Deletes closed jobs with closed_at < cutoff. Returns (jobs, sightings) deleted.

    Sightings are removed by the FK's ON DELETE CASCADE; they are counted first.
    """
    victims = select(Job.id).where(Job.status == JobStatus.closed, Job.closed_at < cutoff)
    sightings = db.scalar(
        select(func.count()).select_from(JobSighting).where(JobSighting.job_id.in_(victims))
    )
    result = db.execute(delete(Job).where(Job.status == JobStatus.closed, Job.closed_at < cutoff))
    return int(result.rowcount or 0), int(sightings or 0)  # type: ignore[attr-defined]


def iter_jobs_with_country(db: Session) -> list[tuple[Job, str | None]]:
    stmt = select(Job, Employer.country).join(Employer, Employer.id == Job.employer_id)
    stmt = stmt.options(lazyload(Job.employer))
    return [(row[0], row[1]) for row in db.execute(stmt)]


def list_live(db: Session, limit: int) -> list[Job]:
    stmt = (
        select(Job)
        .where(live_filter(utcnow(), max_undated_age_days(db)))
        .order_by(Job.first_seen_at.desc(), Job.id.desc())
    )
    return list(db.execute(stmt.limit(limit)).unique().scalars())


@dataclass(frozen=True)
class JobSelector:
    """Which jobs an admin operation targets. `end` is exclusive (a whole day is [d, d+1))."""

    field: str = "first_seen_at"  # first_seen_at | last_seen_at | posted_at | closed_at
    start: datetime | None = None
    end: datetime | None = None
    employer_id: int | None = None
    status: JobStatus | None = None

    def conditions(self) -> list[ColumnElement[bool]]:
        column = {
            "first_seen_at": Job.first_seen_at,
            "last_seen_at": Job.last_seen_at,
            "posted_at": Job.posted_at,
            "closed_at": Job.closed_at,
        }[self.field]
        out: list[ColumnElement[bool]] = []
        if self.start is not None:
            out.append(column >= self.start)
        if self.end is not None:
            out.append(column < self.end)
        if self.employer_id is not None:
            out.append(Job.employer_id == self.employer_id)
        if self.status is not None:
            out.append(Job.status == self.status)
        return out


def count_selected(db: Session, selector: JobSelector) -> tuple[int, int]:
    """(jobs, sightings that would be removed with them)."""
    conditions = selector.conditions()
    jobs = db.scalar(select(func.count()).select_from(Job).where(*conditions)) or 0
    ids = select(Job.id).where(*conditions)
    sightings = db.scalar(
        select(func.count()).select_from(JobSighting).where(JobSighting.job_id.in_(ids))
    )
    return int(jobs), int(sightings or 0)


def selected_keys(db: Session, selector: JobSelector) -> list[tuple[int, str]]:
    """(employer_id, external_id) of the selected jobs: how decisions refer to them."""
    stmt = select(Job.employer_id, Job.external_id).where(*selector.conditions())
    return [(int(r[0]), str(r[1])) for r in db.execute(stmt)]


def delete_selected(db: Session, selector: JobSelector) -> tuple[int, int]:
    """Deletes the selected jobs; their sightings go with them (FK ON DELETE CASCADE)."""
    jobs, sightings = count_selected(db, selector)
    db.execute(delete(Job).where(*selector.conditions()))
    return jobs, sightings


def count_stale_undated(db: Session, max_days: int) -> int:
    """Open, not-expired jobs that the stale-undated rule currently hides (0 when disabled)."""
    if max_days <= 0:
        return 0
    now = utcnow()
    base = live_filter(now, 0, employer_limits=False)  # before any age rule
    hidden = live_filter(now, max_days)  # after the global limit and each employer's own
    stmt = select(func.count()).select_from(Job).where(base, ~hidden)
    return int(db.scalar(stmt) or 0)


def open_counts_by_employer(db: Session) -> dict[int, int]:
    """Live (shown) job count per employer id; employers with none are absent."""
    stmt = (
        select(Job.employer_id, func.count())
        .where(live_filter(utcnow(), max_undated_age_days(db)))
        .group_by(Job.employer_id)
    )
    return {employer_id: n for employer_id, n in db.execute(stmt)}


def iter_all(db: Session) -> list[Job]:
    return list(db.execute(select(Job).options(lazyload(Job.employer))).unique().scalars())

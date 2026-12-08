"""Aggregate queries. Reads other modules' tables through their models (never their repositories)."""

from datetime import datetime
from typing import Any

from sqlalchemy import ColumnElement, func, select
from sqlalchemy.orm import Session

from job_radar.modules.employers.models import Employer
from job_radar.modules.ingestion.models import IngestionRun, RunStatus
from job_radar.modules.jobs.models import Job, live_filter
from job_radar.shared.preferences import max_undated_age_days
from job_radar.shared.schemas import Region
from job_radar.shared.utils import utcnow


def _in_range(
    start: datetime, end: datetime, region: Region | None = None, undated_days: int = 0
) -> list[ColumnElement[bool]]:
    # live jobs only: closed and expired postings never count
    conditions = [
        Job.first_seen_at >= start,
        Job.first_seen_at <= end,
        live_filter(utcnow(), undated_days),
    ]
    if region is not None:
        conditions.append(Job.is_kenya.is_(region == "kenya"))
    return conditions


def top_titles(
    db: Session,
    start: datetime,
    end: datetime,
    region: Region | None,
    limit: int,
    role_pattern: str | None = None,
) -> list[tuple[str, int]]:
    count = func.count().label("n")
    stmt = select(Job.normalized_title, count).where(
        *_in_range(start, end, region, max_undated_age_days(db))
    )
    stmt = stmt.group_by(Job.normalized_title)
    order: list[Any] = []
    if role_pattern:
        # titles related to your role first, then by how often they were posted
        order.append(Job.normalized_title.op("~*")(role_pattern).desc())
    stmt = stmt.order_by(*order, count.desc(), Job.normalized_title).limit(limit)
    return [(str(r[0]), int(r[1])) for r in db.execute(stmt)]


def top_employers(
    db: Session, start: datetime, end: datetime, region: Region | None, limit: int
) -> list[tuple[int, str, int]]:
    count = func.count(Job.id).label("n")
    stmt = select(Employer.id, Employer.name, count).join(Job, Job.employer_id == Employer.id)
    stmt = stmt.where(*_in_range(start, end, region, max_undated_age_days(db)))
    stmt = (
        stmt.group_by(Employer.id, Employer.name).order_by(count.desc(), Employer.name).limit(limit)
    )
    return [(int(r[0]), str(r[1]), int(r[2])) for r in db.execute(stmt)]


def postings_per_bucket(
    db: Session, start: datetime, end: datetime, region: Region | None, interval: str
) -> dict[datetime, int]:
    # timezone('UTC', ts) yields a naive UTC timestamp, so buckets align to UTC days/weeks
    # (weeks start on Monday).
    bucket = func.date_trunc(interval, func.timezone("UTC", Job.first_seen_at)).label("bucket")
    stmt = (
        select(bucket, func.count())
        .where(*_in_range(start, end, region, max_undated_age_days(db)))
        .group_by(bucket)
    )
    return {r[0]: int(r[1]) for r in db.execute(stmt)}


def live_texts(
    db: Session, start: datetime, end: datetime, region: Region | None
) -> list[tuple[str, str]]:
    """(title, description) of every live job first seen in the range."""
    stmt = select(Job.title, Job.description_text).where(
        *_in_range(start, end, region, max_undated_age_days(db))
    )
    return [(str(r[0]), str(r[1] or "")) for r in db.execute(stmt)]


def count_open_jobs(db: Session, region: Region | None = None) -> int:
    stmt = (
        select(func.count()).select_from(Job).where(live_filter(utcnow(), max_undated_age_days(db)))
    )
    if region is not None:
        stmt = stmt.where(Job.is_kenya.is_(region == "kenya"))
    return db.scalar(stmt) or 0


def count_first_seen_since(db: Session, since: datetime, region: Region | None = None) -> int:
    stmt = (
        select(func.count())
        .select_from(Job)
        .where(Job.first_seen_at >= since, live_filter(utcnow(), max_undated_age_days(db)))
    )
    if region is not None:
        stmt = stmt.where(Job.is_kenya.is_(region == "kenya"))
    return db.scalar(stmt) or 0


def count_closed_since(db: Session, since: datetime) -> int:
    stmt = select(func.count()).select_from(Job).where(Job.closed_at >= since)
    return db.scalar(stmt) or 0


def count_active_employers(db: Session) -> int:
    stmt = select(func.count()).select_from(Employer).where(Employer.is_active.is_(True))
    return db.scalar(stmt) or 0


def last_successful_run_at(db: Session) -> datetime | None:
    stmt = select(func.max(IngestionRun.finished_at)).where(
        IngestionRun.status.in_([RunStatus.success, RunStatus.partial])
    )
    return db.scalar(stmt)


def _week(column: Any) -> Any:
    return func.date_trunc("week", func.timezone("UTC", column))


def weekly_new(
    db: Session, start: datetime, region: Region | None
) -> dict[tuple[int, str, datetime], int]:
    """Postings first seen per (employer, week), any status: history, not just what is live."""
    week = _week(Job.first_seen_at).label("week")
    stmt = (
        select(Employer.id, Employer.name, week, func.count())
        .join(Job, Job.employer_id == Employer.id)
        .where(Job.first_seen_at >= start)
        .group_by(Employer.id, Employer.name, week)
    )
    if region is not None:
        stmt = stmt.where(Job.is_kenya.is_(region == "kenya"))
    return {(int(r[0]), str(r[1]), r[2]): int(r[3]) for r in db.execute(stmt)}


def weekly_closed(db: Session, start: datetime, region: Region | None) -> dict[datetime, int]:
    week = _week(Job.closed_at).label("week")
    stmt = (
        select(week, func.count())
        .where(Job.closed_at.is_not(None), Job.closed_at >= start)
        .group_by(week)
    )
    if region is not None:
        stmt = stmt.where(Job.is_kenya.is_(region == "kenya"))
    return {r[0]: int(r[1]) for r in db.execute(stmt)}


def time_to_close(
    db: Session, min_jobs: int, region: Region | None
) -> list[tuple[int, str, int, float]]:
    """(employer id, name, closed jobs, median days from first seen to closed)."""
    days = func.extract("epoch", Job.closed_at - Job.first_seen_at) / 86400.0
    median = func.percentile_cont(0.5).within_group(days)
    count = func.count()
    stmt = (
        select(Employer.id, Employer.name, count, median)
        .join(Job, Job.employer_id == Employer.id)
        .where(Job.closed_at.is_not(None))
        .group_by(Employer.id, Employer.name)
        .having(count >= min_jobs)
        .order_by(median, Employer.name)
    )
    if region is not None:
        stmt = stmt.where(Job.is_kenya.is_(region == "kenya"))
    return [(int(r[0]), str(r[1]), int(r[2]), float(r[3])) for r in db.execute(stmt)]

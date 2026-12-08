"""Database access for employers. No business rules here."""

from sqlalchemy import delete as sql_delete
from sqlalchemy import exists, func, or_, select
from sqlalchemy.orm import Session

from job_radar.modules.employers.models import AtsType, Employer
from job_radar.modules.jobs.models import Job, JobStatus


def get(db: Session, employer_id: int) -> Employer | None:
    return db.get(Employer, employer_id)


def get_by_slug(db: Session, slug: str) -> Employer | None:
    return db.scalar(select(Employer).where(Employer.slug == slug))


def list_page(
    db: Session,
    *,
    is_active: bool | None,
    ats_type: AtsType | None,
    limit: int,
    offset: int,
    with_jobs: bool = False,
    q: str | None = None,
) -> tuple[list[Employer], int]:
    stmt = select(Employer)
    if q:
        like = "%" + q.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
        stmt = stmt.where(
            or_(
                Employer.name.ilike(like, escape="\\"),
                Employer.slug.ilike(like, escape="\\"),
                Employer.careers_url.ilike(like, escape="\\"),
                Employer.country.ilike(like, escape="\\"),
            )
        )
    if with_jobs:  # only employers that currently have at least one open job
        stmt = stmt.where(
            exists().where(Job.employer_id == Employer.id, Job.status == JobStatus.open)
        )
    if is_active is not None:
        stmt = stmt.where(Employer.is_active == is_active)
    if ats_type is not None:
        stmt = stmt.where(Employer.ats_type == ats_type)
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    kenyan_first = (func.lower(func.coalesce(Employer.country, "")) == "kenya").desc()
    ordered = stmt.order_by(kenyan_first, Employer.name, Employer.id)
    rows = db.scalars(ordered.limit(limit).offset(offset)).all()
    return list(rows), total


def find_by_source(db: Session, ats_type: AtsType, ats_identifier: str) -> Employer | None:
    stmt = select(Employer).where(
        Employer.ats_type == ats_type, func.lower(Employer.ats_identifier) == ats_identifier.lower()
    )
    return db.scalars(stmt).first()


def add(db: Session, employer: Employer) -> None:
    db.add(employer)


def delete(db: Session, employer: Employer) -> None:
    db.delete(employer)


def list_active(db: Session) -> list[Employer]:
    return list(
        db.scalars(select(Employer).where(Employer.is_active.is_(True)).order_by(Employer.id))
    )


def count_all(db: Session) -> int:
    return int(db.scalar(select(func.count()).select_from(Employer)) or 0)


def delete_all(db: Session) -> int:
    """Deletes every employer; jobs, run rows and decisions cascade."""
    count = count_all(db)
    db.execute(sql_delete(Employer))
    return count

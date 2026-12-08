import enum
from datetime import datetime, timedelta

from sqlalchemy import (
    Boolean,
    ColumnElement,
    DateTime,
    Enum,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    and_,
    case,
    cast,
    false,
    func,
    not_,
    or_,
    select,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from job_radar.modules.employers.models import Employer
from job_radar.shared.base import Base, TimestampMixin


class JobStatus(enum.StrEnum):
    open = "open"
    closed = "closed"


class Job(TimestampMixin, Base):
    __tablename__ = "jobs"
    __table_args__ = (
        UniqueConstraint("employer_id", "external_id", name="uq_jobs_employer_id_external_id"),
        Index("ix_jobs_status_last_seen_at", "status", "last_seen_at"),
        Index("ix_jobs_employer_id_status", "employer_id", "status"),
        Index("ix_jobs_normalized_title", "normalized_title"),
        Index("ix_jobs_first_seen_at", "first_seen_at"),
        Index("ix_jobs_is_kenya_status", "is_kenya", "status"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    employer_id: Mapped[int] = mapped_column(ForeignKey("employers.id", ondelete="CASCADE"))
    external_id: Mapped[str] = mapped_column(String(255))
    title: Mapped[str] = mapped_column(Text)
    normalized_title: Mapped[str] = mapped_column(Text)
    location: Mapped[str | None] = mapped_column(Text)
    is_remote: Mapped[bool] = mapped_column(Boolean, server_default=false())
    department: Mapped[str | None] = mapped_column(Text)
    employment_type: Mapped[str | None] = mapped_column(String(100))
    description_text: Mapped[str] = mapped_column(Text, server_default="")
    url: Mapped[str] = mapped_column(Text)
    posted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    salary_text: Mapped[str | None] = mapped_column(Text)
    # Application deadline when the source publishes one (date precision, stored as UTC midnight).
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    status: Mapped[JobStatus] = mapped_column(
        Enum(
            JobStatus, native_enum=False, length=16, values_callable=lambda e: [m.value for m in e]
        ),
        default=JobStatus.open,
    )
    first_seen_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    last_seen_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    content_hash: Mapped[str] = mapped_column(String(64))
    # Derived from location + employer country on every ingestion (see regions.py).
    is_kenya: Mapped[bool] = mapped_column(Boolean, server_default=false())

    # lazy="joined": the employer name is part of every JobOut, so always load it with the job.
    employer: Mapped[Employer] = relationship(lazy="joined")

    @property
    def employer_name(self) -> str:
        return self.employer.name


def _employer_limit(default: int) -> ColumnElement[int]:
    """The employer's own `max_undated_age_days` (a number in its selector_config), else `default`."""
    cfg = Employer.selector_config["max_undated_age_days"]
    own = case(
        (func.jsonb_typeof(cfg) == "number", cast(cast(cfg.astext, Numeric), Integer)),
        else_=None,
    )
    return func.coalesce(
        select(own).where(Employer.id == Job.employer_id).correlate(Job).scalar_subquery(),
        default,
    )


def live_filter(
    now: datetime, max_undated_age_days: int = 0, *, employer_limits: bool = True
) -> ColumnElement[bool]:
    """SQL condition for "a job people may still apply for".

    - open, and not past its deadline;
    - and not a posting that publishes no closing date and was posted longer ago than the limit
      (we cannot tell it is still open, so it is not shown). The limit is the employer's own
      `max_undated_age_days` when it has one, else `max_undated_age_days` here; 0 = no limit.
      Postings without a posted date are kept: their age is unknown.

    Closed and expired jobs are never listed, counted or returned by the API. They stay in the
    table only so the freshness logic can notice a posting that reappears.
    """
    today = now.replace(hour=0, minute=0, second=0, microsecond=0)
    conditions = [
        Job.status == JobStatus.open,
        or_(Job.expires_at.is_(None), Job.expires_at >= today),
    ]
    if employer_limits:
        days = _employer_limit(max_undated_age_days)
        stale_undated = and_(
            Job.expires_at.is_(None),
            Job.posted_at.is_not(None),
            days > 0,
            Job.posted_at < now - func.make_interval(0, 0, 0, days),
        )
        conditions.append(not_(stale_undated))
    elif max_undated_age_days > 0:
        cutoff = now - timedelta(days=max_undated_age_days)
        conditions.append(
            not_(and_(Job.expires_at.is_(None), Job.posted_at.is_not(None), Job.posted_at < cutoff))
        )
    return and_(*conditions)


def is_stale_undated(
    expires_at: datetime | None, posted_at: datetime | None, now: datetime, max_days: int
) -> bool:
    """Python twin of the rule above, used when deciding what to ingest."""
    return (
        max_days > 0
        and expires_at is None
        and posted_at is not None
        and posted_at < now - timedelta(days=max_days)
    )


class JobRevision(Base):
    """A previous version of a posting, stored when the employer edits it."""

    __tablename__ = "job_revisions"
    __table_args__ = (Index("ix_job_revisions_job_id", "job_id"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    job_id: Mapped[int] = mapped_column(ForeignKey("jobs.id", ondelete="CASCADE"))
    # When the change to the NEXT version was detected.
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    title: Mapped[str] = mapped_column(Text)
    location: Mapped[str | None] = mapped_column(Text)
    employment_type: Mapped[str | None] = mapped_column(String(100))
    salary_text: Mapped[str | None] = mapped_column(Text)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    description_text: Mapped[str] = mapped_column(Text, server_default="")

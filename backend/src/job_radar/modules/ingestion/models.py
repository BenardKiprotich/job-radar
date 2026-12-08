import enum
from datetime import datetime

from sqlalchemy import DateTime, Enum, ForeignKey, Index, Text, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from job_radar.modules.employers.models import Employer
from job_radar.shared.base import Base


class RunStatus(enum.StrEnum):
    running = "running"
    success = "success"
    partial = "partial"
    failed = "failed"


class EmployerRunStatus(enum.StrEnum):
    success = "success"
    failed = "failed"


def _enum[E: enum.StrEnum](cls: type[E], length: int) -> Enum:
    return Enum(
        cls, native_enum=False, length=length, values_callable=lambda e: [m.value for m in e]
    )


class IngestionRun(Base):
    __tablename__ = "ingestion_runs"

    id: Mapped[int] = mapped_column(primary_key=True)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    status: Mapped[RunStatus] = mapped_column(_enum(RunStatus, 16), default=RunStatus.running)
    employers_attempted: Mapped[int] = mapped_column(default=0)
    employers_failed: Mapped[int] = mapped_column(default=0)
    jobs_found: Mapped[int] = mapped_column(default=0)
    jobs_new: Mapped[int] = mapped_column(default=0)
    jobs_closed: Mapped[int] = mapped_column(default=0)

    employers: Mapped[list["IngestionRunEmployer"]] = relationship(
        back_populates="run", order_by="IngestionRunEmployer.id"
    )


class IngestionRunEmployer(Base):
    __tablename__ = "ingestion_run_employers"

    id: Mapped[int] = mapped_column(primary_key=True)
    run_id: Mapped[int] = mapped_column(
        ForeignKey("ingestion_runs.id", ondelete="CASCADE"), index=True
    )
    employer_id: Mapped[int] = mapped_column(ForeignKey("employers.id", ondelete="CASCADE"))
    status: Mapped[EmployerRunStatus] = mapped_column(_enum(EmployerRunStatus, 16))
    jobs_found: Mapped[int] = mapped_column(default=0)
    error_message: Mapped[str | None] = mapped_column(Text)
    duration_ms: Mapped[int] = mapped_column(default=0)

    run: Mapped[IngestionRun] = relationship(back_populates="employers")
    employer: Mapped[Employer] = relationship(lazy="joined")

    @property
    def employer_name(self) -> str:
        return self.employer.name

    @property
    def employer_slug(self) -> str:
        return self.employer.slug


class JobSighting(Base):
    """One row per job per run in which it was seen (for trend analysis)."""

    __tablename__ = "job_sightings"
    __table_args__ = (
        UniqueConstraint("job_id", "run_id", name="uq_job_sightings_job_id_run_id"),
        Index("ix_job_sightings_seen_at", "seen_at"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    job_id: Mapped[int] = mapped_column(ForeignKey("jobs.id", ondelete="CASCADE"))
    run_id: Mapped[int] = mapped_column(ForeignKey("ingestion_runs.id", ondelete="CASCADE"))
    seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


__all__ = ["EmployerRunStatus", "IngestionRun", "IngestionRunEmployer", "JobSighting", "RunStatus"]

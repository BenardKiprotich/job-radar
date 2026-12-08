import enum
from datetime import date
from typing import Any

from sqlalchemy import Date, Enum, ForeignKey, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from job_radar.shared.base import Base, TimestampMixin


class DecisionType(enum.StrEnum):
    saved = "saved"
    applied = "applied"
    interview = "interview"
    offer = "offer"
    rejected = "rejected"
    ruled_out = "ruled_out"


# Stages of an application you are pursuing, in pipeline order.
PIPELINE = (
    DecisionType.saved,
    DecisionType.applied,
    DecisionType.interview,
    DecisionType.offer,
    DecisionType.rejected,
)
DEFAULT_CHECKLIST = (
    "Tailor your CV to the posting",
    "Prepare examples of your work (STAR stories)",
    "Research the employer",
    "Send a thank-you note after each interview",
)
# Decisions that say "I want this kind of job" (used to nudge the ranking).
LIKED = (DecisionType.saved, DecisionType.applied, DecisionType.interview, DecisionType.offer)


class JobDecision(TimestampMixin, Base):
    """Your decision about a posting. Keyed by (employer, external id), not by job row id, so
    it survives a posting being closed, purged and later re-ingested."""

    __tablename__ = "job_decisions"
    __table_args__ = (
        UniqueConstraint(
            "employer_id", "external_id", name="uq_job_decisions_employer_id_external_id"
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    employer_id: Mapped[int] = mapped_column(ForeignKey("employers.id", ondelete="CASCADE"))
    external_id: Mapped[str] = mapped_column(String(255))
    decision: Mapped[DecisionType] = mapped_column(
        Enum(
            DecisionType,
            native_enum=False,
            length=16,
            values_callable=lambda e: [m.value for m in e],
        )
    )
    note: Mapped[str | None] = mapped_column(Text)
    follow_up_on: Mapped[date | None] = mapped_column(Date)
    # [{"stage": "applied", "at": "2026-10-12T09:00:00+00:00"}, ...] oldest first
    history: Mapped[list[dict[str, Any]]] = mapped_column(
        JSONB, default=list, server_default="[]", nullable=False
    )
    # [{"name": "...", "role": "...", "email": "...", "phone": "..."}]
    contacts: Mapped[list[dict[str, Any]]] = mapped_column(
        JSONB, default=list, server_default="[]", nullable=False
    )
    # [{"at": "2026-10-20T10:00:00+00:00", "kind": "Phone screen", "notes": "..."}]
    interviews: Mapped[list[dict[str, Any]]] = mapped_column(
        JSONB, default=list, server_default="[]", nullable=False
    )
    # [{"text": "Tailor CV", "done": false}]
    checklist: Mapped[list[dict[str, Any]]] = mapped_column(
        JSONB, default=list, server_default="[]", nullable=False
    )

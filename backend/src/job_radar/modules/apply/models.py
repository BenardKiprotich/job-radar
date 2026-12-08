from datetime import datetime
from typing import Any

from sqlalchemy import DateTime, ForeignKey, String, Text, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from job_radar.shared.base import Base


class InterviewPrep(Base):
    """Interview questions for one job, kept so a two-minute generation is not repeated.

    Stale when the job text, your CV or the chat model changed since it was made."""

    __tablename__ = "interview_preps"

    job_id: Mapped[int] = mapped_column(ForeignKey("jobs.id", ondelete="CASCADE"), primary_key=True)
    content_hash: Mapped[str] = mapped_column(String(64))
    cv_hash: Mapped[str | None] = mapped_column(String(64))
    chat_model: Mapped[str] = mapped_column(String(100))
    status: Mapped[str] = mapped_column(String(16))  # ok | failed
    error: Mapped[str | None] = mapped_column(Text)
    payload: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

from datetime import datetime
from typing import Any

from sqlalchemy import DateTime, ForeignKey, String, Text, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from job_radar.shared.base import Base


class AiEmbedding(Base):
    """A cached embedding. Keyed by the model and the hash of the text, so changing the model
    (or the text) can never reuse a vector from a different space."""

    __tablename__ = "ai_embeddings"

    model: Mapped[str] = mapped_column(String(100), primary_key=True)
    text_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    vector: Mapped[list[float]] = mapped_column(JSONB)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class JobAnalysis(Base):
    """What the local model read from one job advert, plus how it compares with your CV.

    Eligibility is NOT stored: it is recomputed from `extracted` and your facts on every read,
    so editing your facts needs no re-analysis.
    """

    __tablename__ = "job_analyses"

    job_id: Mapped[int] = mapped_column(ForeignKey("jobs.id", ondelete="CASCADE"), primary_key=True)
    content_hash: Mapped[str] = mapped_column(String(64))  # of the job when it was read
    chat_model: Mapped[str] = mapped_column(String(100))
    embed_model: Mapped[str | None] = mapped_column(String(100))
    cv_hash: Mapped[str | None] = mapped_column(String(64))  # of the CV the evidence refers to
    status: Mapped[str] = mapped_column(String(16))  # ok | failed
    error: Mapped[str | None] = mapped_column(Text)
    extracted: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    evidence: Mapped[list[dict[str, Any]] | None] = mapped_column(JSONB)
    analysed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

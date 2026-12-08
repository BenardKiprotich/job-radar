from typing import Any

from sqlalchemy import ForeignKey, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from job_radar.shared.base import Base, TimestampMixin


class EmployerSuggestion(TimestampMixin, Base):
    """A careers page you want to look at later: pasted by you, or found in a job advert."""

    __tablename__ = "employer_suggestions"
    __table_args__ = (UniqueConstraint("careers_url", name="uq_employer_suggestions_careers_url"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    careers_url: Mapped[str] = mapped_column(String(2000))
    name: Mapped[str | None] = mapped_column(String(200))
    note: Mapped[str | None] = mapped_column(Text)
    source: Mapped[str] = mapped_column(String(16))  # manual | advert
    status: Mapped[str] = mapped_column(String(16))  # new | accepted | dismissed
    discovery: Mapped[dict[str, Any] | None] = mapped_column(JSONB)  # the last DiscoverOut
    employer_id: Mapped[int | None] = mapped_column(ForeignKey("employers.id", ondelete="SET NULL"))

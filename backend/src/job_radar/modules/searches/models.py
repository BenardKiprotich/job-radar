from datetime import datetime
from typing import Any

from sqlalchemy import DateTime, String, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from job_radar.shared.base import Base


class SavedSearch(Base):
    """A named set of filters for the Jobs or My hunt page. `params` is opaque to the API."""

    __tablename__ = "saved_searches"
    __table_args__ = (UniqueConstraint("page", "name", name="uq_saved_searches_page_name"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    page: Mapped[str] = mapped_column(String(16))
    name: Mapped[str] = mapped_column(String(100))
    params: Mapped[dict[str, Any]] = mapped_column(JSONB)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

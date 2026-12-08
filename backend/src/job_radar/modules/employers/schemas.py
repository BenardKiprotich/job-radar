from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field

from job_radar.modules.employers.models import AtsType
from job_radar.shared.schemas import ApiModel

_SLUG = r"^[a-z0-9]+(?:-[a-z0-9]+)*$"


class EmployerCreate(BaseModel):
    name: str = Field(
        min_length=1, max_length=200, description="Display name.", examples=["Stripe"]
    )
    slug: str = Field(
        pattern=_SLUG,
        max_length=100,
        description="Unique URL-safe identifier (lowercase letters, digits, hyphens).",
        examples=["stripe"],
    )
    careers_url: str = Field(
        description="Public careers page of the employer.", examples=["https://stripe.com/jobs"]
    )
    ats_type: AtsType = Field(
        description="Which adapter fetches this employer's jobs.", examples=["greenhouse"]
    )
    ats_identifier: str | None = Field(
        default=None,
        max_length=200,
        description="Board token / company slug on the ATS. Required unless ats_type is generic_html.",
        examples=["stripe"],
    )
    selector_config: dict[str, Any] | None = Field(
        default=None,
        description="CSS selector configuration; only used when ats_type is generic_html.",
        examples=[None],
    )
    country: str | None = Field(
        default=None, max_length=100, description="Country (free text).", examples=["United States"]
    )
    is_active: bool = Field(
        default=True, description="Inactive employers are skipped by ingestion.", examples=[True]
    )


class EmployerUpdate(BaseModel):
    """PATCH body: only the fields that are sent are changed."""

    name: str | None = Field(
        default=None, min_length=1, max_length=200, description="Display name.", examples=["Stripe"]
    )
    slug: str | None = Field(
        default=None,
        pattern=_SLUG,
        max_length=100,
        description="Unique URL-safe identifier.",
        examples=["stripe"],
    )
    careers_url: str | None = Field(
        default=None, description="Public careers page.", examples=["https://stripe.com/jobs"]
    )
    ats_type: AtsType | None = Field(
        default=None, description="Adapter type.", examples=["greenhouse"]
    )
    ats_identifier: str | None = Field(
        default=None, max_length=200, description="Board token / company slug.", examples=["stripe"]
    )
    selector_config: dict[str, Any] | None = Field(
        default=None, description="CSS selector configuration (generic_html).", examples=[None]
    )
    country: str | None = Field(
        default=None, max_length=100, description="Country.", examples=["United States"]
    )
    is_active: bool | None = Field(
        default=None, description="Whether ingestion should fetch this employer.", examples=[False]
    )


class EmployerOut(ApiModel):
    id: int = Field(description="Employer id.", examples=[1])
    name: str = Field(description="Display name.", examples=["Stripe"])
    slug: str = Field(description="Unique URL-safe identifier.", examples=["stripe"])
    careers_url: str = Field(
        description="Public careers page.", examples=["https://stripe.com/jobs"]
    )
    ats_type: AtsType = Field(description="Adapter type.", examples=["greenhouse"])
    ats_identifier: str | None = Field(
        description="Board token / company slug.", examples=["stripe"]
    )
    selector_config: dict[str, Any] | None = Field(
        description="CSS selector configuration (generic_html only).", examples=[None]
    )
    country: str | None = Field(description="Country.", examples=["United States"])
    is_active: bool = Field(description="Whether ingestion fetches this employer.", examples=[True])
    created_at: datetime = Field(
        description="Creation time (UTC).", examples=["2026-10-12T07:00:00Z"]
    )
    updated_at: datetime = Field(
        description="Last update time (UTC).", examples=["2026-10-12T07:00:00Z"]
    )

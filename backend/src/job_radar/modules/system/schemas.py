from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

from job_radar.shared.schemas import ApiModel

Status = Literal["ok", "warn", "error", "off"]


class CheckOut(ApiModel):
    id: str = Field(description="Stable id of the check.", examples=["database"])
    name: str = Field(description="Display name.", examples=["Database"])
    status: Status = Field(
        description="ok = working; warn = works but needs attention; error = failing; "
        "off = not configured or switched off on purpose.",
        examples=["ok"],
    )
    summary: str = Field(description="One-line result.", examples=["Connected in 3 ms"])
    detail: str | None = Field(
        description="What to do or what went wrong, when it is not ok.", examples=[None]
    )
    latency_ms: int | None = Field(
        description="How long the check took, when it measures something.", examples=[3]
    )
    facts: dict[str, str] = Field(
        description="Extra facts shown under the check.", examples=[{"Server": "PostgreSQL 16.4"}]
    )


class SystemHealth(BaseModel):
    generated_at: datetime = Field(
        description="When this was checked (UTC).", examples=["2026-10-13T09:00:00Z"]
    )
    overall: Literal["ok", "degraded", "down"] = Field(
        description="down = the database is unreachable; degraded = something needs attention.",
        examples=["ok"],
    )
    version: str = Field(description="API version.", examples=["0.1.0"])
    uptime_seconds: int = Field(
        description="How long this API process has been running.", examples=[3600]
    )
    checks: list[CheckOut] = Field(description="Every check, in display order.")

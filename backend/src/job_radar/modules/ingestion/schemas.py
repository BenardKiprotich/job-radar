from datetime import datetime
from typing import Literal

from pydantic import Field

from job_radar.modules.ingestion.models import EmployerRunStatus, RunStatus
from job_radar.shared.schemas import ApiModel


class IngestionRunOut(ApiModel):
    id: int = Field(description="Run id.", examples=[12])
    started_at: datetime = Field(
        description="When the run started (UTC).", examples=["2026-10-12T06:00:03Z"]
    )
    finished_at: datetime | None = Field(
        description="When it finished (UTC); null while running.", examples=["2026-10-12T06:02:41Z"]
    )
    status: RunStatus = Field(
        description="running, success, partial (some employers failed) or failed.",
        examples=["success"],
    )
    employers_attempted: int = Field(description="Employers fetched in this run.", examples=[15])
    employers_failed: int = Field(description="Employers whose fetch failed.", examples=[1])
    jobs_found: int = Field(description="Jobs returned by successful fetches.", examples=[842])
    jobs_new: int = Field(description="Jobs seen for the first time.", examples=[17])
    jobs_closed: int = Field(description="Jobs detected as gone.", examples=[9])


class RunEmployerOut(ApiModel):
    employer_id: int = Field(description="Employer id.", examples=[1])
    employer_name: str = Field(description="Employer name.", examples=["Stripe"])
    employer_slug: str = Field(description="Employer slug.", examples=["stripe"])
    status: EmployerRunStatus = Field(description="Result for this employer.", examples=["success"])
    jobs_found: int = Field(description="Jobs returned for this employer.", examples=[54])
    error_message: str | None = Field(
        description="Why the fetch failed, if it did.", examples=[None]
    )
    duration_ms: int = Field(description="Fetch duration in milliseconds.", examples=[1280])


class RecentResult(ApiModel):
    status: EmployerRunStatus = Field(description="Result of that run.", examples=["success"])
    jobs_found: int = Field(description="Jobs returned by that run.", examples=[54])
    run_started_at: datetime = Field(
        description="When that run started (UTC).", examples=["2026-10-12T06:00:03Z"]
    )


class SourceTestOut(ApiModel):
    ok: bool = Field(
        description="True when the source answered and could be read.", examples=[True]
    )
    jobs_found: int = Field(
        description="Postings the source returned right now that a scan would keep.", examples=[12]
    )
    skipped_old: int = Field(
        description="Postings returned but skipped because they have no closing date and are "
        "older than your 'old postings' limit (Settings).",
        examples=[11],
    )
    sample_titles: list[str] = Field(
        description="Up to five titles it returned, so you can see it reads the right page.",
        examples=[["AI Integration Engineer", "Data Engineer"]],
    )
    error: str | None = Field(description="Why the fetch failed, if it did.", examples=[None])
    suggestion: str | None = Field(
        description="What to try next, in plain words; null when nothing is wrong.",
        examples=[None],
    )
    duration_ms: int = Field(description="How long the test took.", examples=[1840])


class EmployerHealth(ApiModel):
    employer_id: int = Field(description="Employer id.", examples=[1])
    employer_name: str = Field(description="Employer name.", examples=["Safaricom"])
    employer_slug: str = Field(description="Employer slug.", examples=["safaricom"])
    ats_type: str = Field(description="Source adapter used.", examples=["workday"])
    health: Literal["healthy", "failing", "empty", "never_run"] = Field(
        description=(
            "failing = the latest fetch failed; empty = the latest fetch worked but returned no "
            "jobs; never_run = no fetch recorded yet."
        ),
        examples=["healthy"],
    )
    consecutive_failures: int = Field(
        description="Failed fetches in a row, counting back from the latest.", examples=[0]
    )
    last_run_at: datetime | None = Field(
        description="When the latest fetch happened (UTC).", examples=["2026-10-12T06:00:03Z"]
    )
    last_success_at: datetime | None = Field(
        description="When a fetch last succeeded (UTC).", examples=["2026-10-12T06:00:03Z"]
    )
    last_error: str | None = Field(
        description="Error of the latest fetch, if it failed.", examples=[None]
    )
    open_jobs: int = Field(description="Jobs currently shown for this employer.", examples=[12])
    recent: list[RecentResult] = Field(description="Latest results, oldest first (for a trend).")
    suggestion: str | None = Field(
        description="What to try for a failing, empty or never-scanned source; null when healthy.",
        examples=[
            "The page layout changed: open the careers page and update this employer's selectors."
        ],
    )


class EmployerHealthReport(ApiModel):
    items: list[EmployerHealth] = Field(
        description="Active employers, failing and empty sources first."
    )


class IngestionRunDetail(IngestionRunOut):
    employers: list[RunEmployerOut] = Field(description="Per-employer results.")

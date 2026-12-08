from datetime import date, datetime

from pydantic import BaseModel, Field

from job_radar.modules.hunt.models import DecisionType
from job_radar.shared.schemas import ApiModel


class DigestJob(ApiModel):
    job_id: int = Field(description="Job id.", examples=[101])
    employer_name: str = Field(description="Employer name.", examples=["Safaricom"])
    title: str = Field(description="Job title.", examples=["Senior Java Developer"])
    location: str | None = Field(description="Location as published.", examples=["Nairobi, Kenya"])
    url: str = Field(description="Posting URL.", examples=["https://careers.example.com/jobs/1"])
    is_kenya: bool = Field(description="True for Kenya-based jobs.", examples=[True])
    role_match: bool = Field(description="Title matches your role keywords.", examples=[True])
    expires_at: datetime | None = Field(
        description="Deadline (UTC), if published.", examples=[None]
    )
    days_left: int | None = Field(description="Days until the deadline.", examples=[3])
    stage: DecisionType | None = Field(
        description="Your pipeline stage for this job, if you decided on it.", examples=["saved"]
    )
    follow_up_on: date | None = Field(description="Follow-up reminder day.", examples=[None])
    first_seen_at: datetime | None = Field(
        description="When Job Radar first saw it (UTC); only set for new jobs.", examples=[None]
    )
    days_in_stage: int | None = Field(
        description="Days since the current stage began; only set for stale applications.",
        examples=[16],
    )


class DigestInterview(ApiModel):
    job_id: int = Field(description="Job id.", examples=[101])
    title: str = Field(description="Job title.", examples=["Senior Java Developer"])
    employer_name: str = Field(description="Employer name.", examples=["Safaricom"])
    url: str = Field(description="Posting URL.", examples=["https://careers.example.com/jobs/1"])
    at: datetime = Field(
        description="When it takes place (UTC).", examples=["2026-10-20T07:00:00Z"]
    )
    kind: str = Field(description="Type of interview.", examples=["Technical interview"])


class Digest(BaseModel):
    generated_at: datetime = Field(
        description="When this was built (UTC).", examples=["2026-10-12T09:00:00Z"]
    )
    since: datetime = Field(
        description="Start of the window: the time you last marked the digest seen (or the "
        "`since` you passed; 24 hours ago on the first visit).",
        examples=["2026-10-11T18:00:00Z"],
    )
    previous_visit_at: datetime | None = Field(
        description="When you last marked the digest seen; null if never.", examples=[None]
    )
    new_total: int = Field(description="Open jobs first seen since then.", examples=[12])
    new_jobs: list[DigestJob] = Field(description="Newest / best-matching of them (max 30).")
    closing_soon: list[DigestJob] = Field(
        description="Saved jobs whose deadline is within 7 days, soonest first."
    )
    follow_ups: list[DigestJob] = Field(
        description="Applied / interview / saved jobs whose follow-up day is today or overdue."
    )
    stale_applications: list[DigestJob] = Field(
        description="Applied / interview jobs with no stage change for a while (default 14 days), "
        "longest waiting first: follow up, or mark them rejected."
    )
    upcoming_interviews: list[DigestInterview] = Field(
        description="Interviews in the next 7 days, soonest first."
    )
    gone: list[DigestJob] = Field(
        description="Saved / applied / interview jobs that closed or expired since then."
    )


class DigestSeen(ApiModel):
    last_visit_at: datetime = Field(
        description="The time now recorded as your last visit (UTC).",
        examples=["2026-10-12T09:00:00Z"],
    )

from datetime import date, datetime
from typing import Literal

from pydantic import Field

from job_radar.modules.jobs.models import JobStatus
from job_radar.shared.schemas import ApiModel


class JobOut(ApiModel):
    id: int = Field(description="Job id.", examples=[101])
    employer_id: int = Field(description="Owning employer id.", examples=[1])
    employer_name: str = Field(description="Owning employer's display name.", examples=["Stripe"])
    external_id: str = Field(
        description="Id of the posting on the source system.", examples=["5832104"]
    )
    title: str = Field(
        description="Job title as published.", examples=["Senior Backend Engineer (Java)"]
    )
    location: str | None = Field(
        description="Location text as published.", examples=["Nairobi, Kenya"]
    )
    is_remote: bool = Field(description="True if the posting is remote.", examples=[False])
    department: str | None = Field(description="Department / team.", examples=["Engineering"])
    employment_type: str | None = Field(
        description="Employment type as published.", examples=["Full-time"]
    )
    description_text: str = Field(
        description="Plain-text description.", examples=["We are looking for an engineer to..."]
    )
    url: str = Field(
        description="Link to the posting.",
        examples=["https://boards.greenhouse.io/stripe/jobs/5832104"],
    )
    posted_at: datetime | None = Field(
        description="Publication time, if the source provides it (UTC).",
        examples=["2026-10-10T08:00:00Z"],
    )
    expires_at: datetime | None = Field(
        description="Application deadline (UTC, date precision) when the source publishes one; "
        "the job is live through that day. Null when unknown.",
        examples=["2026-11-15T00:00:00Z"],
    )
    salary_text: str | None = Field(
        description="Salary text, if published.", examples=["KES 300,000 - 450,000"]
    )
    status: JobStatus = Field(
        description="'open' while listed at the source; 'closed' once it disappears.",
        examples=["open"],
    )
    first_seen_at: datetime = Field(
        description="When Job Radar first saw it (UTC).", examples=["2026-10-11T06:00:00Z"]
    )
    last_seen_at: datetime = Field(
        description="Last ingestion run that saw it (UTC).", examples=["2026-10-12T06:00:00Z"]
    )
    closed_at: datetime | None = Field(
        description="When it was detected as gone (UTC).", examples=[None]
    )
    duplicates: int = Field(
        default=0,
        description="With `collapse_duplicates=true`: other matching postings of the same "
        "employer, title and location that this one stands for. Otherwise 0.",
        examples=[0],
    )
    role_match: bool = Field(
        default=False,
        description="True when the job title contains one of your role keywords "
        "(JOBRADAR_ROLE_KEYWORDS). Such jobs are listed first within Kenya / outside Kenya, "
        "followed by jobs that only mention a keyword in the description.",
        examples=[True],
    )
    is_kenya: bool = Field(
        description="True when the job is located in Kenya (primary market). False jobs are secondary.",
        examples=[True],
    )


class PurgeOut(ApiModel):
    before: date = Field(description="Cut-off date that was applied.", examples=["2026-07-01"])
    jobs_deleted: int = Field(description="Closed jobs deleted.", examples=[312])
    sightings_deleted: int = Field(description="Job sightings deleted with them.", examples=[1840])


class FieldChangeOut(ApiModel):
    field: str = Field(description="Which field changed.", examples=["expires_at"])
    before: str | None = Field(description="Previous value.", examples=["2026-10-30"])
    after: str | None = Field(description="New value.", examples=["2026-11-15"])


class DiffLineOut(ApiModel):
    op: Literal["+", "-", " "] = Field(
        description="'+' added, '-' removed, ' ' unchanged context.", examples=["+"]
    )
    text: str = Field(description="The line of description text.", examples=["Apply by 15 Nov"])


class JobChangeOut(ApiModel):
    changed_at: datetime = Field(
        description="When Job Radar noticed the edit (UTC).", examples=["2026-10-12T06:00:00Z"]
    )
    fields: list[FieldChangeOut] = Field(description="Structured fields that changed.")
    description_diff: list[DiffLineOut] = Field(
        description="Line diff of the description (empty when it did not change; max 200 lines)."
    )


class JobHistory(ApiModel):
    job_id: int = Field(description="Job id.", examples=[101])
    changes: list[JobChangeOut] = Field(
        description="Edits the employer made since Job Radar first saw it, newest first."
    )


class PrivacyFlagOut(ApiModel):
    kind: str = Field(description="What is asked for.", examples=["national_id"])
    label: str = Field(
        description="Plain-language description.", examples=["National ID or identity number"]
    )
    severity: Literal["high", "medium"] = Field(
        description="'high' for identity and personal details, 'medium' for salary, photo and "
        "statutory numbers.",
        examples=["high"],
    )
    source: Literal["advert", "employer"] = Field(
        description="'advert' = found in the advert text; 'employer' = a note you recorded on "
        "the employer (selector_config.sensitive_application).",
        examples=["advert"],
    )
    snippet: str = Field(
        description="The text around the match, so you can judge it yourself.",
        examples=["...attach a copy of your National ID and payslip..."],
    )


class PrivacyOut(ApiModel):
    job_id: int = Field(description="Job id.", examples=[101])
    flags: list[PrivacyFlagOut] = Field(
        description="Sensitive data the advert (or your note on the employer) says is requested. "
        "Empty means none was found in the advert, not that the application form asks for none."
    )

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from job_radar.shared.schemas import ApiModel


class TitleCount(ApiModel):
    title: str = Field(
        description="Normalised (lower-cased) job title.", examples=["senior backend engineer"]
    )
    count: int = Field(description="Postings first seen in the range.", examples=[14])
    role_match: bool = Field(
        default=False,
        description="True when the title matches your role keywords (JOBRADAR_ROLE_KEYWORDS).",
        examples=[True],
    )


class EmployerCount(ApiModel):
    employer_id: int = Field(description="Employer id.", examples=[1])
    employer_name: str = Field(description="Employer name.", examples=["Stripe"])
    count: int = Field(description="Postings first seen in the range.", examples=[23])


class PostingBucket(ApiModel):
    bucket_start: datetime = Field(
        description="Start of the day/week bucket (UTC).", examples=["2026-10-05T00:00:00Z"]
    )
    count: int = Field(
        description="New postings first seen in the bucket (0 when none).", examples=[18]
    )


class SkillCount(ApiModel):
    skill: str = Field(description="Technology or tool mentioned in postings.", examples=["Python"])
    count: int = Field(
        description="Postings that mention it (required or as an advantage).", examples=[7]
    )
    required_count: int = Field(
        description="Postings where it is in the title or stated as expected.", examples=[2]
    )
    advantage_count: int = Field(
        description="Postings that only list it as an 'added advantage' / preferred.", examples=[5]
    )
    share: float = Field(description="count / jobs_considered (0-1).", examples=[0.18])


class StatsSeries[T](BaseModel):
    """Envelope for stats lists: the items plus the effective date range that was applied."""

    model_config = ConfigDict(populate_by_name=True)

    from_: datetime = Field(
        alias="from", description="Range start applied (UTC).", examples=["2026-09-12T00:00:00Z"]
    )
    to: datetime = Field(description="Range end applied (UTC).", examples=["2026-10-12T00:00:00Z"])
    items: list[T] = Field(description="Aggregated rows.")


class SummaryOut(ApiModel):
    open_jobs: int = Field(description="Jobs currently open.", examples=[842])
    new_today: int = Field(description="Jobs first seen since 00:00 UTC today.", examples=[17])
    kenya_open_jobs: int = Field(
        description="Open jobs located in Kenya (primary market).", examples=[310]
    )
    kenya_new_today: int = Field(
        description="Kenyan jobs first seen since 00:00 UTC today.", examples=[6]
    )
    closed_today: int = Field(
        description="Jobs detected as closed since 00:00 UTC today.", examples=[9]
    )
    employers_count: int = Field(description="Active employers being tracked.", examples=[15])
    last_successful_run_at: datetime | None = Field(
        description="Finish time of the latest run with status success or partial; null if none.",
        examples=["2026-10-12T06:02:41Z"],
    )


class SkillsSummary(BaseModel):
    """Skills mentioned across the live postings of a range; descriptive, not market demand."""

    model_config = ConfigDict(populate_by_name=True)

    from_: datetime = Field(
        alias="from", description="Range start applied (UTC).", examples=["2026-09-12T00:00:00Z"]
    )
    to: datetime = Field(description="Range end applied (UTC).", examples=["2026-10-12T00:00:00Z"])
    scope: str = Field(
        description="'all' postings or only 'roles' in your role groups.", examples=["all"]
    )
    jobs_considered: int = Field(
        description="Live postings the shares are based on.", examples=[39]
    )
    jobs_without_description: int = Field(
        description="Considered postings with no description text (they cannot match any skill).",
        examples=[4],
    )
    items: list[SkillCount] = Field(
        description="Skills, most mentioned first; zero-count skills omitted."
    )


class EmployerTrend(ApiModel):
    employer_id: int = Field(description="Employer id.", examples=[1])
    employer_name: str = Field(description="Employer name.", examples=["Safaricom"])
    total: int = Field(description="Postings first seen over all the weeks.", examples=[24])
    new_per_week: list[int] = Field(description="New postings per week, aligned with `weeks`.")


class TrendsOut(BaseModel):
    weeks: list[datetime] = Field(description="Start of each week (UTC, Monday), oldest first.")
    new_per_week: list[int] = Field(description="Postings first seen per week (any status).")
    closed_per_week: list[int] = Field(description="Postings detected as gone per week.")
    employers: list[EmployerTrend] = Field(
        description="The employers with the most new postings, busiest first."
    )


class TimeToClose(ApiModel):
    employer_id: int = Field(description="Employer id.", examples=[1])
    employer_name: str = Field(description="Employer name.", examples=["KCB Group"])
    closed_jobs: int = Field(description="Closed postings the median is based on.", examples=[12])
    median_days: float = Field(
        description="Median days from first seen to detected gone.", examples=[18.5]
    )


class TimeToCloseReport(BaseModel):
    items: list[TimeToClose] = Field(description="Employers, fastest-closing first.")


class FunnelStage(ApiModel):
    stage: str = Field(
        description="Pipeline stage: applied, interview or offer.", examples=["interview"]
    )
    count: int = Field(description="Applications that reached this stage.", examples=[3])
    rate_from_previous: float | None = Field(
        description="Share of the previous stage that got here (0-1); null for the first stage.",
        examples=[0.25],
    )


class EmployerOutcome(ApiModel):
    employer_id: int = Field(description="Employer id.", examples=[34])
    employer_name: str = Field(description="Employer name.", examples=["CIC Insurance Group"])
    applications: int = Field(description="Applications sent to this employer.", examples=[2])
    interviews: int = Field(description="Of those, how many reached an interview.", examples=[1])
    offers: int = Field(description="Of those, how many became an offer.", examples=[0])
    rejections: int = Field(description="Of those, how many were rejected.", examples=[0])
    waiting: int = Field(description="Applied and no later stage recorded.", examples=[1])
    median_days_to_response: float | None = Field(
        description="Median days from applying to the first later stage; null when none yet.",
        examples=[6.0],
    )


class WeekCount(ApiModel):
    week_start: datetime = Field(
        description="Monday of the week (UTC).", examples=["2026-11-02T00:00:00Z"]
    )
    applications: int = Field(description="Applications sent that week.", examples=[3])


class FunnelOut(ApiModel):
    applications: int = Field(description="Jobs you applied for (ever).", examples=[7])
    stages: list[FunnelStage] = Field(description="Applied, interview and offer counts and rates.")
    rejected: int = Field(description="Applications recorded as rejected.", examples=[1])
    waiting: int = Field(description="Applications with no later stage yet.", examples=[4])
    median_days_to_response: float | None = Field(
        description="Median days from applying to the first later stage across all employers.",
        examples=[7.5],
    )
    saved: int = Field(description="Jobs currently saved and not yet applied for.", examples=[2])
    ruled_out: int = Field(description="Jobs you ruled out.", examples=[5])
    by_employer: list[EmployerOutcome] = Field(description="Outcomes per employer, most first.")
    weekly: list[WeekCount] = Field(
        description="Applications per week, last 12 weeks, oldest first."
    )

from datetime import datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from job_radar.config.database import get_db
from job_radar.config.settings import Settings, get_settings
from job_radar.modules.stats import service
from job_radar.modules.stats.schemas import (
    EmployerCount,
    FunnelOut,
    PostingBucket,
    SkillsSummary,
    StatsSeries,
    SummaryOut,
    TimeToCloseReport,
    TitleCount,
    TrendsOut,
)
from job_radar.modules.stats.service import DateRange, Interval
from job_radar.shared import preferences
from job_radar.shared.schemas import Region, error_responses

router = APIRouter(prefix="/stats", tags=["Stats"])

DbSession = Annotated[Session, Depends(get_db)]


def date_range(
    from_: Annotated[
        datetime | None,
        Query(
            alias="from",
            description="Range start, ISO 8601 (naive = UTC). Default: 30 days before `to`.",
            examples=["2026-09-12T00:00:00Z"],
        ),
    ] = None,
    to: Annotated[
        datetime | None,
        Query(
            description="Range end, ISO 8601 (naive = UTC). Default: now.",
            examples=["2026-10-12T00:00:00Z"],
        ),
    ] = None,
    region: Annotated[
        Region | None,
        Query(
            description="Only Kenyan jobs ('kenya') or only jobs elsewhere ('other'). Default: all.",
            examples=["kenya"],
        ),
    ] = None,
) -> DateRange:
    return service.resolve_range(from_, to, region)


Range = Annotated[DateRange, Depends(date_range)]
Limit = Annotated[
    int, Query(ge=1, le=100, description="Maximum number of rows to return.", examples=[10])
]
_ERRORS = error_responses(400, 422, 500)


@router.get(
    "/top-titles",
    operation_id="get_top_titles",
    summary="Most frequently posted titles",
    description="Normalised job titles with the number of postings first seen in the date range. "
    "Titles related to your role keywords come first (`role_first`), then the most frequent.",
    response_model=StatsSeries[TitleCount],
    responses=_ERRORS,
)
def get_top_titles(
    db: DbSession,
    r: Range,
    settings: Annotated[Settings, Depends(get_settings)],
    role_first: Annotated[
        bool,
        Query(
            description="List titles related to your role first, then by frequency.",
            examples=[True],
        ),
    ] = True,
    limit: Limit = 10,
) -> StatsSeries[TitleCount]:
    return service.top_titles(db, r, limit, preferences.role_keywords(db), role_first)


@router.get(
    "/top-employers",
    operation_id="get_top_employers",
    summary="Employers with the most postings",
    description="Employers ranked by number of postings first seen in the date range.",
    response_model=StatsSeries[EmployerCount],
    responses=_ERRORS,
)
def get_top_employers(db: DbSession, r: Range, limit: Limit = 10) -> StatsSeries[EmployerCount]:
    return service.top_employers(db, r, limit)


@router.get(
    "/trends",
    operation_id="get_trends",
    summary="Weekly hiring trends",
    description=(
        "Postings first seen and postings detected as gone, per week, overall and for the "
        "employers with the most new postings. Includes closed postings, so it shows history "
        "(unlike the live-only counts elsewhere)."
    ),
    response_model=TrendsOut,
    responses=_ERRORS,
)
def get_trends(
    db: DbSession,
    weeks: Annotated[
        int, Query(ge=2, le=52, description="How many weeks to cover.", examples=[12])
    ] = 12,
    region: Annotated[
        Region | None,
        Query(
            description="Only Kenyan ('kenya') or only other jobs ('other').", examples=["kenya"]
        ),
    ] = None,
) -> TrendsOut:
    return service.trends(db, weeks, region)


@router.get(
    "/time-to-close",
    operation_id="get_time_to_close",
    summary="How long postings stay open, per employer",
    description=(
        "Median days between first seen and detected gone, for employers with at least 3 closed "
        "postings. Fastest first. A rough guide to how long you have to apply."
    ),
    response_model=TimeToCloseReport,
    responses=_ERRORS,
)
def get_time_to_close(
    db: DbSession,
    region: Annotated[
        Region | None,
        Query(
            description="Only Kenyan ('kenya') or only other jobs ('other').", examples=["kenya"]
        ),
    ] = None,
) -> TimeToCloseReport:
    return TimeToCloseReport(items=service.time_to_close(db, region))


@router.get(
    "/postings-over-time",
    operation_id="get_postings_over_time",
    summary="New postings per day or week",
    description="Number of postings first seen per bucket (UTC; weeks start Monday). "
    "Buckets without postings are included with count 0.",
    response_model=StatsSeries[PostingBucket],
    responses=_ERRORS,
)
def get_postings_over_time(
    db: DbSession,
    r: Range,
    interval: Annotated[Interval, Query(description="Bucket size.", examples=["day"])] = "day",
) -> StatsSeries[PostingBucket]:
    return service.postings_over_time(db, r, interval)


@router.get(
    "/skills",
    operation_id="get_skills",
    summary="Skills mentioned in postings",
    description=(
        "How many live postings in the range mention each technology / tool (whole-word match on "
        "title and description), split into postings that state it as expected (`required_count`) "
        "and those that only list it as an added advantage (`advantage_count`; a sentence-level "
        "heuristic). `share` is count / `jobs_considered`. This describes the postings we ingest, "
        "not the job market. Skills come from the hunt profile's technology catalog plus "
        "JOBRADAR_SKILL_KEYWORDS."
    ),
    response_model=SkillsSummary,
    responses=_ERRORS,
)
def get_skills(
    db: DbSession,
    r: Range,
    settings: Annotated[Settings, Depends(get_settings)],
    scope: Annotated[
        Literal["all", "roles"],
        Query(
            description="'all' postings, or only 'roles' that fall in your role groups.",
            examples=["all"],
        ),
    ] = "all",
    limit: Limit = 20,
) -> SkillsSummary:
    return service.skills(
        db,
        r,
        profile_path=settings.hunt_profile_path,
        extra_keywords=settings.skill_keywords,
        scope=scope,
        limit=limit,
    )


@router.get(
    "/summary",
    operation_id="get_stats_summary",
    summary="Dashboard summary",
    description="Headline numbers: open jobs, new/closed since 00:00 UTC today, active employers, "
    "and when the last successful ingestion finished.",
    response_model=SummaryOut,
    responses=error_responses(500),
)
def get_stats_summary(db: DbSession) -> SummaryOut:
    return service.summary(db)


@router.get(
    "/funnel",
    operation_id="get_application_funnel",
    summary="Your applications: applied, interview, offer",
    description=(
        "Counts and conversion rates from the stage history in your tracker, outcomes per "
        "employer, the median days employers took to respond, and applications per week "
        "(last 12 weeks). Jobs you only saved or ruled out are counted separately."
    ),
    response_model=FunnelOut,
    responses=_ERRORS,
)
def get_application_funnel(db: DbSession) -> FunnelOut:
    return service.funnel(db)

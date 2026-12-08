from datetime import date, datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Path, Query, Response
from sqlalchemy.orm import Session

from job_radar.config.database import get_db
from job_radar.config.settings import Settings, get_settings
from job_radar.modules.jobs import service
from job_radar.modules.jobs.repository import JobFilters
from job_radar.modules.jobs.schemas import JobHistory, JobOut, PrivacyOut, PurgeOut
from job_radar.shared import preferences
from job_radar.shared.auth import require_api_key
from job_radar.shared.pagination import PageParams, page_params
from job_radar.shared.schemas import Page, Region, error_responses

router = APIRouter(prefix="/jobs", tags=["Jobs"])
admin_router = APIRouter(prefix="/admin/jobs", tags=["Admin"])

DbSession = Annotated[Session, Depends(get_db)]
AppSettings = Annotated[Settings, Depends(get_settings)]
SortField = Literal[
    "first_seen_at", "-first_seen_at", "last_seen_at", "-last_seen_at", "title", "-title"
]


@router.get(
    "",
    operation_id="list_jobs",
    summary="Search jobs",
    description=(
        "Filterable, sortable, paginated list of live jobs (closed and expired jobs are never returned). "
        "Kenyan jobs (`is_kenya`) are listed before all others unless `kenya_first=false`; "
        "within each group, jobs matching your role keywords (`role_match`) come first unless "
        "`role_first=false`; then the chosen `sort` applies. Use `region` to restrict to one side."
    ),
    response_model=Page[JobOut],
    responses=error_responses(422, 500),
)
def list_jobs(
    db: DbSession,
    settings: AppSettings,
    params: Annotated[PageParams, Depends(page_params)],
    q: Annotated[
        str | None,
        Query(
            min_length=1,
            max_length=200,
            description="Case-insensitive search in title, description and employer name.",
            examples=["java"],
        ),
    ] = None,
    employer_id: Annotated[
        int | None, Query(description="Only jobs of this employer.", examples=[1])
    ] = None,
    location: Annotated[
        str | None,
        Query(description="Case-insensitive substring of the location.", examples=["Nairobi"]),
    ] = None,
    remote: Annotated[
        bool | None,
        Query(description="Only remote (true) or on-site (false) jobs.", examples=[True]),
    ] = None,
    employment_type: Annotated[
        str | None,
        Query(description="Exact employment type, case-insensitive.", examples=["Full-time"]),
    ] = None,
    first_seen_from: Annotated[
        datetime | None,
        Query(
            description="First seen at or after this ISO 8601 time (naive = UTC).",
            examples=["2026-10-01T00:00:00Z"],
        ),
    ] = None,
    first_seen_to: Annotated[
        datetime | None,
        Query(
            description="First seen at or before this ISO 8601 time (naive = UTC).",
            examples=["2026-10-31T23:59:59Z"],
        ),
    ] = None,
    sort: Annotated[
        SortField,
        Query(description="Sort field; prefix '-' for descending.", examples=["-first_seen_at"]),
    ] = "-first_seen_at",
    region: Annotated[
        Region | None,
        Query(
            description="Only Kenyan jobs ('kenya') or only jobs elsewhere ('other').",
            examples=["kenya"],
        ),
    ] = None,
    kenya_first: Annotated[
        bool,
        Query(description="List Kenyan jobs before others, then apply `sort`.", examples=[True]),
    ] = True,
    role_first: Annotated[
        bool,
        Query(
            description="Within each group, list jobs related to your role first (title match "
            "before description match), then apply `sort`.",
            examples=[True],
        ),
    ] = True,
    collapse_duplicates: Annotated[
        bool,
        Query(
            description="Show one posting per vacancy: postings with the same employer, title "
            "and location are folded into the newest, and `duplicates` says how many.",
            examples=[False],
        ),
    ] = False,
) -> Page[JobOut]:
    filters = JobFilters(
        q=q,
        employer_id=employer_id,
        location=location,
        remote=remote,
        employment_type=employment_type,
        first_seen_from=first_seen_from,
        first_seen_to=first_seen_to,
        region=region,
        collapse_duplicates=collapse_duplicates,
    )
    return service.search_jobs(
        db,
        filters,
        sort=sort,
        limit=params.limit,
        offset=params.offset,
        kenya_first=kenya_first,
        role_keywords=preferences.role_keywords(db),
        role_first=role_first,
    )


# Declared before "/{job_id}" so that "new" is not parsed as an id.
@router.get(
    "/new",
    operation_id="list_new_jobs",
    summary="Jobs first seen recently",
    description="Open jobs first seen at or after `since` (default: the last 24 hours), Kenyan jobs first, then jobs related to your role.",
    response_model=Page[JobOut],
    responses=error_responses(422, 500),
)
def list_new_jobs(
    db: DbSession,
    settings: AppSettings,
    params: Annotated[PageParams, Depends(page_params)],
    since: Annotated[
        datetime | None,
        Query(
            description="ISO 8601 timestamp (naive = UTC). Defaults to 24 hours ago.",
            examples=["2026-10-11T00:00:00Z"],
        ),
    ] = None,
    region: Annotated[
        Region | None,
        Query(
            description="Only Kenyan jobs ('kenya') or only jobs elsewhere ('other').",
            examples=["kenya"],
        ),
    ] = None,
) -> Page[JobOut]:
    return service.new_jobs(
        db,
        since=since,
        limit=params.limit,
        offset=params.offset,
        region=region,
        role_keywords=preferences.role_keywords(db),
    )


@router.get(
    "/export.csv",
    operation_id="export_jobs_csv",
    summary="Export jobs as CSV",
    description=(
        "The same filters and ordering as `GET /jobs`, as a CSV download (up to 5000 rows, "
        "no paging)."
    ),
    response_class=Response,
    responses={
        **error_responses(422, 500),
        200: {
            "description": "CSV document.",
            "content": {"text/csv": {"schema": {"type": "string"}}},
        },
    },
)
def export_jobs_csv(
    db: DbSession,
    q: Annotated[
        str | None,
        Query(min_length=1, max_length=200, description="Search text.", examples=["java"]),
    ] = None,
    employer_id: Annotated[
        int | None, Query(description="Only this employer.", examples=[1])
    ] = None,
    location: Annotated[
        str | None, Query(description="Location substring.", examples=["Nairobi"])
    ] = None,
    remote: Annotated[
        bool | None, Query(description="Only remote / on-site jobs.", examples=[False])
    ] = None,
    employment_type: Annotated[
        str | None, Query(description="Exact employment type.", examples=["Full-time"])
    ] = None,
    region: Annotated[
        Region | None, Query(description="'kenya' or 'other'.", examples=["kenya"])
    ] = None,
    sort: Annotated[
        SortField,
        Query(description="Sort field; '-' prefix = descending.", examples=["-first_seen_at"]),
    ] = "-first_seen_at",
    collapse_duplicates: Annotated[
        bool, Query(description="One posting per vacancy.", examples=[True])
    ] = False,
) -> Response:
    filters = JobFilters(
        q=q,
        employer_id=employer_id,
        location=location,
        remote=remote,
        employment_type=employment_type,
        region=region,
        collapse_duplicates=collapse_duplicates,
    )
    content = service.export_csv(
        db,
        filters,
        sort=sort,
        kenya_first=True,
        role_keywords=preferences.role_keywords(db),
        role_first=True,
        limit=5000,
    )
    return Response(
        content=content,
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="job-radar-jobs.csv"'},
    )


@router.get(
    "/{job_id}/privacy",
    operation_id="get_job_privacy",
    summary="Sensitive data an application asks for",
    description=(
        "Flags adverts that ask for an ID number, passport, payslip or bank statement, gender, "
        "age, marital status, religion, ethnicity, a photo, medical details or statutory "
        "numbers, using plain text rules (no model). It only sees the advert: record what an "
        "application form asks for on the employer with "
        "`selector_config.sensitive_application` (a list of short notes) and it is shown on "
        "all of that employer's jobs."
    ),
    response_model=PrivacyOut,
    responses=error_responses(404, 422, 500),
)
def get_job_privacy(
    job_id: Annotated[int, Path(description="Job id.", examples=[101])], db: DbSession
) -> PrivacyOut:
    return service.privacy(db, job_id)


@router.get(
    "/{job_id}",
    operation_id="get_job",
    summary="Get a job",
    description="Returns one live job by id. Closed or expired jobs answer 404.",
    response_model=JobOut,
    responses=error_responses(404, 422, 500),
)
def get_job(
    job_id: Annotated[int, Path(description="Job id.", examples=[101])],
    db: DbSession,
    settings: AppSettings,
) -> JobOut:
    return service.get_job(db, job_id, preferences.role_keywords(db))


@router.get(
    "/{job_id}/history",
    operation_id="get_job_history",
    summary="Get what changed in a job posting",
    description=(
        "Edits the employer made to this posting since Job Radar first saw it: changed title, "
        "location, employment type, salary and deadline, plus a line diff of the description. "
        "Newest first; empty when the posting never changed."
    ),
    response_model=JobHistory,
    responses=error_responses(404, 422, 500),
)
def get_job_history(
    job_id: Annotated[int, Path(description="Job id.", examples=[101])], db: DbSession
) -> JobHistory:
    return service.get_job_history(db, job_id)


@admin_router.delete(
    "/purge",
    operation_id="purge_jobs",
    summary="Purge old closed jobs",
    description=(
        "**Irreversible.** Deletes closed jobs whose `closed_at` is before the given date, "
        "together with their sightings. Open jobs are never touched. Requires `confirm=true`, "
        "and X-API-Key when auth is enabled."
    ),
    response_model=PurgeOut,
    dependencies=[Depends(require_api_key)],
    responses=error_responses(400, 401, 422, 500),
)
def purge_jobs(
    db: DbSession,
    before: Annotated[
        date,
        Query(
            description="Delete jobs closed before this date (YYYY-MM-DD, UTC).",
            examples=["2026-07-01"],
        ),
    ],
    confirm: Annotated[
        bool, Query(description="Must be true, otherwise nothing is deleted.", examples=[True])
    ] = False,
) -> PurgeOut:
    return service.purge_closed_jobs(db, before, confirm=confirm)

from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Path, Query, Response
from sqlalchemy.orm import Session

from job_radar.config.database import get_db
from job_radar.config.settings import Settings, get_settings
from job_radar.modules.hunt import applications, service
from job_radar.modules.hunt.models import DecisionType
from job_radar.modules.hunt.schemas import (
    ApplicationsEmailIn,
    ApplicationsEmailOut,
    DecisionIn,
    DecisionOut,
    HuntJob,
    HuntResponse,
    TrackerResponse,
    WeeklyReview,
)
from job_radar.shared.auth import require_api_key
from job_radar.shared.schemas import error_responses

router = APIRouter(prefix="/hunt", tags=["Hunt"])

DbSession = Annotated[Session, Depends(get_db)]


@router.get(
    "",
    operation_id="get_hunt",
    summary="Job-hunt analysis",
    description=(
        "Every live job analysed against your hunt profile: role group, fit score with "
        "reasons, detected tech stack, salary / deadline as published, work arrangement, "
        "employment type, whether it is confirmed open, and your saved / applied / ruled-out "
        "decision. Sorted best fit first. Jobs outside your criteria are included with "
        "`filtered_reason` set so the client can group them. Nothing is invented: values a "
        "posting does not state are null or 'not stated'."
    ),
    response_model=HuntResponse,
    responses=error_responses(500),
)
def get_hunt(db: DbSession, settings: Annotated[Settings, Depends(get_settings)]) -> HuntResponse:
    return service.build_hunt(db, settings.hunt_profile_path)


@router.get(
    "/jobs/{job_id}",
    operation_id="get_hunt_job",
    summary="Fit analysis of one job",
    description=(
        "The same analysis `GET /hunt` gives every job (score and reasons, role group, city, "
        "work arrangement, skills split into yours and the gap), for a single live job. "
        "Closed or expired jobs answer 404."
    ),
    response_model=HuntJob,
    responses=error_responses(404, 422, 500),
)
def get_hunt_job(
    job_id: Annotated[int, Path(description="Job id.", examples=[101])],
    db: DbSession,
    settings: Annotated[Settings, Depends(get_settings)],
) -> HuntJob:
    return service.get_hunt_job(db, settings.hunt_profile_path, job_id)


@router.get(
    "/weekly-review",
    operation_id="get_weekly_review",
    summary="This week against last week",
    description=(
        "How many jobs you saved, applied to, took to interview, got offers for or were "
        "rejected from, and how many new matching postings appeared: this week (Monday until "
        "now, UTC) and the previous week. Stage counts come from the history in your tracker."
    ),
    response_model=WeeklyReview,
    responses=error_responses(500),
)
def get_weekly_review(
    db: DbSession, settings: Annotated[Settings, Depends(get_settings)]
) -> WeeklyReview:
    return service.weekly_review(db, settings.hunt_profile_path)


@router.get(
    "/tracker",
    operation_id="get_tracker",
    summary="Application tracker",
    description=(
        "Every job you decided on, with its pipeline stage (saved, applied, interview, offer, "
        "rejected), notes, follow-up day, deadline and stage history. Ruled-out jobs are left "
        "out unless asked for."
    ),
    response_model=TrackerResponse,
    responses=error_responses(422, 500),
)
def get_tracker(
    db: DbSession,
    include_ruled_out: Annotated[
        bool, Query(description="Also list jobs you ruled out.", examples=[False])
    ] = False,
) -> TrackerResponse:
    return service.tracker(db, include_ruled_out=include_ruled_out)


StageFilter = Annotated[
    Literal["applied", "interview", "offer", "rejected"] | None,
    Query(
        description="Only applications now at this stage. Empty = every job you applied for.",
        examples=["interview"],
    ),
]


@router.get(
    "/applications.pdf",
    operation_id="get_applications_pdf",
    summary="Your applications as a PDF",
    description=(
        "One row per job you applied for, oldest application first: #, employer, job title "
        "(linked to the posting), location, date of application, closing day, status, follow-up "
        "day and note, with counts per stage at the top. Landscape A4, header row repeated on "
        "every page, pages numbered. Dates are shown in the configured time zone."
    ),
    response_class=Response,
    responses={
        **error_responses(422, 500),
        200: {
            "description": "The PDF report.",
            "content": {"application/pdf": {"schema": {"type": "string", "format": "binary"}}},
        },
    },
)
def get_applications_pdf(
    db: DbSession, settings: Annotated[Settings, Depends(get_settings)], stage: StageFilter = None
) -> Response:
    data, filename, _ = applications.pdf(db, settings, DecisionType(stage) if stage else None)
    return Response(
        content=data,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.post(
    "/applications/email",
    operation_id="email_applications_pdf",
    summary="E-mail your applications as a PDF",
    description=(
        "Sends the same PDF as an attachment through the SMTP account set up in the backend "
        ".env. `to` is one plain address (empty = your notification address). Answers 400 when "
        "no valid address or no mail setup exists, and 503 when the mail server refuses or "
        "cannot be reached. Requires X-API-Key when auth is enabled."
    ),
    response_model=ApplicationsEmailOut,
    dependencies=[Depends(require_api_key)],
    responses=error_responses(400, 401, 422, 503, 500),
)
def email_applications_pdf(
    body: ApplicationsEmailIn,
    db: DbSession,
    settings: Annotated[Settings, Depends(get_settings)],
) -> ApplicationsEmailOut:
    stage = DecisionType(body.stage) if body.stage else None
    sent_to, filename, count = applications.email(db, settings, body.to, body.message, stage)
    return ApplicationsEmailOut(sent_to=sent_to, attachment=filename, applications=count)


@router.get(
    "/calendar.ics",
    operation_id="get_hunt_calendar",
    summary="Deadlines and follow-ups as a calendar file",
    description=(
        "An iCalendar (.ics) file with the deadline of every saved, applied or interview-stage "
        "job that is still open, plus your follow-up days. Import it into any calendar app or "
        "subscribe to this URL."
    ),
    response_class=Response,
    responses={
        **error_responses(500),
        200: {
            "description": "iCalendar document.",
            "content": {"text/calendar": {"schema": {"type": "string"}}},
        },
    },
)
def get_hunt_calendar(db: DbSession) -> Response:
    return Response(
        content=service.calendar_ics(db),
        media_type="text/calendar",
        headers={"Content-Disposition": 'attachment; filename="job-radar.ics"'},
    )


@router.put(
    "/decisions",
    operation_id="set_hunt_decision",
    summary="Save / mark applied / rule out a job",
    description="Stores your decision for a job (replacing any previous one) and records stage "
    "changes in its history. Applied and ruled-out jobs are hidden from the hunt by default. "
    "Requires X-API-Key when auth is enabled.",
    response_model=DecisionOut,
    dependencies=[Depends(require_api_key)],
    responses=error_responses(401, 404, 422, 500),
)
def set_hunt_decision(body: DecisionIn, db: DbSession) -> DecisionOut:
    return service.set_decision(db, body)


@router.delete(
    "/decisions/{job_id}",
    operation_id="clear_hunt_decision",
    summary="Clear your decision about a job",
    description="Removes the saved / applied / ruled-out mark. Requires X-API-Key when auth is enabled.",
    status_code=204,
    response_class=Response,
    dependencies=[Depends(require_api_key)],
    responses=error_responses(401, 404, 422, 500),
)
def clear_hunt_decision(
    job_id: Annotated[int, Path(description="Job id.", examples=[101])], db: DbSession
) -> Response:
    service.clear_decision(db, job_id)
    return Response(status_code=204)

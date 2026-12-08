from typing import Annotated, Any

from fastapi import APIRouter, Depends, Path, Query
from fastapi.responses import Response
from sqlalchemy.orm import Session

from job_radar.config.database import get_db
from job_radar.modules.ai.router import Provider
from job_radar.modules.apply import service
from job_radar.modules.apply.schemas import InterviewPrepOut
from job_radar.shared.auth import require_api_key
from job_radar.shared.exceptions import ServiceUnavailableError
from job_radar.shared.schemas import error_responses

router = APIRouter(prefix="/apply", tags=["Apply"], dependencies=[Depends(require_api_key)])

DbSession = Annotated[Session, Depends(get_db)]
JobId = Annotated[int, Path(description="Job id.", examples=[3437])]


def _pdf_responses(*codes: int) -> dict[int | str, dict[str, Any]]:
    ref = {"application/json": {"schema": {"$ref": "#/components/schemas/ErrorResponse"}}}
    errors = {
        code: {"description": body["description"], "content": ref}
        for code, body in error_responses(*codes).items()
    }
    return {
        200: {
            "description": "The PDF.",
            "content": {"application/pdf": {"schema": {"type": "string", "format": "binary"}}},
        },
        **errors,
    }


@router.get(
    "/jobs/{job_id}/cv",
    operation_id="get_tailored_cv",
    summary="Your CV, ordered for one job (PDF)",
    description=(
        "Your saved CV as a PDF with the skills lines, and the bullets inside each role, put in "
        "the order that fits this job best (by meaning when local AI is on, otherwise by shared "
        "words). Nothing is added, removed or reworded; roles stay in date order. `headline` "
        "replaces the line under your name with your own words. The header `X-Ordering` says how "
        "relevance was judged."
    ),
    response_class=Response,
    responses=_pdf_responses(400, 401, 404, 422, 500),
)
def get_tailored_cv(
    job_id: JobId,
    db: DbSession,
    provider: Provider,
    headline: Annotated[
        str | None,
        Query(
            max_length=160,
            description="Your own headline to print under your name. Default: the one in your CV.",
            examples=["Observability & Automation Engineer"],
        ),
    ] = None,
) -> Response:
    data, name, method = service.cv_pdf(db, provider, job_id, headline)
    return Response(
        data,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{name}"', "X-Ordering": method},
    )


@router.post(
    "/jobs/{job_id}/cover-letter",
    operation_id="make_cover_letter",
    summary="A cover letter for one job (PDF)",
    description=(
        "A short letter built from the lines of your CV that fit the job best. With local AI on "
        "the model drafts it, but only from those lines, and code rejects the draft if it "
        "contains a number or capitalised name your CV does not (a plain template made of your "
        "own words is used instead). Headers: `X-Letter-Source` is `model` or `template`; "
        "`X-Letter-Notes` says why a draft was not used. A model draft can take a minute or two."
    ),
    response_class=Response,
    responses=_pdf_responses(400, 401, 404, 422, 500),
)
def make_cover_letter(
    job_id: JobId,
    db: DbSession,
    provider: Provider,
    use_model: Annotated[
        bool,
        Query(
            description="False skips the model and uses the template straight away.",
            examples=[True],
        ),
    ] = True,
) -> Response:
    data, name, source, notes = service.letter_pdf(db, provider, job_id, use_model=use_model)
    return Response(
        data,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="{name}"',
            "X-Letter-Source": source,
            "X-Letter-Notes": "; ".join(notes)[:300].encode("ascii", "replace").decode(),
        },
    )


@router.get(
    "/jobs/{job_id}/interview-prep",
    operation_id="get_interview_prep",
    summary="Saved interview preparation for a job",
    description="Returns what was made earlier, or state 'missing'. Never calls the model.",
    response_model=InterviewPrepOut,
    responses=error_responses(401, 404, 422, 500),
)
def get_interview_prep(job_id: JobId, db: DbSession, provider: Provider) -> InterviewPrepOut:
    return service.get_interview_prep(db, provider, job_id)


@router.post(
    "/jobs/{job_id}/interview-prep",
    operation_id="make_interview_prep",
    summary="Prepare for the interview for a job",
    description=(
        "The local model writes the questions an interviewer is likely to ask, from the advert "
        "only. For each question your closest CV line is attached (found by code, copied "
        "verbatim; null when nothing comes close), and the requirements nothing backs are "
        "listed as gaps. The result is kept until the job, your CV or the model changes; it "
        "takes a minute or two. Needs local AI on."
    ),
    response_model=InterviewPrepOut,
    responses=error_responses(400, 401, 404, 422, 503, 500),
)
def make_interview_prep(
    job_id: JobId,
    db: DbSession,
    provider: Provider,
    force: Annotated[
        bool, Query(description="Make it again even if a current one is saved.", examples=[False])
    ] = False,
) -> InterviewPrepOut:
    result = service.interview_prep(db, provider, job_id, force=force)
    if result.state == "failed" and result.error and "not reachable" in result.error:
        raise ServiceUnavailableError(result.error)
    return result

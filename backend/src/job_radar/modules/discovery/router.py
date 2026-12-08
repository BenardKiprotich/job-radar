from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query, Response
from sqlalchemy.orm import Session

from job_radar.config.database import get_db
from job_radar.config.settings import Settings, get_settings
from job_radar.modules.discovery import service, suggestions
from job_radar.modules.discovery.schemas import (
    DiscoverIn,
    DiscoverOut,
    SuggestionIn,
    SuggestionList,
    SuggestionOut,
    SuggestionScanOut,
)
from job_radar.modules.employers.schemas import EmployerOut
from job_radar.shared.auth import require_api_key
from job_radar.shared.schemas import error_responses

router = APIRouter(prefix="/employers", tags=["Employers"])


@router.post(
    "/discover",
    operation_id="discover_employer",
    summary="Detect an employer's ATS from its careers URL",
    description=(
        "Looks for a known applicant-tracking-system board (Greenhouse, Lever, Ashby, Workable, "
        "SmartRecruiters, BambooHR, Workday, Taleo, Oracle Cloud) in the URL or in the page's "
        "links, then checks the identifier against the live source. Identifiers are only ever "
        "read from URLs, never guessed. Nothing is saved: create the employer with the result. "
        "Requires X-API-Key when auth is enabled."
    ),
    response_model=DiscoverOut,
    dependencies=[Depends(require_api_key)],
    responses=error_responses(400, 401, 422, 500),
)
def discover_employer(
    body: DiscoverIn,
    db: Annotated[Session, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> DiscoverOut:
    return service.discover(db, body.url, settings)


_AUTH = [Depends(require_api_key)]
_Db = Annotated[Session, Depends(get_db)]
_Settings = Annotated[Settings, Depends(get_settings)]
_Id = Annotated[int, Path(description="Suggestion id.", examples=[1])]


@router.get(
    "/suggestions",
    operation_id="list_employer_suggestions",
    summary="Your inbox of careers pages to look at",
    description="Newest first. `status` narrows to new, accepted or dismissed.",
    response_model=SuggestionList,
    dependencies=_AUTH,
    responses=error_responses(401, 422, 500),
)
def list_suggestions(
    db: _Db,
    status: Annotated[
        str | None,
        Query(
            pattern="^(new|accepted|dismissed)$", description="Only this status.", examples=["new"]
        ),
    ] = None,
) -> SuggestionList:
    return SuggestionList(items=suggestions.list_suggestions(db, status))


@router.post(
    "/suggestions",
    operation_id="add_employer_suggestion",
    summary="Add a careers page to the inbox",
    description=(
        "Checks the page the same way as discovery (a known job board in the URL or the page's "
        "links, verified against the live source) and keeps the result for later. Nothing is "
        "tracked until you accept it. Answers 409 if the page is already in the inbox."
    ),
    response_model=SuggestionOut,
    status_code=201,
    dependencies=_AUTH,
    responses=error_responses(400, 401, 409, 422, 500),
)
def add_suggestion(body: SuggestionIn, db: _Db, settings: _Settings) -> SuggestionOut:
    return suggestions.add(db, body, settings)


@router.post(
    "/suggestions/scan",
    operation_id="scan_employer_suggestions",
    summary="Look for new employers in live job adverts",
    description=(
        "Adds careers pages linked from live adverts that are not an employer you track "
        "(a job board link, or a host such as careers.<company>). Text rules only; nothing is "
        "fetched until you check a suggestion."
    ),
    response_model=SuggestionScanOut,
    dependencies=_AUTH,
    responses=error_responses(401, 500),
)
def scan_suggestions(db: _Db) -> SuggestionScanOut:
    return suggestions.scan_adverts(db)


@router.post(
    "/suggestions/{suggestion_id}/check",
    operation_id="recheck_employer_suggestion",
    summary="Check a suggested page again",
    description="Runs discovery again and stores what it finds.",
    response_model=SuggestionOut,
    dependencies=_AUTH,
    responses=error_responses(400, 401, 404, 422, 500),
)
def recheck_suggestion(suggestion_id: _Id, db: _Db, settings: _Settings) -> SuggestionOut:
    return suggestions.recheck(db, suggestion_id, settings)


@router.post(
    "/suggestions/{suggestion_id}/accept",
    operation_id="accept_employer_suggestion",
    summary="Start tracking a suggested employer",
    description=(
        "Creates the employer from what the page uses. Only works when a supported job board was "
        "found and read; otherwise answers 400 and you add the employer by hand with selectors. "
        "Answers 409 when the board is already tracked."
    ),
    response_model=EmployerOut,
    status_code=201,
    dependencies=_AUTH,
    responses=error_responses(400, 401, 404, 409, 422, 500),
)
def accept_suggestion(suggestion_id: _Id, db: _Db, settings: _Settings) -> EmployerOut:
    return suggestions.accept(db, suggestion_id, settings)


@router.post(
    "/suggestions/{suggestion_id}/dismiss",
    operation_id="dismiss_employer_suggestion",
    summary="Dismiss a suggestion",
    description="Keeps it, marked dismissed, so it is not suggested again.",
    response_model=SuggestionOut,
    dependencies=_AUTH,
    responses=error_responses(401, 404, 422, 500),
)
def dismiss_suggestion(suggestion_id: _Id, db: _Db) -> SuggestionOut:
    return suggestions.dismiss(db, suggestion_id)


@router.delete(
    "/suggestions/{suggestion_id}",
    operation_id="delete_employer_suggestion",
    summary="Remove a suggestion",
    description="Deletes it from the inbox.",
    status_code=204,
    dependencies=_AUTH,
    responses=error_responses(401, 404, 422, 500),
)
def delete_suggestion(suggestion_id: _Id, db: _Db) -> Response:
    suggestions.delete(db, suggestion_id)
    return Response(status_code=204)

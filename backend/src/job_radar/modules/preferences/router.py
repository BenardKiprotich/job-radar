from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from job_radar.config.database import get_db
from job_radar.modules.preferences import service
from job_radar.modules.preferences.schemas import (
    CvOut,
    CvUpdate,
    HuntProfileOut,
    HuntProfileUpdate,
    PreferencesOut,
    PreferencesUpdate,
)
from job_radar.shared.auth import require_api_key
from job_radar.shared.schemas import error_responses

router = APIRouter(prefix="/preferences", tags=["Admin"])

DbSession = Annotated[Session, Depends(get_db)]


@router.get(
    "",
    operation_id="get_preferences",
    summary="Read runtime preferences",
    description="Current values of the settings that can be changed without a restart (age limit "
    "for undated postings, scan freshness, role keywords) and how many open jobs the "
    "stale-posting rule currently hides.",
    response_model=PreferencesOut,
    responses=error_responses(500),
)
def get_preferences(db: DbSession) -> PreferencesOut:
    return service.get_preferences(db)


@router.put(
    "",
    operation_id="update_preferences",
    summary="Change runtime preferences",
    description=(
        "Partial update: send only the fields to change; a field set to null is reset to its "
        "default. `max_undated_age_days` (0 disables) drops postings with no closing date that "
        "are older than that; it takes effect immediately for what is shown and from the next "
        "run for ingestion. `scan_stale_after_hours` and `catch_up_on_start` drive the "
        "stale-scan warning and the optional startup scan. `role_keywords` replaces the words "
        "that mark a job as related to your role. Requires X-API-Key when auth is enabled."
    ),
    response_model=PreferencesOut,
    dependencies=[Depends(require_api_key)],
    responses=error_responses(401, 422, 500),
)
def update_preferences(body: PreferencesUpdate, db: DbSession) -> PreferencesOut:
    return service.update_preferences(db, body)


@router.get(
    "/cv",
    operation_id="get_cv",
    summary="Read the CV used for matching",
    description="The CV used to compare skills with postings: the one you saved, otherwise the "
    "default CV that ships with the app, and the skills of your hunt profile that it mentions.",
    response_model=CvOut,
    responses=error_responses(500),
)
def get_cv(db: DbSession) -> CvOut:
    return service.get_cv(db)


@router.put(
    "/cv",
    operation_id="update_cv",
    summary="Save, clear or reset your CV text",
    description="Stores your CV as plain text (up to 60,000 characters). An empty string turns "
    "CV matching off and `text: null` restores the default CV. It is only used locally, to show "
    "each job's CV match. Requires X-API-Key when auth is enabled.",
    response_model=CvOut,
    dependencies=[Depends(require_api_key)],
    responses=error_responses(401, 422, 500),
)
def update_cv(body: CvUpdate, db: DbSession) -> CvOut:
    return service.update_cv(db, body)


@router.get(
    "/hunt-profile",
    operation_id="get_hunt_profile",
    summary="Read the job-hunt profile",
    description="The TOML profile that defines your role groups, technologies and "
    "exclusions: your saved version, or the packaged default.",
    response_model=HuntProfileOut,
    responses=error_responses(500),
)
def get_hunt_profile(db: DbSession) -> HuntProfileOut:
    return service.get_hunt_profile(db)


@router.put(
    "/hunt-profile",
    operation_id="update_hunt_profile",
    summary="Save or reset the job-hunt profile",
    description="Validates the TOML (syntax and every regular expression) and stores it; the "
    "hunt page, skills summary and role scope use it immediately. Send `toml: null` to restore "
    "the packaged default. Requires X-API-Key when auth is enabled.",
    response_model=HuntProfileOut,
    dependencies=[Depends(require_api_key)],
    responses=error_responses(400, 401, 422, 500),
)
def update_hunt_profile(body: HuntProfileUpdate, db: DbSession) -> HuntProfileOut:
    return service.update_hunt_profile(db, body)

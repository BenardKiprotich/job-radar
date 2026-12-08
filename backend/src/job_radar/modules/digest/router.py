from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from job_radar.config.database import get_db
from job_radar.modules.digest import service
from job_radar.modules.digest.schemas import Digest, DigestSeen
from job_radar.shared import preferences as prefs
from job_radar.shared.auth import require_api_key
from job_radar.shared.schemas import error_responses

router = APIRouter(prefix="/digest", tags=["Digest"])

DbSession = Annotated[Session, Depends(get_db)]


@router.get(
    "",
    operation_id="get_digest",
    summary="What changed since your last visit",
    description=(
        "New open jobs since the last time you marked the digest seen (24 hours on the first "
        "visit), saved jobs closing within 7 days, follow-ups due, and tracked jobs that closed "
        "or expired. Reading it does not change anything; call `POST /digest/seen` to move the "
        "window forward."
    ),
    response_model=Digest,
    responses=error_responses(422, 500),
)
def get_digest(
    db: DbSession,
    since: Annotated[
        datetime | None,
        Query(
            description="Start the window here instead of at your last visit.",
            examples=["2026-10-10T00:00:00Z"],
        ),
    ] = None,
    stale_after_days: Annotated[
        int,
        Query(
            ge=1,
            le=365,
            description="Applications with no stage change for this many days count as waiting.",
            examples=[14],
        ),
    ] = 14,
) -> Digest:
    return service.build_digest(
        db, since=since, role_keywords=prefs.role_keywords(db), stale_after_days=stale_after_days
    )


@router.post(
    "/seen",
    operation_id="mark_digest_seen",
    summary="Mark the digest as seen",
    description="Records now as your last visit, so the next digest only shows newer changes. "
    "Requires X-API-Key when auth is enabled.",
    response_model=DigestSeen,
    dependencies=[Depends(require_api_key)],
    responses=error_responses(401, 500),
)
def mark_digest_seen(db: DbSession) -> DigestSeen:
    return service.mark_seen(db)

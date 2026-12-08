from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from job_radar.config.database import get_db
from job_radar.config.settings import Settings, get_settings
from job_radar.modules.system import service
from job_radar.modules.system.schemas import SystemHealth
from job_radar.shared.schemas import error_responses

router = APIRouter(prefix="/system", tags=["System"])


@router.get(
    "/health",
    operation_id="get_system_health",
    summary="System health",
    description=(
        "Checks every moving part: the API, the database and its migrations, how fresh the last "
        "scan is, the employer sources, the e-mail (SMTP) login, desktop pop-ups and disk space. "
        "The SMTP check really logs in to the mail server (no message is sent), so its result is "
        "cached for a minute; pass `refresh=true` to check again now."
    ),
    response_model=SystemHealth,
    responses=error_responses(422, 500),
)
def get_system_health(
    db: Annotated[Session, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)],
    refresh: Annotated[
        bool,
        Query(
            description="Re-check e-mail now instead of using the cached result.", examples=[False]
        ),
    ] = False,
) -> SystemHealth:
    return service.system_health(db, settings, refresh=refresh)

from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from job_radar.config.database import get_db
from job_radar.modules.health import service
from job_radar.modules.health.schemas import HealthOut, ReadinessOut
from job_radar.shared.schemas import error_responses

# Mounted outside /api/v1 (see main.py).
router = APIRouter(tags=["Health"])


@router.get(
    "/health",
    operation_id="health_check",
    summary="Liveness probe",
    description="Returns 200 as long as the process is running. Does not touch the database.",
    response_model=HealthOut,
    responses=error_responses(500),
)
def health_check() -> HealthOut:
    return HealthOut(status="ok")


@router.get(
    "/health/ready",
    operation_id="readiness_check",
    summary="Readiness probe",
    description="Returns 200 when the database is reachable, otherwise 503.",
    response_model=ReadinessOut,
    responses=error_responses(500, 503),
)
def readiness_check(db: Annotated[Session, Depends(get_db)]) -> ReadinessOut:
    return service.check_readiness(db)

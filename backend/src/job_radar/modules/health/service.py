import logging

from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from job_radar.modules.health import repository
from job_radar.modules.health.schemas import ReadinessOut
from job_radar.shared.exceptions import ServiceUnavailableError

logger = logging.getLogger(__name__)


def check_readiness(db: Session) -> ReadinessOut:
    try:
        repository.ping(db)
    except SQLAlchemyError as exc:
        logger.warning("readiness_check_failed", extra={"error": str(exc)})
        raise ServiceUnavailableError("Database is not reachable.") from exc
    return ReadinessOut(status="ready", database="ok")

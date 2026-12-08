from typing import Annotated

from fastapi import APIRouter, Depends, Response
from sqlalchemy.orm import Session

from job_radar.config.database import get_db
from job_radar.config.settings import Settings, get_settings
from job_radar.modules.notifications import service
from job_radar.modules.notifications.schemas import (
    BestMatchesOut,
    MarkReadIn,
    NotificationList,
    TestNotificationOut,
)
from job_radar.shared.auth import require_api_key
from job_radar.shared.schemas import error_responses

router = APIRouter(prefix="/notifications", tags=["Notifications"])


@router.get(
    "",
    operation_id="list_notifications",
    summary="List in-app notifications",
    description="The notifications shown under the bell: new matches, broken sources and "
    "tests, newest first (at most 50), with the unread count.",
    response_model=NotificationList,
    responses=error_responses(500),
)
def list_notifications(db: Annotated[Session, Depends(get_db)]) -> NotificationList:
    return service.list_notifications(db)


@router.post(
    "/read",
    operation_id="mark_notifications_read",
    summary="Mark notifications read",
    description="Marks the given notifications (or all of them when `ids` is omitted) as read. "
    "Requires X-API-Key when auth is enabled.",
    response_model=NotificationList,
    dependencies=[Depends(require_api_key)],
    responses=error_responses(401, 422, 500),
)
def mark_notifications_read(
    body: MarkReadIn, db: Annotated[Session, Depends(get_db)]
) -> NotificationList:
    return service.mark_read(db, body.ids)


@router.delete(
    "",
    operation_id="clear_notifications",
    summary="Clear all notifications",
    description="Deletes every in-app notification. Requires X-API-Key when auth is enabled.",
    status_code=204,
    response_class=Response,
    dependencies=[Depends(require_api_key)],
    responses=error_responses(401, 500),
)
def clear_notifications(db: Annotated[Session, Depends(get_db)]) -> Response:
    service.clear_notifications(db)
    return Response(status_code=204)


@router.post(
    "/test",
    operation_id="send_test_notification",
    summary="Send a test notification",
    description=(
        "Adds a test notification to the bell and sends it on every enabled extra channel "
        "(system pop-up and/or e-mail) so you can check the setup. Requires X-API-Key when "
        "auth is enabled."
    ),
    response_model=TestNotificationOut,
    dependencies=[Depends(require_api_key)],
    responses=error_responses(401, 500),
)
def send_test_notification(
    db: Annotated[Session, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> TestNotificationOut:
    return service.send_test(db, settings)


@router.post(
    "/best-matches",
    operation_id="send_best_matches",
    summary="Send me my current best matches",
    description=(
        "Sends the top jobs right now (up to 5, best fit first) to the bell and every enabled "
        "channel, whether or not they are new: jobs inside your criteria that you have not "
        "decided on and that score at least your alert threshold (any score when alerts are "
        "off). Handy for checking the whole alert path. Requires X-API-Key when auth is enabled."
    ),
    response_model=BestMatchesOut,
    dependencies=[Depends(require_api_key)],
    responses=error_responses(401, 500),
)
def send_best_matches(
    db: Annotated[Session, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> BestMatchesOut:
    return service.send_best_matches(db, settings)

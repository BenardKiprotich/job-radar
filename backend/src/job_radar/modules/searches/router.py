from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query, Response
from sqlalchemy.orm import Session

from job_radar.config.database import get_db
from job_radar.modules.searches import service
from job_radar.modules.searches.schemas import (
    SavedSearchIn,
    SavedSearchList,
    SavedSearchOut,
    SearchPage,
)
from job_radar.shared.auth import require_api_key
from job_radar.shared.schemas import error_responses

router = APIRouter(prefix="/saved-searches", tags=["Saved searches"])

DbSession = Annotated[Session, Depends(get_db)]


@router.get(
    "",
    operation_id="list_saved_searches",
    summary="List saved searches",
    description="Named filter sets for the Jobs and My hunt pages, newest first.",
    response_model=SavedSearchList,
    responses=error_responses(422, 500),
)
def list_saved_searches(
    db: DbSession,
    page: Annotated[
        SearchPage | None, Query(description="Only searches of this page.", examples=["jobs"])
    ] = None,
) -> SavedSearchList:
    return service.list_searches(db, page)


@router.put(
    "",
    operation_id="save_search",
    summary="Save a search",
    description=(
        "Stores a named filter set. Saving an existing name for the same page replaces its "
        "filters. Requires X-API-Key when auth is enabled."
    ),
    response_model=SavedSearchOut,
    dependencies=[Depends(require_api_key)],
    responses=error_responses(401, 422, 500),
)
def save_search(body: SavedSearchIn, db: DbSession) -> SavedSearchOut:
    return service.save_search(db, body)


@router.delete(
    "/{search_id}",
    operation_id="delete_saved_search",
    summary="Delete a saved search",
    description="Removes a saved search. Requires X-API-Key when auth is enabled.",
    status_code=204,
    response_class=Response,
    dependencies=[Depends(require_api_key)],
    responses=error_responses(401, 404, 422, 500),
)
def delete_saved_search(
    search_id: Annotated[int, Path(description="Saved search id.", examples=[3])], db: DbSession
) -> Response:
    service.delete_search(db, search_id)
    return Response(status_code=204)

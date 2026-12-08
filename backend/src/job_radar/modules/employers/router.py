from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query, Response
from sqlalchemy.orm import Session

from job_radar.config.database import get_db
from job_radar.modules.employers import service
from job_radar.modules.employers.models import AtsType
from job_radar.modules.employers.schemas import EmployerCreate, EmployerOut, EmployerUpdate
from job_radar.shared.auth import require_api_key
from job_radar.shared.pagination import PageParams, page_params
from job_radar.shared.schemas import Page, error_responses

router = APIRouter(prefix="/employers", tags=["Employers"])

DbSession = Annotated[Session, Depends(get_db)]
EmployerId = Annotated[int, Path(description="Employer id.", examples=[1])]


@router.get(
    "",
    operation_id="list_employers",
    summary="List employers",
    description="Paginated list of tracked employers: Kenyan employers first, then by name.",
    response_model=Page[EmployerOut],
    responses=error_responses(422, 500),
)
def list_employers(
    db: DbSession,
    params: Annotated[PageParams, Depends(page_params)],
    is_active: Annotated[
        bool | None, Query(description="Only employers with this active flag.", examples=[True])
    ] = None,
    ats_type: Annotated[
        AtsType | None, Query(description="Only employers using this ATS.", examples=["greenhouse"])
    ] = None,
    with_jobs: Annotated[
        bool,
        Query(
            description="Only employers that currently have at least one open job.", examples=[True]
        ),
    ] = False,
    q: Annotated[
        str | None,
        Query(
            min_length=1,
            max_length=200,
            description="Case-insensitive search in name, slug, careers URL and country.",
            examples=["safaricom"],
        ),
    ] = None,
) -> Page[EmployerOut]:
    return service.list_employers(
        db,
        is_active=is_active,
        ats_type=ats_type,
        limit=params.limit,
        offset=params.offset,
        with_jobs=with_jobs,
        q=q,
    )


@router.post(
    "",
    operation_id="create_employer",
    summary="Create an employer",
    description="Registers an employer to be scraped. Requires X-API-Key when auth is enabled.",
    response_model=EmployerOut,
    status_code=201,
    dependencies=[Depends(require_api_key)],
    responses=error_responses(400, 401, 409, 422, 500),
)
def create_employer(body: EmployerCreate, db: DbSession) -> EmployerOut:
    return service.create_employer(db, body)


@router.get(
    "/{employer_id}",
    operation_id="get_employer",
    summary="Get an employer",
    description="Returns one employer by id.",
    response_model=EmployerOut,
    responses=error_responses(404, 422, 500),
)
def get_employer(employer_id: EmployerId, db: DbSession) -> EmployerOut:
    return service.get_employer(db, employer_id)


@router.patch(
    "/{employer_id}",
    operation_id="update_employer",
    summary="Update an employer",
    description="Partially updates an employer; only the fields sent are changed. "
    "Requires X-API-Key when auth is enabled.",
    response_model=EmployerOut,
    dependencies=[Depends(require_api_key)],
    responses=error_responses(400, 401, 404, 409, 422, 500),
)
def update_employer(employer_id: EmployerId, body: EmployerUpdate, db: DbSession) -> EmployerOut:
    return service.update_employer(db, employer_id, body)


@router.delete(
    "/{employer_id}",
    operation_id="delete_employer",
    summary="Delete an employer",
    description="Deletes the employer **and all of its jobs** (cascade). "
    "Prefer PATCH is_active=false to merely stop scraping. Requires X-API-Key when auth is enabled.",
    status_code=204,
    response_class=Response,
    dependencies=[Depends(require_api_key)],
    responses=error_responses(401, 404, 422, 500),
)
def delete_employer(employer_id: EmployerId, db: DbSession) -> Response:
    service.delete_employer(db, employer_id)
    return Response(status_code=204)

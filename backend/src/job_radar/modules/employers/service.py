"""Employer business logic."""

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from job_radar.modules.employers import repository
from job_radar.modules.employers.models import AtsType, Employer
from job_radar.modules.employers.schemas import EmployerCreate, EmployerOut, EmployerUpdate
from job_radar.shared.exceptions import BadRequestError, ConflictError, NotFoundError
from job_radar.shared.schemas import Page


def _check_consistency(ats_type: AtsType, ats_identifier: str | None) -> None:
    if ats_type is not AtsType.generic_html and not ats_identifier:
        raise BadRequestError(f"ats_identifier is required when ats_type is '{ats_type.value}'.")


def _get_or_404(db: Session, employer_id: int) -> Employer:
    employer = repository.get(db, employer_id)
    if employer is None:
        raise NotFoundError(f"Employer {employer_id} not found")
    return employer


def get_entity(db: Session, employer_id: int) -> Employer:
    """For other modules (e.g. ingestion) that need the ORM object."""
    return _get_or_404(db, employer_id)


def list_employers(
    db: Session,
    *,
    is_active: bool | None,
    ats_type: AtsType | None,
    limit: int,
    offset: int,
    with_jobs: bool = False,
    q: str | None = None,
) -> Page[EmployerOut]:
    rows, total = repository.list_page(
        db,
        is_active=is_active,
        ats_type=ats_type,
        limit=limit,
        offset=offset,
        with_jobs=with_jobs,
        q=q,
    )
    return Page(
        items=[EmployerOut.model_validate(r) for r in rows], total=total, limit=limit, offset=offset
    )


def get_employer(db: Session, employer_id: int) -> EmployerOut:
    return EmployerOut.model_validate(_get_or_404(db, employer_id))


def create_employer(db: Session, data: EmployerCreate) -> EmployerOut:
    _check_consistency(data.ats_type, data.ats_identifier)
    if repository.get_by_slug(db, data.slug):
        raise ConflictError(f"Employer with slug '{data.slug}' already exists")
    employer = Employer(**data.model_dump())
    repository.add(db, employer)
    try:
        db.commit()
    except IntegrityError as exc:  # lost a race with a concurrent insert
        db.rollback()
        raise ConflictError(f"Employer with slug '{data.slug}' already exists") from exc
    return EmployerOut.model_validate(employer)


def update_employer(db: Session, employer_id: int, data: EmployerUpdate) -> EmployerOut:
    employer = _get_or_404(db, employer_id)
    # exclude_unset: distinguishes "field not sent" from "field explicitly set to null".
    changes = data.model_dump(exclude_unset=True)
    for non_nullable in ("name", "slug", "careers_url", "ats_type", "is_active"):
        if non_nullable in changes and changes[non_nullable] is None:
            raise BadRequestError(f"'{non_nullable}' cannot be null.")
    new_slug = changes.get("slug")
    if new_slug and new_slug != employer.slug and repository.get_by_slug(db, new_slug):
        raise ConflictError(f"Employer with slug '{new_slug}' already exists")
    for field, value in changes.items():
        setattr(employer, field, value)
    _check_consistency(employer.ats_type, employer.ats_identifier)
    db.commit()
    return EmployerOut.model_validate(employer)


def delete_employer(db: Session, employer_id: int) -> None:
    employer = _get_or_404(db, employer_id)
    repository.delete(db, employer)  # jobs are removed by ON DELETE CASCADE
    db.commit()


def employers_for_ingestion(db: Session, slug: str | None = None) -> list[Employer]:
    """All active employers, or exactly the one with `slug` (even if inactive)."""
    if slug is None:
        return repository.list_active(db)
    employer = repository.get_by_slug(db, slug)
    if employer is None:
        raise NotFoundError(f"Employer '{slug}' not found")
    return [employer]


def find_by_source(db: Session, ats_type: AtsType, ats_identifier: str) -> Employer | None:
    """The employer that already reads this ATS board, if any."""
    return repository.find_by_source(db, ats_type, ats_identifier)


def count_employers(db: Session) -> int:
    return repository.count_all(db)


def delete_all_employers(db: Session) -> int:
    return repository.delete_all(db)

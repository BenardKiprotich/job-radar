import logging

from sqlalchemy import select
from sqlalchemy.orm import Session

from job_radar.modules.searches.models import SavedSearch
from job_radar.modules.searches.schemas import (
    SavedSearchIn,
    SavedSearchList,
    SavedSearchOut,
    SearchPage,
)
from job_radar.shared.exceptions import NotFoundError

logger = logging.getLogger(__name__)


def list_searches(db: Session, page: SearchPage | None) -> SavedSearchList:
    stmt = select(SavedSearch).order_by(SavedSearch.created_at.desc(), SavedSearch.id.desc())
    if page is not None:
        stmt = stmt.where(SavedSearch.page == page)
    return SavedSearchList(items=[SavedSearchOut.model_validate(r) for r in db.scalars(stmt)])


def save_search(db: Session, data: SavedSearchIn) -> SavedSearchOut:
    """Creates the search, or replaces the params of the one with the same page and name."""
    row = db.scalars(
        select(SavedSearch).where(SavedSearch.page == data.page, SavedSearch.name == data.name)
    ).first()
    if row is None:
        row = SavedSearch(page=data.page, name=data.name, params=data.params)
        db.add(row)
    else:
        row.params = data.params
    db.commit()
    db.refresh(row)
    return SavedSearchOut.model_validate(row)


def delete_search(db: Session, search_id: int) -> None:
    row = db.get(SavedSearch, search_id)
    if row is None:
        raise NotFoundError(f"Saved search {search_id} not found")
    db.delete(row)
    db.commit()

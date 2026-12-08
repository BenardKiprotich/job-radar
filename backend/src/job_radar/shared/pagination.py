"""limit/offset pagination helpers."""

from dataclasses import dataclass
from typing import Annotated

from fastapi import Query

MAX_LIMIT = 100
DEFAULT_LIMIT = 20


@dataclass(frozen=True)
class PageParams:
    limit: int
    offset: int


def page_params(
    limit: Annotated[
        int,
        Query(ge=1, le=MAX_LIMIT, description="Maximum number of items to return.", examples=[20]),
    ] = DEFAULT_LIMIT,
    offset: Annotated[int, Query(ge=0, description="Number of items to skip.", examples=[0])] = 0,
) -> PageParams:
    """FastAPI dependency: `params: PageParams = Depends(page_params)`."""
    return PageParams(limit=limit, offset=offset)

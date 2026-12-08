from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

from job_radar.shared.schemas import ApiModel

SearchPage = Literal["jobs", "hunt"]


class SavedSearchIn(BaseModel):
    page: SearchPage = Field(description="Which page the filters belong to.", examples=["jobs"])
    name: str = Field(
        min_length=1,
        max_length=100,
        description="Name, unique per page. Saving an existing name replaces it.",
        examples=["Nairobi Java roles"],
    )
    params: dict[str, Any] = Field(
        description="The page's filters, stored as given and handed back unchanged.",
        examples=[{"q": "java", "region": "kenya"}],
    )


class SavedSearchOut(ApiModel):
    id: int = Field(description="Saved search id.", examples=[3])
    page: SearchPage = Field(description="Page it belongs to.", examples=["jobs"])
    name: str = Field(description="Name.", examples=["Nairobi Java roles"])
    params: dict[str, Any] = Field(
        description="The filters.", examples=[{"q": "java", "region": "kenya"}]
    )
    created_at: datetime = Field(description="When saved (UTC).", examples=["2026-10-12T09:00:00Z"])


class SavedSearchList(BaseModel):
    items: list[SavedSearchOut] = Field(description="Saved searches, newest first.")

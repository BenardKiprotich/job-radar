from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field

from job_radar.modules.employers.models import AtsType
from job_radar.shared.schemas import ApiModel


class DiscoverIn(BaseModel):
    url: str = Field(
        min_length=8,
        max_length=2000,
        description="An employer's careers page or a direct ATS board URL.",
        examples=["https://careers.safaricom.co.ke/"],
    )


class DiscoverOut(ApiModel):
    url: str = Field(
        description="The URL that was examined.", examples=["https://acme.co.ke/careers"]
    )
    detected: bool = Field(
        description="True when a supported ATS was found in the URL or the page.", examples=[True]
    )
    ats_type: AtsType | None = Field(description="Detected adapter.", examples=["greenhouse"])
    ats_identifier: str | None = Field(
        description="Identifier read from the matched URL (never guessed).", examples=["acme"]
    )
    matched_url: str | None = Field(
        description="The URL the detection is based on.",
        examples=["https://boards.greenhouse.io/acme"],
    )
    selector_config: dict[str, Any] | None = Field(
        description="Suggested adapter options, if any.", examples=[None]
    )
    suggested_name: str = Field(description="Suggested display name.", examples=["Acme"])
    suggested_slug: str = Field(description="Suggested slug.", examples=["acme"])
    verified: bool = Field(
        description="True when the live source answered and returned a job list.", examples=[True]
    )
    jobs_found: int | None = Field(
        description="Jobs the live source returned (null if it could not be read).", examples=[14]
    )
    sample_titles: list[str] = Field(description="Up to 5 titles from the live source.")
    already_tracked_as: str | None = Field(
        description="Slug of an existing employer that already uses this source.", examples=[None]
    )
    notes: list[str] = Field(description="What happened, in plain words.")


class SuggestionIn(BaseModel):
    careers_url: str = Field(
        min_length=8,
        max_length=2000,
        description="The employer's careers page or a direct ATS board URL.",
        examples=["https://careers.finserve.africa/"],
    )
    name: str | None = Field(
        default=None,
        max_length=200,
        description="What to call the employer (default: guessed from the page).",
        examples=["Finserve Africa"],
    )
    note: str | None = Field(
        default=None,
        max_length=2000,
        description="Why you want to track it.",
        examples=["Payments, Nairobi; posts Java roles"],
    )


class SuggestionOut(ApiModel):
    id: int = Field(description="Suggestion id.", examples=[1])
    careers_url: str = Field(
        description="The page to look at.", examples=["https://careers.finserve.africa/"]
    )
    name: str | None = Field(description="Name you gave it, if any.", examples=["Finserve Africa"])
    note: str | None = Field(description="Your note.", examples=["Payments, Nairobi"])
    source: str = Field(
        description="'manual' = you added it; 'advert' = a link found in a live job advert.",
        examples=["manual"],
    )
    status: str = Field(
        description="'new' = waiting; 'accepted' = an employer was created; 'dismissed'.",
        examples=["new"],
    )
    discovery: DiscoverOut | None = Field(
        description="What checking the page found (null until it has been checked).",
        examples=[None],
    )
    employer_id: int | None = Field(
        description="The employer created when you accepted it.", examples=[None]
    )
    created_at: datetime = Field(
        description="When it was added (UTC).", examples=["2026-11-07T20:00:00Z"]
    )


class SuggestionScanOut(ApiModel):
    added: int = Field(description="New suggestions found in live job adverts.", examples=[2])
    examined_hosts: int = Field(
        description="Hosts linked from adverts that are not an employer you track.", examples=[4]
    )


class SuggestionList(ApiModel):
    items: list[SuggestionOut] = Field(description="Suggestions, newest first.")

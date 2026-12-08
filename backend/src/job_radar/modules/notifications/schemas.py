from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

from job_radar.shared.schemas import ApiModel


class ChannelResult(ApiModel):
    channel: Literal["app", "desktop", "email"] = Field(
        description="Where it was sent.", examples=["desktop"]
    )
    ok: bool = Field(description="True when the message was handed over.", examples=[True])
    detail: str = Field(description="What happened (or why not).", examples=["sent"])


class TestNotificationOut(BaseModel):
    results: list[ChannelResult] = Field(
        description="One entry per enabled channel; empty when none is enabled."
    )


class NotificationOut(ApiModel):
    id: int = Field(description="Notification id.", examples=[12])
    kind: Literal["matches", "source", "test", "info"] = Field(
        description="What it is about: new matches, a broken source, a test, or general info.",
        examples=["matches"],
    )
    title: str = Field(description="Headline.", examples=["Job Radar: 2 new matches"])
    body: str = Field(
        description="Details, one item per line.", examples=["82 · Java Developer — KCB"]
    )
    link: str | None = Field(description="App page to open for it.", examples=["/hunt"])
    created_at: datetime = Field(
        description="When it was created (UTC).", examples=["2026-10-13T09:00:00Z"]
    )
    read: bool = Field(description="True once you opened or marked it read.", examples=[False])


class NotificationList(BaseModel):
    unread: int = Field(description="How many are unread.", examples=[3])
    items: list[NotificationOut] = Field(description="Newest first (at most 50).")


class MarkReadIn(BaseModel):
    ids: list[int] | None = Field(
        default=None,
        description="Notifications to mark read; omit to mark every one read.",
        examples=[[12, 13]],
    )


class BestMatch(ApiModel):
    job_id: int = Field(description="Job id.", examples=[101])
    title: str = Field(description="Job title.", examples=["Senior Java Developer"])
    employer_name: str = Field(description="Employer name.", examples=["Safaricom"])
    score: int = Field(description="My hunt fit score (0-100).", examples=[82])


class BestMatchesOut(BaseModel):
    matches: list[BestMatch] = Field(
        description="The jobs that were sent (empty when nothing qualifies)."
    )
    results: list[ChannelResult] = Field(
        description="One entry per channel used; empty when there was nothing to send."
    )

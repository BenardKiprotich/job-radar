"""Greenhouse job board API: https://boards-api.greenhouse.io/v1/boards/{token}/jobs"""

import html
from typing import Any

from job_radar.modules.employers.models import Employer
from job_radar.modules.sources.base import (
    RawJob,
    SourceError,
    html_to_text,
    looks_remote,
    parse_datetime,
    require_identifier,
)
from job_radar.modules.sources.http import HttpFetcher


class GreenhouseSource:
    def __init__(self, fetcher: HttpFetcher) -> None:
        self._fetcher = fetcher

    async def fetch(self, employer: Employer) -> list[RawJob]:
        token = require_identifier(employer)
        data: Any = await self._fetcher.get_json(
            f"https://boards-api.greenhouse.io/v1/boards/{token}/jobs", params={"content": "true"}
        )
        if not isinstance(data, dict) or not isinstance(data.get("jobs"), list):
            raise SourceError("Unexpected Greenhouse response shape (no 'jobs' list)")
        jobs: list[RawJob] = []
        for item in data["jobs"]:
            location = (item.get("location") or {}).get("name")
            departments = item.get("departments") or []
            jobs.append(
                RawJob(
                    external_id=str(item["id"]),
                    title=item["title"],
                    url=item["absolute_url"],
                    location=location,
                    is_remote=looks_remote(location),
                    department=departments[0]["name"] if departments else None,
                    # Greenhouse returns the description as HTML-escaped HTML.
                    description_text=html_to_text(html.unescape(item.get("content") or "")),
                    posted_at=parse_datetime(item.get("first_published")),
                    expires_at=parse_datetime(item.get("application_deadline")),
                )
            )
        return jobs

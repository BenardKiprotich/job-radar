"""Workable widget API: https://apply.workable.com/api/v1/widget/accounts/{subdomain}"""

import html
from typing import Any

from job_radar.modules.employers.models import Employer
from job_radar.modules.sources.base import (
    RawJob,
    SourceError,
    html_to_text,
    parse_datetime,
    require_identifier,
)
from job_radar.modules.sources.http import HttpFetcher


class WorkableSource:
    def __init__(self, fetcher: HttpFetcher) -> None:
        self._fetcher = fetcher

    async def fetch(self, employer: Employer) -> list[RawJob]:
        account = require_identifier(employer)
        data: Any = await self._fetcher.get_json(
            f"https://apply.workable.com/api/v1/widget/accounts/{account}",
            params={"details": "true"},
        )
        if not isinstance(data, dict) or not isinstance(data.get("jobs"), list):
            raise SourceError("Unexpected Workable response shape (no 'jobs' list)")
        jobs: list[RawJob] = []
        for item in data["jobs"]:
            place = ", ".join(
                p for p in (item.get("city"), item.get("state"), item.get("country")) if p
            )
            jobs.append(
                RawJob(
                    external_id=item["shortcode"],
                    title=item["title"],
                    url=item.get("url") or item["application_url"],
                    location=place or None,
                    is_remote=bool(item.get("telecommuting")),
                    department=item.get("department"),
                    employment_type=item.get("employment_type"),
                    description_text=html_to_text(html.unescape(item.get("description") or "")),
                    posted_at=parse_datetime(item.get("published_on")),
                )
            )
        return jobs

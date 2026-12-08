"""Ashby public job board API: https://api.ashbyhq.com/posting-api/job-board/{name}"""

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


class AshbySource:
    def __init__(self, fetcher: HttpFetcher) -> None:
        self._fetcher = fetcher

    async def fetch(self, employer: Employer) -> list[RawJob]:
        board = require_identifier(employer)
        data: Any = await self._fetcher.get_json(
            f"https://api.ashbyhq.com/posting-api/job-board/{board}",
            params={"includeCompensation": "true"},
        )
        if not isinstance(data, dict) or not isinstance(data.get("jobs"), list):
            raise SourceError("Unexpected Ashby response shape (no 'jobs' list)")
        jobs: list[RawJob] = []
        for item in data["jobs"]:
            if item.get("isListed") is False:
                continue
            location = item.get("location")
            compensation = item.get("compensation") or {}
            jobs.append(
                RawJob(
                    external_id=item["id"],
                    title=item["title"],
                    url=item["jobUrl"],
                    location=location,
                    is_remote=bool(item.get("isRemote")) or looks_remote(location),
                    department=item.get("department") or item.get("team"),
                    employment_type=item.get("employmentType"),
                    description_text=item.get("descriptionPlain")
                    or html_to_text(item.get("descriptionHtml") or ""),
                    posted_at=parse_datetime(item.get("publishedAt")),
                    salary_text=compensation.get("compensationTierSummary"),
                )
            )
        return jobs

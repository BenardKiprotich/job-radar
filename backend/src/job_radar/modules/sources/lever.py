"""Lever postings API: https://api.lever.co/v0/postings/{company}?mode=json"""

from datetime import UTC, datetime
from typing import Any

from job_radar.modules.employers.models import Employer
from job_radar.modules.sources.base import (
    RawJob,
    SourceError,
    html_to_text,
    looks_remote,
    require_identifier,
)
from job_radar.modules.sources.http import HttpFetcher


def _salary(item: dict[str, Any]) -> str | None:
    rng = item.get("salaryRange")
    if not rng or rng.get("min") is None or rng.get("max") is None:
        return None
    return f"{rng['min']}-{rng['max']} {rng.get('currency', '')} {rng.get('interval', '')}".strip()


class LeverSource:
    def __init__(self, fetcher: HttpFetcher) -> None:
        self._fetcher = fetcher

    async def fetch(self, employer: Employer) -> list[RawJob]:
        company = require_identifier(employer)
        data: Any = await self._fetcher.get_json(
            f"https://api.lever.co/v0/postings/{company}", params={"mode": "json"}
        )
        if not isinstance(data, list):
            raise SourceError("Unexpected Lever response shape (expected a list)")
        jobs: list[RawJob] = []
        for item in data:
            categories = item.get("categories") or {}
            location = categories.get("location")
            # Requirements/benefits live in "lists"; include them so skill stats see them.
            parts = [item.get("descriptionPlain") or html_to_text(item.get("description") or "")]
            for block in item.get("lists") or []:
                parts.append(f"{block.get('text', '')}\n{html_to_text(block.get('content') or '')}")
            parts.append(item.get("additionalPlain") or "")
            created = item.get("createdAt")
            jobs.append(
                RawJob(
                    external_id=item["id"],
                    title=item["text"],
                    url=item["hostedUrl"],
                    location=location,
                    is_remote=item.get("workplaceType") == "remote" or looks_remote(location),
                    department=categories.get("department") or categories.get("team"),
                    employment_type=categories.get("commitment"),
                    description_text="\n\n".join(p.strip() for p in parts if p and p.strip()),
                    posted_at=datetime.fromtimestamp(created / 1000, UTC) if created else None,
                    salary_text=_salary(item),
                )
            )
        return jobs

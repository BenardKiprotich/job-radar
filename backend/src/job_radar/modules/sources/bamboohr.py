"""BambooHR career pages, via the JSON the page itself loads.

`ats_identifier` is the BambooHR subdomain: https://<subdomain>.bamboohr.com/careers
(e.g. "cellulant", "africastalking").

List: GET /careers/list. Detail: GET /careers/<id>/detail (description, posted date and the
country, which the list omits). BambooHR publishes no application deadline. A board with no
openings legitimately returns an empty list.
"""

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

MAX_DETAILS = 100
_REMOTE = "1"  # locationType: 0 in-office, 1 remote, 2 hybrid


class BambooHrSource:
    def __init__(self, fetcher: HttpFetcher) -> None:
        self._fetcher = fetcher

    async def fetch(self, employer: Employer) -> list[RawJob]:
        subdomain = require_identifier(employer)
        if "." in subdomain or "/" in subdomain:
            raise SourceError("ats_identifier for bamboohr must be the bare subdomain, e.g. 'acme'")
        base = f"https://{subdomain}.bamboohr.com/careers"
        data: Any = await self._fetcher.get_json(f"{base}/list")
        if not isinstance(data, dict) or not isinstance(data.get("result"), list):
            raise SourceError("Unexpected BambooHR response shape (no 'result' list)")

        jobs: list[RawJob] = []
        for index, item in enumerate(data["result"]):
            detail: dict[str, Any] = {}
            if index < MAX_DETAILS:
                try:
                    fetched: Any = await self._fetcher.get_json(f"{base}/{item['id']}/detail")
                    detail = ((fetched or {}).get("result") or {}).get("jobOpening") or {}
                except (SourceError, AttributeError):
                    detail = {}  # keep the job from the list
            jobs.append(self._job(base, item, detail))
        return jobs

    @staticmethod
    def _job(base: str, item: dict[str, Any], detail: dict[str, Any]) -> RawJob:
        location = detail.get("location") or item.get("location") or {}
        parts = [location.get("city"), location.get("addressCountry")]
        place = ", ".join(p for p in parts if p)
        job_id = str(item["id"])
        return RawJob(
            external_id=job_id,
            title=item["jobOpeningName"].strip(),
            url=detail.get("jobOpeningShareUrl") or f"{base}/{job_id}",
            location=place or None,
            is_remote=bool(item.get("isRemote")) or str(item.get("locationType")) == _REMOTE,
            department=item.get("departmentLabel") or None,
            # e.g. "Full-Time Employee (FTE)- Hybrid": employment type and arrangement together
            employment_type=item.get("employmentStatusLabel") or item.get("employmentType") or None,
            description_text=html_to_text(detail.get("description") or ""),
            posted_at=parse_datetime(detail.get("datePosted")),
        )

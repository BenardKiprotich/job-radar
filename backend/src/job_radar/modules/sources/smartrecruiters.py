"""SmartRecruiters public posting API: https://api.smartrecruiters.com/v1/companies/{id}/postings

`ats_identifier` is the SmartRecruiters company identifier (e.g. "StandardBankGroup").
Only postings published on the public site (`destination=PUBLIC`) are read.

Optional `selector_config`:
    {"country": "ke",          # server-side filters: country / region / city / q (keyword)
     "job_url_template": "https://example.com/careers/job-detail?jobID={id}"}  # employer's own
                                                                                # job page

The list endpoint has no description, so one detail request per posting supplies the job
description, qualifications and employment type (capped at MAX_DETAILS; jobs beyond the cap
keep an empty description). SmartRecruiters publishes no application deadline.
"""

from collections.abc import Callable
from datetime import datetime
from typing import Any

from job_radar.modules.employers.models import Employer
from job_radar.modules.jobs.models import is_stale_undated
from job_radar.modules.sources.base import (
    RawJob,
    SourceError,
    html_to_text,
    parse_datetime,
    require_identifier,
)
from job_radar.modules.sources.http import HttpFetcher
from job_radar.shared.utils import utcnow

PAGE_SIZE = 100
MAX_PAGES = 50  # safety net against a misbehaving API
MAX_DETAILS = 60
_FILTERS = ("country", "region", "city", "q")
_SECTIONS = ("jobDescription", "qualifications", "additionalInformation")  # not company boilerplate


class SmartRecruitersSource:
    def __init__(
        self,
        fetcher: HttpFetcher,
        max_undated_age_days: int = 0,
        clock: Callable[[], datetime] = utcnow,
    ) -> None:
        self._fetcher = fetcher
        self._max_undated_age_days = max_undated_age_days
        self._clock = clock

    async def fetch(self, employer: Employer) -> list[RawJob]:
        company = require_identifier(employer)
        config: dict[str, Any] = employer.selector_config or {}
        filters = {k: str(config[k]) for k in _FILTERS if config.get(k)}
        base = f"https://api.smartrecruiters.com/v1/companies/{company}/postings"

        postings: list[dict[str, Any]] = []
        offset = 0
        for _ in range(MAX_PAGES):
            data: Any = await self._fetcher.get_json(
                base,
                params={"limit": PAGE_SIZE, "offset": offset, "destination": "PUBLIC", **filters},
            )
            if not isinstance(data, dict) or not isinstance(data.get("content"), list):
                raise SourceError("Unexpected SmartRecruiters response shape (no 'content' list)")
            postings.extend(data["content"])
            offset += PAGE_SIZE
            if offset >= int(data.get("totalFound", 0)) or not data["content"]:
                break

        if self._max_undated_age_days > 0:
            # SmartRecruiters publishes no deadline, so every posting is "undated": anything
            # released longer ago than the limit is dropped without fetching its details.
            now = self._clock()
            postings = [
                p
                for p in postings
                if not is_stale_undated(
                    None, parse_datetime(p.get("releasedDate")), now, self._max_undated_age_days
                )
            ]

        template = config.get("job_url_template")
        jobs: list[RawJob] = []
        for index, item in enumerate(postings):
            detail: dict[str, Any] = {}
            if index < MAX_DETAILS:
                try:
                    fetched: Any = await self._fetcher.get_json(f"{base}/{item['id']}")
                    detail = fetched if isinstance(fetched, dict) else {}
                except SourceError:
                    detail = {}  # keep the posting from the list
            jobs.append(self._job(company, item, detail, str(template) if template else None))
        return jobs

    @staticmethod
    def _job(
        company: str, item: dict[str, Any], detail: dict[str, Any], template: str | None
    ) -> RawJob:
        location = detail.get("location") or item.get("location") or {}
        place = location.get("fullLocation") or ", ".join(
            p for p in (location.get("city"), (location.get("country") or "").upper()) if p
        )
        sections = (detail.get("jobAd") or {}).get("sections") or {}
        description = "\n\n".join(
            html_to_text((sections.get(name) or {}).get("text") or "") for name in _SECTIONS
        ).strip()
        employment = (detail.get("typeOfEmployment") or item.get("typeOfEmployment") or {}).get(
            "label"
        )
        job_id = str(item["id"])
        url = (
            template.format(id=job_id)
            if template
            else f"https://jobs.smartrecruiters.com/{company}/{job_id}"
        )
        return RawJob(
            external_id=job_id,
            title=item["name"],
            url=url,
            location=place or None,
            is_remote=bool(location.get("remote")),
            department=(item.get("department") or {}).get("label"),
            employment_type=employment,
            description_text=description,
            posted_at=parse_datetime(item.get("releasedDate")),
        )

"""Workday candidate sites, via the public JSON API behind them (/wday/cxs/...).

`ats_identifier` is "<host>/<tenant>/<site>", all visible in the careers URL
https://<host>/<site> and the API URL https://<host>/wday/cxs/<tenant>/<site>/jobs, e.g.
"absa.wd3.myworkdayjobs.com/absa/ABSAcareersite".

The list gives title/path only; one detail request per posting supplies the description,
start date (posted), end date (application deadline), country and employment type. The
country is appended to the location text so regional jobs classify correctly. Optional
`selector_config: {"search_text": "Kenya"}` asks Workday to pre-filter its search.
Postings whose detail says `posted: false` or `canApply: false` are skipped (hidden/staged).
"""

import logging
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

logger = logging.getLogger(__name__)

PAGE_SIZE = 20  # Workday rejects larger pages
MAX_PAGES = 50


def parse_identifier(employer: Employer) -> tuple[str, str, str]:
    identifier = require_identifier(employer)
    parts = identifier.split("/")
    if len(parts) != 3 or not all(parts) or "." not in parts[0]:
        raise SourceError(
            f"ats_identifier for workday must look like '<host>/<tenant>/<site>', got '{identifier}'"
        )
    return parts[0], parts[1], parts[2]


class WorkdaySource:
    def __init__(self, fetcher: HttpFetcher) -> None:
        self._fetcher = fetcher

    async def fetch(self, employer: Employer) -> list[RawJob]:
        host, tenant, site = parse_identifier(employer)
        api = f"https://{host}/wday/cxs/{tenant}/{site}"
        config: dict[str, Any] = employer.selector_config or {}
        postings: list[dict[str, Any]] = []
        offset = 0
        total = 0  # Workday reports "total" on the first page only (later pages say 0)
        for _ in range(MAX_PAGES):
            data: Any = await self._fetcher.post_json(
                f"{api}/jobs",
                {
                    "appliedFacets": {},
                    "limit": PAGE_SIZE,
                    "offset": offset,
                    "searchText": str(config.get("search_text", "")),
                },
            )
            if not isinstance(data, dict) or not isinstance(data.get("jobPostings"), list):
                raise SourceError("Unexpected Workday response shape (no 'jobPostings')")
            page = data["jobPostings"]
            postings.extend(page)
            if offset == 0:
                total = int(data.get("total") or 0)
            offset += PAGE_SIZE
            if not page or offset >= total:
                break

        jobs: dict[str, RawJob] = {}
        for posting in postings:
            path = posting.get("externalPath")
            if not path:
                continue  # e.g. "pipeline" placeholders without a public page
            job = await self._job(api, host, site, posting, path)
            if job is None:
                continue
            jobs[job.external_id] = job
        return list(jobs.values())

    async def _job(
        self, api: str, host: str, site: str, posting: dict[str, Any], path: str
    ) -> RawJob | None:
        info: dict[str, Any] = {}
        try:
            detail: Any = await self._fetcher.get_json(f"{api}{path}")
            info = detail.get("jobPostingInfo") or {}
        except (SourceError, AttributeError):
            logger.debug("workday_detail_unavailable", extra={"path": path})

        # Workday flags postings that are staged or not open to applicants: never list those.
        if info.get("posted") is False or info.get("canApply") is False:
            logger.info("workday_posting_hidden", extra={"path": path})
            return None

        bullets = posting.get("bulletFields") or []
        external_id = str(info.get("jobReqId") or (bullets[0] if bullets else path))
        place = info.get("location") or posting.get("locationsText")
        country = (info.get("country") or {}).get("descriptor")
        location = ", ".join(p for p in (place, country) if p) or None
        remote = str(info.get("remoteType") or "").lower()
        return RawJob(
            external_id=external_id,
            title=info.get("title") or posting["title"],
            url=info.get("externalUrl") or f"https://{host}/{site}{path}",
            location=location,
            is_remote="remote" in remote,
            employment_type=info.get("timeType") or None,
            description_text=html_to_text(info.get("jobDescription") or ""),
            posted_at=parse_datetime(info.get("startDate")),
            expires_at=parse_datetime(info.get("endDate")),
        )

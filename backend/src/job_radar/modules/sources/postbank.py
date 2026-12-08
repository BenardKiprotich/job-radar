"""Postbank Kenya's recruitment portal, via the public JSON its own pages load.

`ats_identifier` is the portal host, e.g. "recruitment.postbank.co.ke".

List: GET /api/jobs. Detail: GET /api/jobs/<jobId> (role, responsibilities, qualifications and
the application deadline, none of which the careers page on postbank.co.ke shows). The posting's
page is https://<host>/jobs/<jobId>. A portal with no openings returns an empty list.
"""

from typing import Any

from job_radar.modules.employers.models import Employer
from job_radar.modules.sources.base import (
    RawJob,
    SourceError,
    parse_datetime,
    require_identifier,
)
from job_radar.modules.sources.http import HttpFetcher

MAX_DETAILS = 100


def _bullets(title: str, lines: Any) -> str:
    items = (
        [str(line).strip() for line in lines if str(line).strip()]
        if isinstance(lines, list)
        else []
    )
    return f"{title}\n" + "\n".join(f"• {line}" for line in items) if items else ""


def _description(detail: dict[str, Any]) -> str:
    parts = [
        str(detail.get("summary") or "").strip(),
        f"Role\n{str(detail.get('role')).strip()}" if detail.get("role") else "",
        _bullets("Key responsibilities", detail.get("responsibilites")),  # (sic) the API's spelling
        _bullets("Qualifications", detail.get("qualifications")),
    ]
    return "\n\n".join(p for p in parts if p)


class PostbankSource:
    def __init__(self, fetcher: HttpFetcher) -> None:
        self._fetcher = fetcher

    async def fetch(self, employer: Employer) -> list[RawJob]:
        host = require_identifier(employer)
        if "/" in host or "." not in host:
            raise SourceError(
                "ats_identifier for postbank must be the portal host, e.g. 'recruitment.postbank.co.ke'"
            )
        base = f"https://{host}"
        listing: Any = await self._fetcher.get_json(f"{base}/api/jobs")
        if not isinstance(listing, list):
            raise SourceError("Unexpected Postbank response shape (expected a list of jobs)")

        jobs: list[RawJob] = []
        for index, item in enumerate(listing):
            job_id = str(item["jobId"])
            detail: dict[str, Any] = {}
            if index < MAX_DETAILS:
                try:
                    fetched: Any = await self._fetcher.get_json(f"{base}/api/jobs/{job_id}")
                    detail = (fetched or {}).get("job") or {}
                except (SourceError, AttributeError):
                    detail = {}  # keep the job from the list
            jobs.append(
                RawJob(
                    external_id=job_id,
                    title=str(detail.get("position") or item["position"]).strip(),
                    url=f"{base}/jobs/{job_id}",
                    location=detail.get("location") or item.get("location") or None,
                    department=detail.get("department") or item.get("department") or None,
                    employment_type=detail.get("employmentType")
                    or item.get("employment_type")
                    or None,
                    description_text=_description(detail),
                    expires_at=parse_datetime(detail.get("deadline")),
                )
            )
        return jobs

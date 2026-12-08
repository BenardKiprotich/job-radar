"""Employers that hire through the SnapStar Talent portal (snapstartalent.com/<company>/vacancies).

The vacancy list is drawn by script, but SnapStar publishes its public pages for crawlers
(robots.txt allows them): the sitemap lists every job page, and each job page carries a
schema.org `JobPosting` block with the full advert, posting date and closing date.

`ats_identifier` is the company's slug on the portal, e.g. "vcb" for
https://snapstartalent.com/vcb/vacancies.
"""

import json
import re
from typing import Any

from selectolax.lexbor import LexborHTMLParser

from job_radar.modules.employers.models import Employer
from job_radar.modules.sources.base import (
    RawJob,
    SourceError,
    html_to_text,
    parse_datetime,
    require_identifier,
)
from job_radar.modules.sources.http import HttpFetcher

BASE = "https://snapstartalent.com"
MAX_DETAILS = 100
_EMPLOYMENT = {
    "FULL_TIME": "Full-time",
    "PART_TIME": "Part-time",
    "CONTRACTOR": "Contract",
    "TEMPORARY": "Temporary",
    "INTERN": "Internship",
}


def _posting(page_html: str) -> dict[str, Any] | None:
    for block in LexborHTMLParser(page_html).css('script[type="application/ld+json"]'):
        try:
            data = json.loads(block.text())
        except ValueError:
            continue
        if isinstance(data, dict) and data.get("@type") == "JobPosting":
            return data
    return None


class SnapStarSource:
    def __init__(self, fetcher: HttpFetcher) -> None:
        self._fetcher = fetcher

    async def fetch(self, employer: Employer) -> list[RawJob]:
        slug = require_identifier(employer)
        if not re.fullmatch(r"[A-Za-z0-9_-]+", slug):
            raise SourceError(
                "ats_identifier for snapstar must be the company slug, e.g. 'vcb' "
                "(from snapstartalent.com/vcb/vacancies)"
            )
        sitemap = (await self._fetcher.get(f"{BASE}/sitemap.xml")).text
        pattern = re.compile(
            rf"<loc>\s*({re.escape(BASE)}/{re.escape(slug)}/jobs/([A-Za-z0-9]+))\s*</loc>"
        )
        found = list(dict.fromkeys(pattern.findall(sitemap)))
        jobs: list[RawJob] = []
        for url, job_id in found[:MAX_DETAILS]:
            try:
                page = await self._fetcher.get(url)
            except SourceError:
                continue  # one unreachable posting must not hide the others
            posting = _posting(page.text)
            if posting is None or not posting.get("title"):
                continue
            address = ((posting.get("jobLocation") or {}).get("address")) or {}
            jobs.append(
                RawJob(
                    external_id=str((posting.get("identifier") or {}).get("value") or job_id),
                    title=str(posting["title"]).strip(),
                    url=url,
                    location=address.get("addressLocality") or None,
                    employment_type=_EMPLOYMENT.get(str(posting.get("employmentType"))),
                    description_text=html_to_text(str(posting.get("description") or "")),
                    posted_at=parse_datetime(posting.get("datePosted")),
                    expires_at=parse_datetime(posting.get("validThrough")),
                )
            )
        return jobs

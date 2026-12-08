"""SAP SuccessFactors career sites (Recruiting Marketing), e.g. Standard Chartered and EY.

`ats_identifier` is the career site's host, e.g. "jobs.standardchartered.com" or
"careers.ey.com". These sites publish every job in a public `sitemap.xml`; each job URL starts
with the city of the posting (`/job/Nairobi-Relationship-Manager/1374567057/`). The site's own
search is loaded by script (and `/services/` is disallowed by robots.txt), so this adapter reads
the sitemap and the public job pages only.

selector_config (optional):
    {"cities": ["Nairobi", "Mombasa"]}     # keep postings whose URL starts with one of these
                                           # (default: the main Kenyan cities)
Group-wide boards list thousands of jobs, so only the matching ones are fetched (at most 60
detail pages per run). The deadline and posting date come from the page's schema.org markup when
it has any; the location is the matched city plus the employer's country.
"""

import html
import logging
import re
from datetime import UTC, datetime
from typing import Any

from selectolax.lexbor import LexborHTMLParser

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

logger = logging.getLogger(__name__)

MAX_DETAILS = 60
DEFAULT_CITIES = ("Nairobi", "Mombasa", "Kisumu", "Nakuru", "Eldoret", "Thika")
_LOC = re.compile(r"<loc>([^<]+)</loc>")
_JOB_ID = re.compile(r"/(\d+)/?$")
_US_DATE = "%a %b %d %H:%M:%S UTC %Y"  # "Thu Oct 08 00:00:00 UTC 2026"


def _parse_date(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.strptime(value.strip(), _US_DATE).replace(tzinfo=UTC)
    except ValueError:
        return parse_datetime(value.strip())


def job_urls(sitemap: str, cities: tuple[str, ...]) -> list[tuple[str, str]]:
    """(url, city) of the sitemap's job postings that start with one of `cities`."""
    pattern = re.compile(
        r"/job/(?P<city>" + "|".join(re.escape(c) for c in cities) + r")-", re.IGNORECASE
    )
    found: dict[str, str] = {}
    for loc in _LOC.findall(sitemap):
        url = html.unescape(loc)
        match = pattern.search(url)
        if match and _JOB_ID.search(url):
            found[url] = match.group("city").title()
    return list(found.items())


class SuccessFactorsSource:
    def __init__(self, fetcher: HttpFetcher) -> None:
        self._fetcher = fetcher

    async def fetch(self, employer: Employer) -> list[RawJob]:
        host = require_identifier(employer).removeprefix("https://").strip("/")
        if "." not in host or "/" in host:
            raise SourceError(
                f"ats_identifier for successfactors must be the career site host, got '{host}'"
            )
        config: dict[str, Any] = employer.selector_config or {}
        cities = tuple(config.get("cities") or DEFAULT_CITIES)
        sitemap = await self._fetcher.get(f"https://{host}/sitemap.xml")
        urls = job_urls(sitemap.text, cities)
        if not urls and "<urlset" not in sitemap.text:
            raise SourceError("sitemap.xml did not look like a sitemap")
        jobs: dict[str, RawJob] = {}
        for url, city in urls[:MAX_DETAILS]:
            job = await self._job(url, city, employer.country)
            if job is not None:
                jobs[job.external_id] = job
        return list(jobs.values())

    async def _job(self, url: str, city: str, country: str | None) -> RawJob | None:
        match = _JOB_ID.search(url)
        if match is None:
            return None
        response = await self._fetcher.get(url, raise_on_error=False)
        if response.status_code != 200:
            logger.warning("successfactors_detail_failed", extra={"url": url})
            return None
        tree = LexborHTMLParser(response.text)
        title_node = tree.css_first("[itemprop=title]")
        if title_node is None or not title_node.text(strip=True):
            return None
        title = str(title_node.text(strip=True))
        description_node = tree.css_first("[itemprop=description]")
        description = html_to_text(description_node.html or "") if description_node else ""
        posted = tree.css_first("[itemprop=datePosted]")
        expires = tree.css_first("[itemprop=validThrough]")
        location = f"{city}, {country}" if country else city
        return RawJob(
            external_id=match.group(1),
            title=title,
            url=url,
            location=location,
            is_remote=looks_remote(location, title),
            description_text=description,
            posted_at=_parse_date(
                (posted.attributes.get("content") or posted.text(strip=True)) if posted else None
            ),
            expires_at=_parse_date(
                (expires.attributes.get("content") or expires.text(strip=True)) if expires else None
            ),
        )

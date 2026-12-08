"""WordPress RSS job feeds (WP Job Manager `?feed=job_feed`, or any custom post type feed).

`ats_identifier` is the feed URL, e.g.
    https://careers.cicinsurancegroup.com/?feed=job_feed
    https://www.co-opbank.co.ke/career_tax/co-op-bank/feed/

Feeds are archives: they keep expired vacancies for years and carry no closing date. So the
employer's *visible listing* decides what is live. `selector_config` picks how to read it:

    {"visible_listing_url": "https://www.co-opbank.co.ke/career_tax/co-op-bank/"}
        HTML listing page(s); every link on them (following /page/N/) is a visible vacancy.
        Add "vacancy_path_prefix" (e.g. "/careers/co-op-bank/") when the feed is stale and the
        listing shows vacancies the feed lacks: every visible link under that path that the feed
        does not carry is read from its own page (title, text and "Job Ad expires on ..."). Add
        "description_selector" (e.g. "div.prose") to keep only the advert text, without the
        site's menus.
    {"job_manager_ajax": true}
        WP Job Manager's own listing endpoint (/jm-ajax/get_listings/), as used by the
        employer's careers page.

Only feed items whose link is visible are kept (an empty listing means no vacancies, so
nothing is returned). Without either option the fallback is "published within the last
`max_age_days` (default 60)". The application deadline is read from each kept posting's
page ("Job Ad expires on ...", "Closes: ..."), and expired postings are dropped by the sync.
"""

import dataclasses
import html
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from email.utils import parsedate_to_datetime
from typing import Any
from urllib.parse import urljoin, urlsplit
from xml.etree import ElementTree as ET

import httpx
from selectolax.lexbor import LexborHTMLParser

from job_radar.modules.employers.models import Employer
from job_radar.modules.sources.base import (
    RawJob,
    SourceError,
    find_expiry,
    html_to_text,
    looks_remote,
    require_identifier,
)
from job_radar.modules.sources.http import HttpFetcher
from job_radar.shared.utils import utcnow

MAX_PAGES = 30
MAX_LISTING_PAGES = 10
MAX_DETAIL_FETCHES = 50
MAX_PAGE_VACANCIES = 100
DEFAULT_MAX_AGE_DAYS = 60
MAX_FEED_BYTES = 5_000_000
_CONTENT = "{http://purl.org/rss/1.0/modules/content/}encoded"


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _child_text(item: ET.Element, name: str) -> str | None:
    for child in item:
        if _local(child.tag) == name and child.text and child.text.strip():
            return child.text.strip()
    return None


def normalize_url(url: str) -> str:
    """Compare links regardless of scheme case, query string, fragment or trailing slash."""
    parts = urlsplit(url)
    return f"{parts.netloc.lower()}{parts.path.rstrip('/')}"


class WordPressSource:
    def __init__(self, fetcher: HttpFetcher, clock: Callable[[], datetime] = utcnow) -> None:
        self._fetcher = fetcher
        self._clock = clock

    async def fetch(self, employer: Employer) -> list[RawJob]:
        feed_url = require_identifier(employer)
        if not feed_url.startswith(("http://", "https://")):
            raise SourceError("ats_identifier for wordpress must be the full feed URL")
        config: dict[str, Any] = employer.selector_config or {}

        visible = await self._visible_links(feed_url, config)
        if visible is not None and not visible:
            return []  # the employer's page lists no vacancies right now
        cutoff = None
        if visible is None:
            max_age = int(config.get("max_age_days", DEFAULT_MAX_AGE_DAYS))
            cutoff = self._clock() - timedelta(days=max_age)

        jobs = await self._read_feed(feed_url, cutoff, visible)
        jobs = await self._with_deadlines(jobs)
        prefix = config.get("vacancy_path_prefix")
        if visible and prefix:
            selector = config.get("description_selector")
            jobs += await self._jobs_from_pages(
                visible, jobs, str(prefix), str(selector) if selector else None
            )
        return jobs

    # ---- what the employer shows on its own site ----------------------------------------

    async def _visible_links(self, feed_url: str, config: dict[str, Any]) -> set[str] | None:
        if config.get("visible_listing_url"):
            return await self._links_from_listing_pages(str(config["visible_listing_url"]))
        if config.get("job_manager_ajax"):
            return await self._links_from_job_manager(feed_url)
        return None

    async def _links_from_listing_pages(self, listing_url: str) -> set[str]:
        links: set[str] = set()
        for page in range(1, MAX_LISTING_PAGES + 1):
            url = listing_url if page == 1 else f"{listing_url.rstrip('/')}/page/{page}/"
            try:
                response = await self._fetcher.get(url)
            except SourceError:
                if page > 1:  # WordPress answers 404 past the last archive page
                    break
                raise
            page_links = {
                normalize_url(urljoin(url, a.attributes.get("href") or ""))
                for a in LexborHTMLParser(response.text).css("a[href]")
            }
            if not page_links - links:
                break
            links |= page_links
        return links

    async def _links_from_job_manager(self, feed_url: str) -> set[str]:
        parts = urlsplit(feed_url)
        endpoint = f"{parts.scheme}://{parts.netloc}/jm-ajax/get_listings/"
        links: set[str] = set()
        page, pages = 1, 1
        while page <= min(pages, MAX_LISTING_PAGES):
            payload: Any = await self._fetcher.get_json(
                endpoint, params={"per_page": 50, "page": page, "search_keywords": ""}
            )
            if not isinstance(payload, dict) or "html" not in payload:
                raise SourceError("Unexpected WP Job Manager listing response")
            tree = LexborHTMLParser(f"<ul>{payload['html']}</ul>")
            for anchor in tree.css("li.job_listing a[href]"):
                links.add(normalize_url(anchor.attributes.get("href") or ""))
            pages = int(payload.get("max_num_pages") or 1)
            page += 1
        return links

    # ---- the feed ------------------------------------------------------------------------

    async def _read_feed(
        self, feed_url: str, cutoff: datetime | None, wanted: set[str] | None
    ) -> list[RawJob]:
        jobs: dict[str, RawJob] = {}
        for page in range(1, MAX_PAGES + 1):
            url = str(httpx.URL(feed_url).copy_merge_params({"paged": page}))
            try:
                response = await self._fetcher.get(url)
            except SourceError:
                if page > 1:  # some WordPress setups 404 past the last page
                    break
                raise
            added, reached_old = self._parse(response.content, jobs, cutoff, wanted)
            found_all = (
                wanted is not None and {normalize_url(j.url) for j in jobs.values()} >= wanted
            )
            if not added or reached_old or found_all:
                break
        return list(jobs.values())

    @staticmethod
    def _parse(
        body: bytes, jobs: dict[str, RawJob], cutoff: datetime | None, wanted: set[str] | None
    ) -> tuple[int, bool]:
        if len(body) > MAX_FEED_BYTES:
            raise SourceError("Feed too large")
        try:
            # Feeds come from employers we chose to scrape; stdlib parsing is acceptable here.
            root = ET.fromstring(body)
        except ET.ParseError as exc:
            raise SourceError(f"Feed is not valid XML: {exc}") from exc
        items = root.findall("./channel/item")
        before = len(jobs)
        reached_old = False
        for item in items:
            link = _child_text(item, "link")
            title = _child_text(item, "title")
            if not link or not title:
                continue
            external_id = _child_text(item, "guid") or link
            if external_id in jobs:
                continue
            if wanted is not None and normalize_url(link) not in wanted:
                continue  # in the archive but not shown on the employer's page
            body_html = item.findtext(_CONTENT) or _child_text(item, "description") or ""
            location = _child_text(item, "location")
            published: datetime | None = None
            raw_date = _child_text(item, "pubDate")
            if raw_date:
                try:
                    published = parsedate_to_datetime(raw_date).astimezone(UTC)
                except (TypeError, ValueError):
                    published = None
            if cutoff is not None and published is not None and published < cutoff:
                reached_old = True
                continue
            title = html.unescape(title)
            jobs[external_id] = RawJob(
                external_id=external_id,
                title=title,
                url=link,
                location=location,
                is_remote=looks_remote(location, title),
                employment_type=_child_text(item, "job_type"),
                description_text=html_to_text(html.unescape(body_html)),
                posted_at=published,
            )
        return len(jobs) - before, reached_old

    # ---- vacancies the feed does not have ------------------------------------------------

    async def _jobs_from_pages(
        self, visible: set[str], known: list[RawJob], prefix: str, selector: str | None = None
    ) -> list[RawJob]:
        """Vacancies visible on the employer's listing but missing from its (stale) feed."""
        have = {normalize_url(j.url) for j in known}
        wanted = sorted(
            link
            for link in visible
            if link not in have
            and urlsplit(f"//{link}").path.startswith(prefix)
            and urlsplit(f"//{link}").path.rstrip("/") != prefix.rstrip("/")
        )
        jobs: list[RawJob] = []
        for link in wanted[:MAX_PAGE_VACANCIES]:
            url = f"https://{link}/"
            try:
                page = await self._fetcher.get(url)
            except SourceError:
                continue  # one unreachable posting must not hide the others
            tree = LexborHTMLParser(page.text)
            og = tree.css_first('meta[property="og:title"]')
            title = html.unescape((og.attributes.get("content") if og else None) or "")
            title = title.rsplit(" | ", 1)[0].strip()
            main = tree.css_first("main")
            page_text = html_to_text(main.html or "") if main else ""
            body = tree.css_first(selector) if selector else None
            text = html_to_text(body.html or "") if body else page_text
            if not title or not text:
                continue
            jobs.append(
                RawJob(
                    external_id=url,
                    title=title,
                    url=url,
                    location=None,
                    is_remote=looks_remote(None, title),
                    description_text=text,
                    expires_at=find_expiry(page_text),
                )
            )
        return jobs

    # ---- application deadlines -----------------------------------------------------------

    async def _with_deadlines(self, jobs: list[RawJob]) -> list[RawJob]:
        enriched: list[RawJob] = []
        for index, job in enumerate(jobs):
            expires = None
            if index < MAX_DETAIL_FETCHES:
                try:
                    page = await self._fetcher.get(job.url)
                    expires = find_expiry(html_to_text(page.text))
                except SourceError:
                    expires = None  # keep the job; the deadline is just unknown
            enriched.append(dataclasses.replace(job, expires_at=expires))
        return enriched

"""Config-driven scraper for custom career pages (CSS selectors in employers.selector_config).

selector_config shape (all selectors are CSS, relative to each job item except item_selector):
    {
      "item_selector": ".job-card",          # required: one element per job
      "title_selector": ".job-title",        # required
      "url_selector": "a",                   # optional, default "a"; its href is used
      "location_selector": ".job-location",  # optional
      "department_selector": ".job-team",    # optional
      "employment_type_selector": ".type",   # optional
      "posted_selector": ".posted",          # optional; text containing the posted date
      "expiry_selector": ".closing",         # optional; text such as "Closing Date: Nov 30, 2026"
      "pdf_detail": true,                    # optional; read the text of links that are PDF adverts
      "detail_selector": "#job, .meta",      # optional; open each job's page and use the text of
                                             # these elements (document order) as the description
      "detail_expiry_selector": ".closing",  # optional, on the detail page: closing date text
      "detail_pdf_selector": "#pdf",         # optional, on the detail page: element whose src/href
                                             # is the advert PDF (its text joins the description)
      "detail_posted_selector": ".posted",   # optional, on the detail page: posted date text
      "empty_markers": ["no vacancies"],     # optional; phrases the page shows when there are no
                                             # openings (see "watch mode" below)
      "id_selector": "td:nth-child(2)",      # optional, with url_template: for lists whose rows
      "url_template": "https://x.go.ke/jobs#{id}"   # have no usable link (e.g. ASP.NET postbacks);
    }                                        # the row's id text becomes the job's URL fragment
Detail pages (`detail_selector`): each job's own page is fetched (at most 60 per run, same host
only, robots.txt respected) and the matching elements' text becomes the description, so the
salary, skills and requirements can be read. A page that fails to load keeps the job as listed.

Watch mode: a page that currently lists nothing can be tracked without selectors (they cannot
be verified until a vacancy appears). Give only `empty_markers`: while one of those phrases is on
the page the employer has no jobs and the fetch succeeds; when none is there any more the fetch
FAILS with a clear message, which the health table and source alerts surface: a vacancy list has
probably appeared and the selectors need to be written. With selectors AND `empty_markers`, an
empty list is accepted only while the marker is present.

A selector of "." means "the item's own text" (e.g. an `<a>` whose link text is the job title,
as on pages that list PDF job adverts).
Only the single page at `careers_url` is fetched (no pagination). The job URL doubles as
external_id. Descriptions are not scraped, except with `pdf_detail`: links ending in `.pdf` are
downloaded (max 60, 8 MB each) and their text becomes the description; the deadline and a
"Location:" line are read from it when present.
"""

import asyncio
import logging
import re
from dataclasses import replace
from typing import Any
from urllib.parse import urljoin, urlsplit
from urllib.robotparser import RobotFileParser

from selectolax.lexbor import LexborHTMLParser, LexborNode

from job_radar.modules.employers.models import Employer
from job_radar.modules.sources.base import (
    RawJob,
    SourceError,
    find_advert_deadline,
    find_date,
    find_expiry,
    html_to_text,
    looks_remote,
)
from job_radar.modules.sources.http import HttpFetcher
from job_radar.modules.sources.pdf import extract_text, find_location

logger = logging.getLogger(__name__)

MAX_PDFS = 60
MAX_DETAILS = 60
MAX_DESCRIPTION = 20_000


def _text(node: LexborNode, selector: str | None) -> str | None:
    if not selector:
        return None
    found = node if selector == "." else node.css_first(selector)
    if found is None:
        return None
    value = str(found.text(strip=True))
    return value or None


def _says_empty(tree: LexborHTMLParser, markers: list[str]) -> bool:
    text = re.sub(r"\s+", " ", tree.body.text(separator=" ") if tree.body else "")
    text = text.replace("\u2019", "'").lower()
    return any(m.replace("\u2019", "'").lower() in text for m in markers)


def _templated_url(item: LexborNode, config: dict[str, Any]) -> str | None:
    """URL for rows without a link: `url_template` with the row's `id_selector` text as {id}."""
    template, ident = config.get("url_template"), _text(item, config.get("id_selector"))
    if not template or not ident:
        return None
    return str(template).replace("{id}", re.sub(r"[^A-Za-z0-9]+", "-", ident).strip("-"))


class GenericHtmlSource:
    def __init__(self, fetcher: HttpFetcher, user_agent: str) -> None:
        self._fetcher = fetcher
        self._user_agent = user_agent

    async def _check_robots(self, url: str) -> None:
        parts = urlsplit(url)
        robots_url = f"{parts.scheme}://{parts.netloc}/robots.txt"
        response = await self._fetcher.get(robots_url, raise_on_error=False)
        if response.status_code >= 500:  # RFC 9309: unreachable robots.txt => assume disallow
            raise SourceError(f"robots.txt unavailable (HTTP {response.status_code}); not scraping")
        if response.status_code >= 400:
            return  # no robots.txt => everything allowed
        parser = RobotFileParser()
        parser.parse(response.text.splitlines())
        if not parser.can_fetch(self._user_agent, url):
            raise SourceError(f"robots.txt disallows fetching {url}")

    async def fetch(self, employer: Employer) -> list[RawJob]:
        config: dict[str, Any] = employer.selector_config or {}
        item_selector = config.get("item_selector")
        title_selector = config.get("title_selector")
        markers = [str(m) for m in config.get("empty_markers") or []]
        if (not item_selector or not title_selector) and not markers:
            raise SourceError(
                f"Employer '{employer.slug}' selector_config needs item_selector and title_selector"
            )
        await self._check_robots(employer.careers_url)
        response = await self._fetcher.get(employer.careers_url)
        tree = LexborHTMLParser(response.text)
        items = tree.css(item_selector) if item_selector else []
        if not items and markers:
            if _says_empty(tree, markers):
                return []
            raise SourceError(
                "The page no longer shows its 'no vacancies' message: a vacancy list has probably "
                "appeared, so its selectors need to be written"
            )
        if not items:
            # Almost always a changed page or a wrong selector; failing prevents the
            # freshness logic from closing every job of this employer.
            raise SourceError(f"item_selector '{item_selector}' matched no elements")

        url_selector = config.get("url_selector") or "a"
        jobs: dict[str, RawJob] = {}
        for item in items:
            title = _text(item, title_selector)
            link = item if item.tag == "a" else item.css_first(url_selector)
            href = link.attributes.get("href") if link is not None else None
            if href and href.lower().startswith("javascript:"):
                href = None  # a postback, not a page
            url = urljoin(employer.careers_url, href) if href else _templated_url(item, config)
            if not title or not url:
                continue
            location = _text(item, config.get("location_selector"))
            posted_text = _text(item, config.get("posted_selector"))
            expiry_text = _text(item, config.get("expiry_selector"))
            jobs[url] = RawJob(
                external_id=url,
                title=title,
                url=url,
                location=location,
                is_remote=looks_remote(location, title),
                department=_text(item, config.get("department_selector")),
                employment_type=_text(item, config.get("employment_type_selector")),
                posted_at=find_date(posted_text) if posted_text else None,
                expires_at=(find_expiry(expiry_text) or find_date(expiry_text))
                if expiry_text
                else None,
            )
        if not jobs:
            raise SourceError("Items matched but none had both a title and a link")
        found = list(jobs.values())
        if config.get("detail_selector") or config.get("detail_pdf_selector"):
            robots = await self._robots_parser(employer.careers_url)
            host = urlsplit(employer.careers_url).netloc
            found = [
                await self._with_detail_page(job, config, robots, host)
                for job in found[:MAX_DETAILS]
            ] + found[MAX_DETAILS:]
        if config.get("pdf_detail"):
            found = [await self._with_pdf_text(job) for job in found[:MAX_PDFS]] + found[MAX_PDFS:]
        return found

    async def _with_detail_page(
        self, job: RawJob, config: dict[str, Any], robots: RobotFileParser | None, host: str
    ) -> RawJob:
        """Fills the description (and dates) from the job's own page; any problem keeps the job
        as listed. Only pages on the careers page's own host are opened."""
        if urlsplit(job.url).netloc != host:
            return job
        if robots is not None and not robots.can_fetch(self._user_agent, job.url):
            return job
        try:
            response = await self._fetcher.get(job.url, raise_on_error=False)
        except SourceError as exc:
            logger.warning("detail_fetch_failed", extra={"url": job.url, "error": str(exc)})
            return job
        if response.status_code != 200:
            return job
        tree = LexborHTMLParser(response.text)
        selector = config.get("detail_selector")
        parts = (
            [html_to_text(node.html or "") for node in tree.css(str(selector))] if selector else []
        )
        pdf_text = await self._embedded_pdf_text(tree, job, config, robots, host)
        text = "\n\n".join(p for p in (*parts, pdf_text) if p)
        if not text:
            return job
        posted = _text(tree.root, config.get("detail_posted_selector")) if tree.root else None
        expiry = _text(tree.root, config.get("detail_expiry_selector")) if tree.root else None
        return replace(
            job,
            description_text=text[:MAX_DESCRIPTION],
            posted_at=job.posted_at or (find_date(posted) if posted else None),
            expires_at=job.expires_at
            or ((find_expiry(expiry) or find_date(expiry)) if expiry else None)
            or find_advert_deadline(text),  # "...send your CV not later than 25th September"
        )

    async def _embedded_pdf_text(
        self,
        tree: LexborHTMLParser,
        job: RawJob,
        config: dict[str, Any],
        robots: RobotFileParser | None,
        host: str,
    ) -> str:
        """Text of the PDF a detail page embeds or links (`detail_pdf_selector` picks the element
        whose `src` or `href` is the PDF). Same host only; any problem yields no text."""
        selector = config.get("detail_pdf_selector")
        node = tree.css_first(str(selector)) if selector else None
        link = (node.attributes.get("src") or node.attributes.get("href")) if node else None
        if not link:
            return ""
        url = urljoin(job.url, link)
        if urlsplit(url).netloc != host or not urlsplit(url).path.lower().endswith(".pdf"):
            return ""
        if robots is not None and not robots.can_fetch(self._user_agent, url):
            return ""
        try:
            response = await self._fetcher.get(url, raise_on_error=False)
        except SourceError as exc:
            logger.warning("pdf_fetch_failed", extra={"url": url, "error": str(exc)})
            return ""
        if response.status_code != 200:
            return ""
        return await asyncio.to_thread(extract_text, response.content)

    async def _robots_parser(self, url: str) -> RobotFileParser | None:
        parts = urlsplit(url)
        response = await self._fetcher.get(
            f"{parts.scheme}://{parts.netloc}/robots.txt", raise_on_error=False
        )
        if response.status_code >= 400:
            return None
        parser = RobotFileParser()
        parser.parse(response.text.splitlines())
        return parser

    async def _with_pdf_text(self, job: RawJob) -> RawJob:
        """Fills description / deadline / location from a PDF advert; any problem keeps the job
        as listed (one broken PDF must not fail the employer's whole run)."""
        if not job.url.lower().split("?")[0].endswith(".pdf"):
            return job
        try:
            response = await self._fetcher.get(job.url, raise_on_error=False)
        except SourceError as exc:
            logger.warning("pdf_fetch_failed", extra={"url": job.url, "error": str(exc)})
            return job
        if response.status_code != 200:
            return job
        text = await asyncio.to_thread(extract_text, response.content)
        if not text:
            return job
        return replace(
            job,
            description_text=text,
            expires_at=job.expires_at or find_advert_deadline(text),
            location=job.location or find_location(text),
        )

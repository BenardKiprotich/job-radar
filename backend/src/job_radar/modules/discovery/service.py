"""Employer discovery: from a careers URL to a verified, ready-to-save employer suggestion."""

import asyncio
import ipaddress
import socket
from urllib.parse import urlsplit

import httpx
from sqlalchemy.orm import Session

from job_radar.config.settings import Settings
from job_radar.modules.discovery.detect import (
    Detection,
    detect_in_text,
    suggest_name,
    suggest_slug,
)
from job_radar.modules.discovery.schemas import DiscoverOut
from job_radar.modules.employers import service as employers_service
from job_radar.modules.employers.models import Employer
from job_radar.modules.sources.http import HttpFetcher
from job_radar.modules.sources.registry import build_sources
from job_radar.shared.exceptions import BadRequestError

MAX_SAMPLE = 5
MAX_HTML = 2_000_000


def _check_public_http_url(url: str) -> str:
    """Only http(s) URLs of public hosts: this fetches whatever URL it is given."""
    parts = urlsplit(url)
    if parts.scheme not in ("http", "https") or not parts.hostname:
        raise BadRequestError("Enter a full http(s) URL, e.g. https://acme.co.ke/careers")
    try:
        infos = socket.getaddrinfo(parts.hostname, None)
    except socket.gaierror as exc:
        raise BadRequestError(f"Cannot resolve host '{parts.hostname}'") from exc
    for info in infos:
        address = ipaddress.ip_address(info[4][0])
        if address.is_private or address.is_loopback or address.is_link_local:
            raise BadRequestError("That host is not a public address")
    return parts.hostname


async def _discover(url: str, host: str, settings: Settings) -> DiscoverOut:
    notes: list[str] = []
    html = ""
    detection: Detection | None = detect_in_text(url)
    async with httpx.AsyncClient(
        headers={"User-Agent": settings.scrape_user_agent},
        timeout=httpx.Timeout(settings.scrape_timeout_seconds),
        follow_redirects=True,
    ) as client:
        fetcher = HttpFetcher(
            client,
            max_retries=settings.scrape_max_retries,
            backoff_seconds=settings.scrape_backoff_seconds,
            host_delay_seconds=0,
        )
        if detection is None:
            try:
                response = await fetcher.get(url)
                html = response.text[:MAX_HTML]
                detection = detect_in_text(html)
                notes.append("Scanned the page for links to a known applicant-tracking system.")
            except Exception as exc:  # unreachable / blocked: still answer
                notes.append(f"Could not read the page: {exc}")
        else:
            notes.append("The URL itself is an applicant-tracking-system board.")

        name = suggest_name(html, host)
        out = DiscoverOut(
            url=url,
            detected=detection is not None,
            ats_type=detection.ats_type if detection else None,
            ats_identifier=detection.ats_identifier if detection else None,
            matched_url=detection.matched_url if detection else None,
            selector_config=detection.selector_config if detection else None,
            suggested_name=name,
            suggested_slug=suggest_slug(name),
            verified=False,
            jobs_found=None,
            sample_titles=[],
            already_tracked_as=None,
            notes=notes,
        )
        if detection is None:
            out.notes.append(
                "No supported ATS found. Add it as 'generic_html' with CSS selectors, or as "
                "'wordpress' if it is a WordPress job-manager site."
            )
            return out
        candidate = Employer(
            name=name,
            slug=out.suggested_slug,
            careers_url=url,
            ats_type=detection.ats_type,
            ats_identifier=detection.ats_identifier,
            selector_config=detection.selector_config,
        )
        source = build_sources(fetcher, settings.scrape_user_agent)[detection.ats_type]
        try:
            jobs = await source.fetch(candidate)
        except Exception as exc:  # the identifier did not answer: report, do not guess another
            out.notes.append(f"The source did not return a job list: {type(exc).__name__}: {exc}")
            return out
        out.verified = True
        out.jobs_found = len(jobs)
        out.sample_titles = [j.title for j in jobs[:MAX_SAMPLE]]
        out.notes.append(f"Live check passed: {len(jobs)} job(s) returned.")
        return out


def discover(db: Session, url: str, settings: Settings) -> DiscoverOut:
    url = url.strip()
    host = _check_public_http_url(url)
    out = asyncio.run(_discover(url, host, settings))
    if out.ats_type is not None and out.ats_identifier is not None:
        existing = employers_service.find_by_source(db, out.ats_type, out.ats_identifier)
        if existing is not None:
            out.already_tracked_as = existing.slug
            out.notes.append(f"Already tracked as '{existing.slug}'.")
    return out

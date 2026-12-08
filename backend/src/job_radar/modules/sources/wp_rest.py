"""Employers whose vacancies are a WordPress custom post type, read from its public REST API.

Craft Silicon's careers page draws its list by script, but the site publishes every opening at
`/wp-json/wp/v2/job_opportunity` (the WordPress REST API; robots.txt allows crawlers).

`ats_identifier` is the REST collection URL, e.g.
    https://www.craftsilicon.com/wp-json/wp/v2/job_opportunity

`selector_config` (all optional):
    {"location_field": "job_location",      # key inside the post's `acf` block (default)
     "department_field": "job_department",
     "keep_locations": ["Nairobi", "Kenya"],  # keep only openings whose location contains one
     "max_undated_age_days": 120}  # optional: this employer's own limit (default: the global 60)

Multilingual sites (Polylang) publish each opening once per language. Postings that list each
other under `translations` are one opening: the English one is kept.
"""

import html
from typing import Any

from job_radar.modules.employers.models import Employer
from job_radar.modules.sources.base import (
    RawJob,
    SourceError,
    find_expiry,
    html_to_text,
    looks_remote,
    parse_datetime,
    require_identifier,
)
from job_radar.modules.sources.http import HttpFetcher

PER_PAGE = 100
MAX_PAGES = 5
PREFERRED_LANG = "en"


def _acf(post: dict[str, Any]) -> dict[str, Any]:
    acf = post.get("acf")
    return acf if isinstance(acf, dict) else {}  # WordPress sends `[]` when there are no fields


def _tabs(post: dict[str, Any]) -> str:
    tabs = _acf(post).get("job_detail_tabs")
    if not isinstance(tabs, list):
        return ""
    parts = []
    for tab in tabs:
        if isinstance(tab, dict) and tab.get("tab_content"):
            heading = html.escape(str(tab.get("tab_title") or "").strip())
            parts.append(f"<h3>{heading}</h3>{tab['tab_content']}")
    return "".join(parts)


def _one_per_opening(posts: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Keep the preferred-language post of each opening that exists in several languages."""
    by_id = {p["id"]: p for p in posts if "id" in p}
    kept: list[dict[str, Any]] = []
    seen: set[int] = set()
    for post in posts:
        if post.get("id") in seen:
            continue
        siblings = [by_id[i] for i in (post.get("translations") or {}).values() if i in by_id]
        group = siblings or [post]
        seen.update(p["id"] for p in group)
        chosen = next((p for p in group if p.get("lang") == PREFERRED_LANG), group[0])
        if not _tabs(chosen):  # the preferred copy can lack the detail text its sibling has
            donor = next((p for p in group if _tabs(p)), None)
            if donor is not None:
                chosen = {
                    **chosen,
                    "acf": {**_acf(chosen), "job_detail_tabs": _acf(donor)["job_detail_tabs"]},
                }
        kept.append(chosen)
    return kept


class WpRestSource:
    def __init__(self, fetcher: HttpFetcher) -> None:
        self._fetcher = fetcher

    async def fetch(self, employer: Employer) -> list[RawJob]:
        url = require_identifier(employer)
        if not url.startswith(("http://", "https://")) or "/wp-json/" not in url:
            raise SourceError(
                "ats_identifier for wp_rest must be the REST collection URL, e.g. "
                "https://www.craftsilicon.com/wp-json/wp/v2/job_opportunity"
            )
        config: dict[str, Any] = employer.selector_config or {}
        location_field = str(config.get("location_field") or "job_location")
        department_field = str(config.get("department_field") or "job_department")
        keep = [str(k).lower() for k in config.get("keep_locations") or []]

        posts: list[dict[str, Any]] = []
        for page in range(1, MAX_PAGES + 1):
            batch: Any = await self._fetcher.get_json(
                url, params={"per_page": PER_PAGE, "page": page}
            )
            if not isinstance(batch, list):
                raise SourceError("Unexpected WordPress REST response (expected a list)")
            posts += [p for p in batch if isinstance(p, dict)]
            if len(batch) < PER_PAGE:
                break

        jobs: list[RawJob] = []
        for post in _one_per_opening(posts):
            acf = _acf(post)
            location = str(acf.get(location_field) or "").strip() or None
            if keep and not (location and any(k in location.lower() for k in keep)):
                continue
            title = html.unescape(str((post.get("title") or {}).get("rendered") or "")).strip()
            link = post.get("link")
            if not title or not link:
                continue
            body = (post.get("content") or {}).get("rendered") or ""
            text = html_to_text(f"{body}{_tabs(post)}")
            department = str(acf.get(department_field) or "").strip() or None
            jobs.append(
                RawJob(
                    external_id=str(post["id"]),
                    title=title,
                    url=str(link),
                    location=location,
                    is_remote=looks_remote(location, title),
                    department=department,
                    employment_type=str(acf.get("job_time_type") or "").strip() or None,
                    description_text=text,
                    posted_at=parse_datetime(post.get("date_gmt")),
                    expires_at=find_expiry(text),
                )
            )
        return jobs

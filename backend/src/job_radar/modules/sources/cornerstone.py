"""Cornerstone OnDemand career sites (e.g. the World Bank Group), via the API the site itself calls.

`ats_identifier` is "<host>/<careerSiteId>", e.g. "worldbankgroup.csod.com/1", visible in the
careers URL https://<host>/ux/ats/careersite/<careerSiteId>/home?c=<corp>. The career site page
embeds a public, anonymous access token and the API host; the job search
(`POST <api>/rec-job-search/external/jobs`) is then paged 25 at a time and returns complete
postings (description, locations, posting and expiry dates), so no detail requests are needed.

selector_config (optional): {"country_codes": ["KE"]} is passed to the search as its country filter.
"""

import logging
import re
from datetime import UTC, datetime
from typing import Any

from job_radar.modules.employers.models import Employer
from job_radar.modules.sources.base import (
    RawJob,
    SourceError,
    html_to_text,
    looks_remote,
    require_identifier,
)
from job_radar.modules.sources.http import HttpFetcher

logger = logging.getLogger(__name__)

PAGE_SIZE = 25
MAX_PAGES = 40
_TOKEN = re.compile(r'"token":"(eyJ[^"]+)"')
_CLOUD = re.compile(r'"cloud":"(https://[^"]+)"')
_COUNTRIES = {"KE": "Kenya"}  # the codes we need to recognise; others are shown as given


def parse_identifier(employer: Employer) -> tuple[str, str]:
    host, _, site = require_identifier(employer).partition("/")
    if "." not in host or not site.isdigit():
        raise SourceError(
            "ats_identifier for cornerstone must look like '<host>/<careerSiteId>', got "
            f"'{employer.ats_identifier}'"
        )
    return host, site


def _date(value: Any) -> datetime | None:
    try:
        return datetime.strptime(str(value), "%m/%d/%Y").replace(tzinfo=UTC)  # month first
    except ValueError:
        return None


def _location(locations: list[dict[str, Any]]) -> str | None:
    places = []
    for loc in locations:
        country = _COUNTRIES.get(str(loc.get("country") or ""), loc.get("country"))
        parts = [p for p in (loc.get("city"), country) if p]
        if parts:
            places.append(", ".join(str(p) for p in parts))
    return "; ".join(dict.fromkeys(places)) or None


class CornerstoneSource:
    def __init__(self, fetcher: HttpFetcher) -> None:
        self._fetcher = fetcher

    async def fetch(self, employer: Employer) -> list[RawJob]:
        host, site = parse_identifier(employer)
        corp = host.split(".")[0]
        config: dict[str, Any] = employer.selector_config or {}
        home = f"https://{host}/ux/ats/careersite/{site}/home"
        page = await self._fetcher.get(home, params={"c": corp})
        token, cloud = _TOKEN.search(page.text), _CLOUD.search(page.text)
        if token is None or cloud is None:
            raise SourceError("Could not find the career site's access token on its home page")
        api = f"{cloud.group(1)}rec-job-search/external/jobs"
        headers = {"Authorization": f"Bearer {token.group(1)}"}

        postings: list[dict[str, Any]] = []
        for number in range(1, MAX_PAGES + 1):
            data: Any = await self._fetcher.post_json(
                api,
                {
                    "careerSiteId": int(site),
                    "careerSitePageId": int(site),
                    "pageNumber": number,
                    "pageSize": PAGE_SIZE,
                    "cultureId": 1,
                    "cultureName": "en-US",
                    "searchText": "",
                    "states": [],
                    "countryCodes": list(config.get("country_codes") or []),
                    "cities": [],
                    "placeID": "",
                    "radius": None,
                    "postingsWithinDays": None,
                    "customFieldCheckboxKeys": [],
                    "customFieldDropdowns": [],
                    "customFieldRadios": [],
                },
                headers=headers,
            )
            body = (data or {}).get("data") if isinstance(data, dict) else None
            if not isinstance(body, dict) or not isinstance(body.get("requisitions"), list):
                raise SourceError("Unexpected Cornerstone response shape (no 'requisitions')")
            postings.extend(body["requisitions"])
            if not body["requisitions"] or len(postings) >= int(body.get("totalCount") or 0):
                break

        jobs: dict[str, RawJob] = {}
        for item in postings:
            job_id, title = (
                item.get("requisitionId"),
                str(item.get("displayJobTitle") or "").strip(),
            )
            if job_id is None or not title:
                continue
            location = _location(item.get("locations") or [])
            jobs[str(job_id)] = RawJob(
                external_id=str(job_id),
                title=title,
                url=f"{home}/requisition/{job_id}?c={corp}",
                location=location,
                is_remote=looks_remote(location, title),
                description_text=html_to_text(str(item.get("externalDescription") or "")),
                posted_at=_date(item.get("postingEffectiveDate")),
                expires_at=_date(item.get("postingExpirationDate")),
            )
        return list(jobs.values())

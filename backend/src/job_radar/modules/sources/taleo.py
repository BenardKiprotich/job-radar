"""Oracle Taleo career sections (e.g. Britam), via the JSON search the career site itself uses.

`ats_identifier` is "<host>/<careerSection>", visible in the careers URL
https://<host>/careersection/<careerSection>/jobsearch.ftl, e.g. "britam.taleo.net/ke".
The numeric portal id is read from the search page.

Flow: GET jobsearch.ftl (session + portal id) -> POST /careersection/rest/jobboard/searchjobs
(paged) -> GET jobdetail.ftl?job=<contestNo> per posting. The detail page embeds its data as a
script array; from it we read the description, locations, employment terms and the *posting*
and *unposting* dates (the unposting date is the application deadline).

Boards differ in what the list's date column means. When the search page labels it "Closing
Date" (e.g. Equity, which also writes dates as "Oct 16, 2026") that date is the deadline and no
posting date is claimed; otherwise it is the posting date (e.g. Britam, "05-10-2026").

Known limitation: Taleo renders dates per serving node, and the same posting's deadline can
come back one day apart between sessions. The date is reported as given (never adjusted).
"""

import re
from datetime import UTC, datetime
from typing import Any
from urllib.parse import unquote

from job_radar.modules.employers.models import Employer
from job_radar.modules.sources.base import RawJob, SourceError, html_to_text, require_identifier
from job_radar.modules.sources.http import HttpFetcher

MAX_PAGES = 20
_FILL_LIST = re.compile(
    r"api\.fillList\('requisitionDescriptionInterface',\s*'descRequisition',\s*\[(.*?)\]\s*\)", re.S
)
_QUOTED = re.compile(r"'((?:[^'\\]|\\.)*)'")
_DATE = re.compile(r"\d{2}-\d{2}-\d{4}")
_TERMS = (
    "Permanent",
    "Fixed Term",
    "Contract",
    "Temporary",
    "Internship",
    "Full-time",
    "Part-time",
)
_PORTAL = re.compile(r"portal=(\d+)")
# "Kenya-Nairobi-Nairobi", "Tanzania, United Republic of-Dar es Salaam": country-region[-city]
_LOCATION = re.compile(r"^[A-Z][A-Za-z ,.'()]*-[A-Za-z ,.'()]+(?:-[A-Za-z ,.'()]+)?$")


def parse_identifier(employer: Employer) -> tuple[str, str]:
    host, _, section = require_identifier(employer).partition("/")
    if not host or not section or "." not in host or "/" in section:
        raise SourceError(
            f"ats_identifier for taleo must look like '<host>/<careerSection>', got "
            f"'{employer.ats_identifier}'"
        )
    return host, section


_DATE_FORMATS = ("%d-%m-%Y", "%b %d, %Y", "%B %d, %Y")  # "05-10-2026" / "Oct 5, 2026"
_TH = re.compile(r"<th[^>]*scope=\"col\"[^>]*>\s*([^<]*?)\s*</th>", re.I)
_CLOSING_HEADER = re.compile(r"(?i)clos|expir|deadline|unposting")


def _date(value: str) -> datetime | None:
    for fmt in _DATE_FORMATS:
        try:
            return datetime.strptime(value.strip(), fmt).replace(tzinfo=UTC)
        except ValueError:
            continue
    return None


def date_column_is_closing(search_page_html: str) -> bool:
    """True when the board's list labels its date column "Closing Date" (or similar) rather than
    showing a posting date: that decides what the list's third column means."""
    labels = [h for h in _TH.findall(search_page_html) if "date" in h.lower()]
    return bool(labels) and bool(_CLOSING_HEADER.search(labels[0]))


def format_location(raw: str) -> str:
    """'Kenya-Nairobi-Nairobi' -> 'Nairobi, Kenya'; passes unknown shapes through."""
    parts = [p.strip() for p in raw.split("-") if p.strip()]
    if len(parts) < 2:
        return raw.strip()
    country, places = parts[0], parts[1:]
    unique = list(dict.fromkeys(places))
    return f"{unique[-1]}, {country}"


class TaleoDetail:
    """What the detail page's embedded array yields."""

    def __init__(self, items: list[str]) -> None:
        self.description = ""
        self.location: str | None = None
        self.terms: list[str] = []
        self.posted: datetime | None = None
        self.expires: datetime | None = None
        self._read(items)

    def _read(self, items: list[str]) -> None:
        encoded = [i for i, v in enumerate(items) if "%3C" in v]
        if encoded:
            body = max((items[i] for i in encoded), key=len)
            text = html_to_text(unquote(body))
            self.description = re.sub(r"^\W*!\*!\W*", "", text).strip()
            # Locations follow the last description block (there can be several blocks).
            locations: list[str] = []
            for value in items[encoded[-1] + 1 :]:
                if _is_location(value):
                    locations.append(format_location(value))
                elif locations:
                    break
            if locations:
                self.location = "; ".join(dict.fromkeys(locations))
        self.terms = [t for t in dict.fromkeys(items) if t in _TERMS]
        dates = [d for d in dict.fromkeys(i for i in items if _DATE.fullmatch(i))]
        if dates:
            self.posted = _date(dates[0])
        if len(dates) > 1:
            self.expires = _date(dates[1])


def _is_location(value: str) -> bool:
    return bool(_LOCATION.match(value)) and value not in _TERMS and " - " not in value


def parse_detail(html: str) -> TaleoDetail | None:
    match = _FILL_LIST.search(html)
    if not match:
        return None
    return TaleoDetail([unquote_js(m) for m in _QUOTED.findall(match.group(1))])


def unquote_js(value: str) -> str:
    return value.replace("\\'", "'").replace("\\\\", "\\")


def _search_body(page: int) -> dict[str, Any]:
    def selections(ids: tuple[str, ...]) -> list[dict[str, Any]]:
        return [{"id": i, "selectedValues": []} for i in ids]

    return {
        "multilineEnabled": False,
        "sortingSelection": {"sortBySelectionParam": "3", "ascendingSortingOrder": "false"},
        "fieldData": {"fields": {"KEYWORD": "", "LOCATION": ""}, "valid": True},
        "filterSelectionParam": {
            "searchFilterSelections": selections(
                ("POSTING_DATE", "LOCATION", "JOB_FIELD", "JOB_TYPE", "JOB_SCHEDULE", "JOB_LEVEL")
            )
        },
        "advancedSearchFiltersSelectionParam": {
            "searchFilterSelections": selections(
                (
                    "ORGANIZATION", "LOCATION", "JOB_FIELD", "JOB_NUMBER", "URGENT_JOB",
                    "EMPLOYEE_STATUS", "STUDY_LEVEL", "WILL_TRAVEL", "JOB_SHIFT",
                )
            )
        },
        "pageNo": page,
    }  # fmt: skip


class TaleoSource:
    def __init__(self, fetcher: HttpFetcher) -> None:
        self._fetcher = fetcher

    async def fetch(self, employer: Employer) -> list[RawJob]:
        host, section = parse_identifier(employer)
        site = f"https://{host}/careersection/{section}"
        search_page = await self._fetcher.get(f"{site}/jobsearch.ftl", params={"lang": "en"})
        portal = _PORTAL.search(search_page.text)
        if portal is None:
            raise SourceError("Could not find the Taleo portal id on the search page")
        closing_column = date_column_is_closing(search_page.text)
        headers = {
            "Accept": "application/json, text/javascript, */*; q=0.01",
            "X-Requested-With": "XMLHttpRequest",
            "tz": "GMT+03:00",  # Taleo answers 500 without its timezone headers
            "tzname": "Africa/Nairobi",
            "Referer": f"{site}/jobsearch.ftl?lang=en",
        }

        listed: list[dict[str, Any]] = []
        for page in range(1, MAX_PAGES + 1):
            data: Any = await self._fetcher.post_json(
                f"https://{host}/careersection/rest/jobboard/searchjobs?lang=en&portal={portal.group(1)}",
                _search_body(page),
                headers=headers,
            )
            if not isinstance(data, dict) or not isinstance(data.get("requisitionList"), list):
                raise SourceError("Unexpected Taleo response shape (no 'requisitionList')")
            listed.extend(data["requisitionList"])
            total = int((data.get("pagingData") or {}).get("totalCount") or 0)
            if not data["requisitionList"] or len(listed) >= total:
                break

        jobs: dict[str, RawJob] = {}
        for item in listed:
            contest = str(item.get("contestNo") or "")
            column = item.get("column") or []
            if not contest or not column:
                continue
            jobs[contest] = await self._job(site, contest, column, closing_column)
        return list(jobs.values())

    async def _job(
        self, site: str, contest: str, column: list[str], closing_column: bool = False
    ) -> RawJob:
        detail: TaleoDetail | None = None
        try:
            page = await self._fetcher.get(
                f"{site}/jobdetail.ftl", params={"job": contest, "lang": "en"}
            )
            parsed = parse_detail(page.text)
            detail = parsed
        except SourceError:
            detail = None  # keep the job from the list; description/deadline unknown

        listed_location = self._listed_location(column)
        location = listed_location
        if (
            detail
            and detail.location
            and (not listed_location or "multiple" in listed_location.lower())
        ):
            location = detail.location
        listed_date = _date(column[2]) if len(column) > 2 else None
        posted = None if closing_column else listed_date
        listed_expiry = listed_date if closing_column else None
        return RawJob(
            external_id=contest,
            title=column[0].strip(),
            url=f"{site}/jobdetail.ftl?job={contest}&lang=en",
            location=location,
            employment_type=", ".join(detail.terms) if detail and detail.terms else None,
            description_text=detail.description if detail else "",
            posted_at=(detail.posted if detail and detail.posted else posted),
            expires_at=(detail.expires if detail else None) or listed_expiry,
        )

    @staticmethod
    def _listed_location(column: list[str]) -> str | None:
        if len(column) < 2:
            return None
        names = re.findall(r'"([^"]+)"', column[1]) or [column[1]]
        names = [n for n in names if n.strip()]
        if not names:
            return None
        formatted = [n if "multiple" in n.lower() else format_location(n) for n in names]
        return "; ".join(dict.fromkeys(formatted))

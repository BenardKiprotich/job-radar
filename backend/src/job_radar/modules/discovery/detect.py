"""Recognises which ATS a careers page uses from URLs that appear in it (pure functions).

Nothing is guessed: an identifier is only reported when it is literally part of a URL that
matches a known ATS pattern. The caller then verifies it against the live source.
"""

import re
from dataclasses import dataclass
from typing import Any

from job_radar.modules.employers.models import AtsType


@dataclass(frozen=True)
class Detection:
    ats_type: AtsType
    ats_identifier: str
    matched_url: str
    selector_config: dict[str, Any] | None = None


_ID = r"[A-Za-z0-9][A-Za-z0-9_.-]*"
_LOCALE = r"(?:[a-z]{2}(?:-[A-Za-z]{2})?/)?"

# (ats type, regex with named groups, builder of the identifier from the match)
_PATTERNS: list[tuple[AtsType, re.Pattern[str], str]] = [
    (
        AtsType.greenhouse,
        re.compile(
            rf"(?:boards|job-boards)(?:\.eu)?\.greenhouse\.io/(?:embed/job_board\?for=)?(?P<id>{_ID})"
        ),
        "{id}",
    ),
    (
        AtsType.greenhouse,
        re.compile(rf"boards-api\.greenhouse\.io/v1/boards/(?P<id>{_ID})"),
        "{id}",
    ),
    (AtsType.lever, re.compile(rf"jobs(?:\.eu)?\.lever\.co/(?P<id>{_ID})"), "{id}"),
    (AtsType.lever, re.compile(rf"api(?:\.eu)?\.lever\.co/v0/postings/(?P<id>{_ID})"), "{id}"),
    (AtsType.ashby, re.compile(rf"jobs\.ashbyhq\.com/(?P<id>{_ID})"), "{id}"),
    (AtsType.workable, re.compile(rf"apply\.workable\.com/(?!api\b)(?P<id>{_ID})"), "{id}"),
    (
        AtsType.smartrecruiters,
        re.compile(rf"(?:careers|jobs)\.smartrecruiters\.com/(?P<id>{_ID})"),
        "{id}",
    ),
    (
        AtsType.smartrecruiters,
        re.compile(rf"api\.smartrecruiters\.com/v1/companies/(?P<id>{_ID})/postings"),
        "{id}",
    ),
    (AtsType.bamboohr, re.compile(r"(?P<id>[a-z0-9-]+)\.bamboohr\.com/(?:careers|jobs)"), "{id}"),
    (  # the JSON API a Workday careers page calls: .../wday/cxs/<tenant>/<site>/jobs
        AtsType.workday,
        re.compile(
            rf"(?P<host>[a-z0-9-]+\.wd\d+\.myworkdayjobs\.com)/wday/cxs/(?P<tenant>{_ID})/(?P<site>{_ID})"
        ),
        "{host}/{tenant}/{site}",
    ),
    (
        AtsType.workday,
        re.compile(
            rf"(?P<host>(?P<tenant>[a-z0-9-]+)\.wd\d+\.myworkdayjobs\.com)/{_LOCALE}(?!wday\b)(?P<site>{_ID})"
        ),
        "{host}/{tenant}/{site}",
    ),
    (
        AtsType.taleo,
        re.compile(r"(?P<host>[a-z0-9-]+\.taleo\.net)/careersection/(?P<section>[A-Za-z0-9_]+)"),
        "{host}/{section}",
    ),
    (  # the REST call an Oracle careers page makes: ...recruitingCEJobRequisitions?...siteNumber=CX_1
        AtsType.oracle_cloud,
        re.compile(
            r"(?P<host>[a-z0-9.-]+\.oraclecloud\.com)/hcmRestApi/[^\s\"'<>]*?siteNumber=(?P<site>[A-Za-z0-9_]+)"
        ),
        "{host}/{site}",
    ),
    (
        AtsType.oracle_cloud,
        re.compile(
            rf"(?P<host>[a-z0-9.-]+\.oraclecloud\.com)/hcmUI/CandidateExperience/{_LOCALE}sites/(?P<site>{_ID})"
        ),
        "{host}/{site}",
    ),
]

_URL_LIKE = re.compile(r"""(?:https?:)?//[^\s"'<>)]+""")


def detect_in_text(text: str) -> Detection | None:
    """First URL in `text` (a URL itself or a page's HTML) that points to a supported ATS."""
    candidates = _URL_LIKE.findall(text) or [text]
    for candidate in candidates:
        for ats_type, pattern, template in _PATTERNS:
            match = pattern.search(candidate)
            if match:
                identifier = template.format(**match.groupdict())
                return Detection(ats_type, identifier, candidate.rstrip(".,;"))
    return None


def suggest_name(html: str, host: str) -> str:
    """Display name from the page's site name or title; falls back to the host."""
    for pattern in (
        r'(?is)<meta[^>]+property=["\']og:site_name["\'][^>]+content=["\']([^"\']+)',
        r"(?is)<title[^>]*>(.*?)</title>",
    ):
        match = re.search(pattern, html)
        if match:
            title = re.split(r"\s[|\u2013\u2014-]\s", match.group(1).strip())[0].strip()
            if 2 <= len(title) <= 60:
                return title
    label = host.removeprefix("www.").removeprefix("careers.").split(".")[0]
    return label.replace("-", " ").title()


def suggest_slug(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")[:100] or "employer"

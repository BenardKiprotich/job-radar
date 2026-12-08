"""Contract shared by all scraper adapters, plus small parsing helpers."""

import re
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Protocol

from selectolax.lexbor import LexborHTMLParser

from job_radar.modules.employers.models import Employer


class SourceError(Exception):
    """A fetch/parse problem for one employer. The run continues with other employers."""


_SPACES = re.compile(r"[^\S\n]+")  # any whitespace except newline (tabs, no-break spaces, ...)
_BLANK_RUNS = re.compile(r"\n{3,}")


def clean_text(text: str) -> str:
    """Tidy a posting's text: one space between words, no trailing spaces, at most one blank
    line in a row, nothing before the first or after the last word."""
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    lines = (_SPACES.sub(" ", line).strip() for line in text.split("\n"))
    return _BLANK_RUNS.sub("\n\n", "\n".join(lines)).strip()


@dataclass(frozen=True)
class RawJob:
    """A job as returned by a source, before it is normalised and stored."""

    external_id: str
    title: str
    url: str
    location: str | None = None
    is_remote: bool = False
    department: str | None = None
    employment_type: str | None = None
    description_text: str = ""
    posted_at: datetime | None = None
    salary_text: str | None = None
    expires_at: datetime | None = None  # application deadline, if the source publishes one

    def __post_init__(self) -> None:
        # Every adapter's text is tidied here, so no source can store stray blank lines or spaces.
        object.__setattr__(self, "description_text", clean_text(self.description_text))


class JobSource(Protocol):
    """Structural interface (like a Java interface, but implicit: no `implements` needed)."""

    async def fetch(self, employer: Employer) -> list[RawJob]: ...


def html_to_text(html: str) -> str:
    tree = LexborHTMLParser(html)
    tree.strip_tags(["script", "style"])
    return str(tree.text(separator="\n", strip=True))


def parse_datetime(value: str | None) -> datetime | None:
    """ISO 8601 (or plain date) -> aware UTC datetime; None when missing/unparseable."""
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError:
        return None
    return parsed.replace(tzinfo=UTC) if parsed.tzinfo is None else parsed.astimezone(UTC)


def looks_remote(*texts: str | None) -> bool:
    return any(t and "remote" in t.lower() for t in texts)


def require_identifier(employer: Employer) -> str:
    if not employer.ats_identifier:
        raise SourceError(f"Employer '{employer.slug}' has no ats_identifier configured")
    return employer.ats_identifier


# ---- date finding in free text ("expires on August 17th, 2026", "Closes: 15/10/2026") ------

_MONTHS = {
    m: i + 1
    for i, m in enumerate(
        ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"]
    )
}
_ORD = r"(?:\s?(?:st|nd|rd|th))?"  # "17th", and the "17 th" some sites type
_DATE_FORMS = (
    # August 17th, 2026 / Aug 17 2026
    (
        re.compile(
            rf"(?P<mon>[A-Za-z]{{3,9}})\.?\s+(?P<day>\d{{1,2}}){_ORD},?\s+(?P<year>\d{{4}})"
        ),
        "mdy",
    ),
    # 17th August 2026 / 17 of Aug, 2026
    (
        re.compile(
            rf"(?P<day>\d{{1,2}}){_ORD}\s+(?:of\s+)?(?P<mon>[A-Za-z]{{3,9}})\.?,?\s+(?P<year>\d{{4}})"
        ),
        "dmy",
    ),
    # 2026-10-15
    (re.compile(r"(?P<year>\d{4})-(?P<mnum>\d{2})-(?P<day>\d{2})"), "iso"),
    # 15/10/2026, 15.10.2026, 15-10-2026 (day first, as written in Kenya)
    (re.compile(r"(?<!\d)(?P<day>\d{1,2})[/.\-](?P<mnum>\d{1,2})[/.\-](?P<year>\d{4})"), "dmy-num"),
)
_EXPIRY_WORDS = re.compile(
    r"(?i)\b(?:expires?|expiry|expiration|closing|closes?|closed on|deadline|valid until|"
    r"applications? (?:close|closes|must be received by)|apply (?:before|by))\b"
)


def _to_date(match: re.Match[str], kind: str) -> datetime | None:
    groups = match.groupdict()
    try:
        year, day = int(groups["year"]), int(groups["day"])
        if kind in ("iso", "dmy-num"):
            month = int(groups["mnum"])
        else:
            month = _MONTHS.get(groups["mon"][:3].lower(), 0)
        return datetime(year, month, day, tzinfo=UTC)
    except (KeyError, ValueError):
        return None


def find_date(text: str, *, near_start: int | None = None) -> datetime | None:
    """First recognisable date in `text` (UTC midnight). With `near_start`, the date must begin
    within that many characters of the start of `text`."""
    best: tuple[int, datetime] | None = None
    for pattern, kind in _DATE_FORMS:
        for match in pattern.finditer(text):
            parsed = _to_date(match, kind)
            if parsed is None:
                continue
            if near_start is not None and match.start() > near_start:
                continue
            if best is None or match.start() < best[0]:
                best = (match.start(), parsed)
            break
    return best[1] if best else None


def find_expiry(text: str) -> datetime | None:
    """Date that follows an expiry-style phrase: "Job Ad expires on August 17th, 2026",
    "Closes: October 15, 2026", "Closing date 15/10/2026"."""
    for word in _EXPIRY_WORDS.finditer(text):
        found = find_date(text[word.end() : word.end() + 40], near_start=14)
        if found is not None:
            return found
    return None


_BY_DATE = re.compile(
    r"(?i)\b(?:by|before|on or before|not later than)\s+"
    r"(?:(?:mon|tues?|wed(?:nes)?|thu(?:rs)?|fri|sat(?:ur)?|sun)[a-z]*,?\s+)?"
)


def find_advert_deadline(text: str) -> datetime | None:
    """Deadline of a job advert: an expiry phrase, or "…send your CV by Wednesday, 7th October
    2026" in the part of the advert that explains how to apply."""
    found = find_expiry(text)
    if found is not None:
        return found
    context = re.search(r"(?i)\bapply\b|\bapplication|\bsubmit\b|\bsend\b|\bforward\b", text)
    if context is None:
        return None
    last: datetime | None = None
    for match in _BY_DATE.finditer(text, context.end()):
        last = find_date(text[match.end() : match.end() + 30], near_start=2) or last
    return last


def is_expired(expires_at: datetime | None, now: datetime) -> bool:
    """A posting is live through the whole expiry day (dates carry no time)."""
    return expires_at is not None and expires_at.date() < now.date()

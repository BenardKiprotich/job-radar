"""iCalendar (.ics) export of the deadlines and follow-ups you are tracking."""

from dataclasses import dataclass
from datetime import date, datetime, timedelta

PRODID = "-//Job Radar//Deadlines//EN"


@dataclass(frozen=True)
class CalendarEvent:
    uid: str
    day: date
    summary: str
    description: str = ""
    url: str | None = None
    start: datetime | None = None  # set for timed events (interviews); otherwise all-day


def _escape(text: str) -> str:
    return (
        text.replace("\\", "\\\\")
        .replace(";", "\\;")
        .replace(",", "\\,")
        .replace("\r\n", "\\n")
        .replace("\n", "\\n")
    )


def _fold(line: str) -> list[str]:
    """RFC 5545: lines are at most 75 octets; continuation lines start with a space."""
    out: list[str] = []
    current = ""
    for ch in line:
        limit = 75 if not out else 74
        if len((current + ch).encode()) > limit:
            out.append(current)
            current = ch
        else:
            current += ch
    out.append(current)
    return [out[0], *(" " + part for part in out[1:])]


def _when(e: CalendarEvent) -> list[str]:
    if e.start is not None:
        end = e.start + timedelta(hours=1)
        return [f"DTSTART:{e.start:%Y%m%dT%H%M%SZ}", f"DTEND:{end:%Y%m%dT%H%M%SZ}"]
    return [
        f"DTSTART;VALUE=DATE:{e.day:%Y%m%d}",
        f"DTEND;VALUE=DATE:{e.day + timedelta(days=1):%Y%m%d}",
    ]


def build_ics(events: list[CalendarEvent], now: datetime) -> str:
    stamp = now.strftime("%Y%m%dT%H%M%SZ")
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", f"PRODID:{PRODID}", "CALSCALE:GREGORIAN"]
    for e in events:
        lines += [
            "BEGIN:VEVENT",
            f"UID:{e.uid}@jobradar",
            f"DTSTAMP:{stamp}",
            *_when(e),
            f"SUMMARY:{_escape(e.summary)}",
        ]
        if e.description:
            lines.append(f"DESCRIPTION:{_escape(e.description)}")
        if e.url:
            lines.append(f"URL:{e.url}")
        lines.append("END:VEVENT")
    lines.append("END:VCALENDAR")
    return "\r\n".join(part for line in lines for part in _fold(line)) + "\r\n"

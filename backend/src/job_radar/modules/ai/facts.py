""" "My facts": the career facts you confirm, which decide experience-based eligibility.

The model never writes these. A job counts towards "N years of Java" only if YOU tagged Java on
it, and overlapping jobs are merged so the same month is never counted twice.
"""

import re
from datetime import date
from typing import Any

from pydantic import BaseModel, Field, field_validator

_MONTH = re.compile(r"^\d{4}-(0[1-9]|1[0-2])$")


class FactJob(BaseModel):
    employer: str = Field(description="Where you worked.", examples=["E&M Technology"])
    title: str = Field(description="Your job title there.", examples=["Software Developer"])
    start: str = Field(description="First month, YYYY-MM.", examples=["2022-03"])
    end: str | None = Field(
        default=None, description="Last month, YYYY-MM; null = still there.", examples=["2024-08"]
    )
    technologies: list[str] = Field(
        default_factory=list,
        description="Tools you really used in this job.",
        examples=[["Java", "Spring Boot", "MySQL"]],
    )
    domains: list[str] = Field(
        default_factory=list,
        description="Areas you really worked in during this job.",
        examples=[["payments", "integration"]],
    )

    @field_validator("start", "end")
    @classmethod
    def _month(cls, value: str | None) -> str | None:
        if value is not None and not _MONTH.match(value):
            raise ValueError("use YYYY-MM")
        return value


class Facts(BaseModel):
    degree: str | None = Field(
        default=None,
        description="Highest qualification, in your words.",
        examples=["Bachelor of Science in Computer Science"],
    )
    certifications: list[str] = Field(
        default_factory=list,
        description="Certifications you hold.",
        examples=[["AWS Cloud Practitioner"]],
    )
    jobs: list[FactJob] = Field(default_factory=list, description="Your jobs, with dates and tags.")


def _index(value: str) -> int:
    return int(value[:4]) * 12 + int(value[5:7]) - 1


def merged_months(spans: list[tuple[str, str | None]], today: date) -> int:
    """Months covered by the union of the spans (each inclusive of both end months)."""
    now = today.year * 12 + today.month - 1
    ranges = sorted((_index(start), _index(end) if end else now) for start, end in spans if start)
    total, current_end = 0, -1
    for start, end in ranges:
        if end < start:
            continue
        start = max(start, current_end + 1)
        if end >= start:
            total += end - start + 1
            current_end = end
    return total


def load(raw: dict[str, Any] | None) -> Facts | None:
    if raw is None:
        return None
    try:
        return Facts.model_validate(raw)
    except ValueError:
        return None


_MONTHS = {m: i for i, m in enumerate(
    ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"], 1
)}  # fmt: skip
_SPAN = re.compile(
    r"^\s*([A-Za-z]{3})[a-z]*\.?\s+(\d{4})\s*[-\u2013\u2014to]+\s*(?:([A-Za-z]{3})[a-z]*\.?\s+(\d{4})|(present|current|now|date))\s*$",
    re.IGNORECASE,
)
_TECH_TITLE = re.compile(
    r"(?i)\b(developer|engineer|software|programmer|devops|automation|sre|it|ict|analyst|architect)\b"
)


def cv_career(cv_text: str, today: date) -> list[tuple[str, str, str | None]]:
    """(title line, start YYYY-MM, end YYYY-MM or None) for each dated role in the CV.

    A role is a line like "Automation Engineer | Example Bank Ltd" followed by a line such as
    "Dec 2024 \u2013 Present". Read by code so no model ever does date arithmetic."""
    lines = [ln.strip() for ln in cv_text.splitlines()]
    found: list[tuple[str, str, str | None]] = []
    for i, line in enumerate(lines):
        match = _SPAN.match(line)
        if not match or i == 0:
            continue
        start_month = _MONTHS.get(match.group(1).lower())
        if start_month is None:
            continue
        start = f"{match.group(2)}-{start_month:02d}"
        end: str | None = None
        if match.group(3):
            end_month = _MONTHS.get(match.group(3).lower())
            if end_month is None:
                continue
            end = f"{match.group(4)}-{end_month:02d}"
        title = next((ln for ln in reversed(lines[:i]) if ln), "")
        found.append((title, start, end))
    return found


def _years_months(months: int) -> str:
    years, rest = divmod(months, 12)
    return f"{years} years {rest} months" if years else f"{rest} months"


def experience_summary(cv_text: str, today: date) -> str | None:
    """Plain-text experience figures worked out from the dates in the CV (None if it has none)."""
    roles = cv_career(cv_text, today)
    if not roles:
        return None
    lines = []
    for title, start, end in roles:
        months = merged_months([(start, end)], today)
        lines.append(f"- {title}: {start} to {end or 'present'} = {_years_months(months)}")
    spans = [(start, end) for _, start, end in roles]
    tech = [(start, end) for title, start, end in roles if _TECH_TITLE.search(title)]
    out = ["\n".join(lines), f"Total working time, overlaps counted once: "
           f"{_years_months(merged_months(spans, today))}"]  # fmt: skip
    if tech:
        out.append(
            "All your experience in software, automation or IT-titled roles together (not time with any one tool): "
            f"{_years_months(merged_months(tech, today))}"
        )
    return "\n".join(out)

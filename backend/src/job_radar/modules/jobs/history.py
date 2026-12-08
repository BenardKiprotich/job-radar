"""What changed in a posting between the versions we saw (pure functions)."""

import difflib
from dataclasses import dataclass
from datetime import datetime
from typing import Literal

from job_radar.modules.jobs.models import Job, JobRevision

MAX_DIFF_LINES = 200
_FIELDS = ("title", "location", "employment_type", "salary_text", "expires_at")


@dataclass(frozen=True)
class FieldChange:
    field: str
    before: str | None
    after: str | None


@dataclass(frozen=True)
class DiffLine:
    op: Literal["+", "-", " "]
    text: str


@dataclass(frozen=True)
class Change:
    changed_at: datetime
    fields: list[FieldChange]
    description_diff: list[DiffLine]


@dataclass(frozen=True)
class Version:
    title: str
    location: str | None
    employment_type: str | None
    salary_text: str | None
    expires_at: datetime | None
    description_text: str


def _show(value: object) -> str | None:
    if value is None:
        return None
    return value.date().isoformat() if isinstance(value, datetime) else str(value)


def _version(row: Job | JobRevision) -> Version:
    return Version(
        title=row.title,
        location=row.location,
        employment_type=row.employment_type,
        salary_text=row.salary_text,
        expires_at=row.expires_at,
        description_text=row.description_text,
    )


def diff_lines(before: str, after: str) -> list[DiffLine]:
    lines: list[DiffLine] = []
    for line in difflib.unified_diff(before.splitlines(), after.splitlines(), lineterm="", n=1):
        if line.startswith(("---", "+++", "@@")):
            continue
        lines.append(DiffLine(op=line[0], text=line[1:]))  # type: ignore[arg-type]
    return lines[:MAX_DIFF_LINES]


def changes(job: Job, revisions: list[JobRevision]) -> list[Change]:
    """Changes between consecutive versions, newest first. `revisions` are oldest first."""
    versions = [_version(r) for r in revisions] + [_version(job)]
    out: list[Change] = []
    for i, revision in enumerate(revisions):
        old, new = versions[i], versions[i + 1]
        fields = [
            FieldChange(f, _show(getattr(old, f)), _show(getattr(new, f)))
            for f in _FIELDS
            if getattr(old, f) != getattr(new, f)
        ]
        description = (
            diff_lines(old.description_text, new.description_text)
            if old.description_text != new.description_text
            else []
        )
        if fields or description:
            out.append(Change(revision.recorded_at, fields, description))
    return list(reversed(out))

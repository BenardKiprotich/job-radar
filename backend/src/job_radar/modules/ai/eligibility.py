"""Decides whether you meet each requirement. Plain Python: the model only supplied the list.

A failed MANDATORY requirement is shown, never used to hide a job.
"""

import re
from datetime import date
from typing import Literal

from job_radar.modules.ai.facts import Facts, merged_months

Status = Literal["met", "partly_met", "not_met", "unverified"]

_ALIASES = {
    "js": "javascript", "ts": "typescript", "postgres": "postgresql", "k8s": "kubernetes",
    "node": "nodejs", "node.js": "nodejs", "springboot": "spring boot", "c#": "csharp",
    ".net": "dotnet", "golang": "go", "mongo": "mongodb", "ms sql": "sql server",
    "mssql": "sql server", "restful": "rest",
}  # fmt: skip
_FILLER = {"api", "apis", "development", "experience", "knowledge", "of", "in", "and", "framework"}
_LEVELS = (
    (5, r"\b(ph\.?d|doctorate|doctoral)\b"),
    (4, r"\b(master|msc|m\.sc|mba|postgraduate)\b"),
    (3, r"\b(bachelor|bsc|b\.sc|degree|undergraduate)\b"),
    (2, r"\bdiploma\b"),
    (1, r"\b(certificate|kcse|high school)\b"),
)


def _tokens(value: str) -> frozenset[str]:
    text = value.lower().strip()
    text = _ALIASES.get(text, text)
    words = [_ALIASES.get(w, w) for w in re.findall(r"[a-z0-9#+.]+", text)]
    words = [w.strip(".") for w in words]
    return frozenset(w for w in words if w and w not in _FILLER) or frozenset(words)


def same_thing(a: str, b: str) -> bool:
    """Equal after aliases, or one is made of the other's words ("REST API" ~ "REST")."""
    ta, tb = _tokens(a), _tokens(b)
    return bool(ta) and bool(tb) and (ta <= tb or tb <= ta)


def degree_level(text: str | None) -> int:
    lowered = (text or "").lower()
    return next((level for level, pattern in _LEVELS if re.search(pattern, lowered)), 0)


def _plural(n: int, unit: str) -> str:
    return f"{n} {unit}{'' if n == 1 else 's'}"


def _span_text(months: int) -> str:
    years, rest = divmod(months, 12)
    parts = [_plural(years, "year")] if years else []
    if rest or not years:
        parts.append(_plural(rest, "month"))
    return " ".join(parts)


def evaluate(
    kind_category: str,
    skill: str | None,
    years: int | None,
    text: str,
    facts: Facts | None,
    today: date,
) -> tuple[Status, str, int | None]:
    """(status, one-line reason, months of matching experience when it was measured)."""
    if kind_category == "education":
        need = degree_level(text)
        if facts is None or not facts.degree:
            return "unverified", "Add your qualification to My facts.", None
        have = degree_level(facts.degree)
        if need == 0 or have == 0:
            return "unverified", "Level not recognised; check it yourself.", None
        if have >= need:
            return (
                "met",
                f"Your qualification: {facts.degree}. The field of study is not checked.",
                None,
            )
        return "not_met", f"Asks for a higher level than {facts.degree}.", None
    if kind_category == "certification":
        if facts is None:
            return "unverified", "Add your certifications to My facts.", None
        wanted = skill or text
        if any(same_thing(wanted, c) or same_thing(text, c) for c in facts.certifications):
            return "met", "You list this certification.", None
        return "not_met", "Not among the certifications in My facts.", None
    if kind_category in {"skill", "experience"} and facts is not None and facts.jobs:
        if skill:
            spans = [
                (j.start, j.end)
                for j in facts.jobs
                if any(same_thing(skill, t) for t in [*j.technologies, *j.domains])
            ]
            label = skill
        else:
            # "N years of relevant experience" counts the jobs where you confirmed tools, so a
            # job with none (a branch or sales role, say) does not pad a technical requirement.
            # With no job tagged at all, every job is counted.
            technical = [j for j in facts.jobs if j.technologies]
            counted = technical or facts.jobs
            spans = [(j.start, j.end) for j in counted]
            label = (
                "your jobs where you confirmed tools (not specific to one skill)"
                if technical
                else "all your jobs together (none has tools listed in My facts)"
            )
        months = merged_months(spans, today)
        if years:
            need = years * 12
            if months >= need:
                return (
                    "met",
                    f"{_span_text(months)} of {label}; asks for {_plural(years, 'year')}.",
                    months,
                )
            if months > 0:
                return (
                    "partly_met",
                    f"{_span_text(months)} of {label}; asks for {_plural(years, 'year')}.",
                    months,
                )
            return "not_met", f"No job in My facts is tagged {label}.", 0
        if months > 0:
            return "met", f"You used it for {_span_text(months)}.", months
        return "not_met", f"Not among the technologies you confirmed ({label}).", 0
    if kind_category in {"skill", "experience"}:
        return "unverified", "Fill in My facts so experience can be counted.", None
    return "unverified", "For you to judge.", None

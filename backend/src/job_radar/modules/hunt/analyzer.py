"""Scores one job against the hunt profile. Pure functions: no database, no HTTP.

Everything returned can be explained in a sentence (see `reasons`); nothing is guessed:
values a posting does not state stay "not stated" and salary/deadline are never invented.
"""

import re
from dataclasses import dataclass, field
from datetime import datetime, timedelta

from job_radar.modules.hunt.experience import experience_years, seniority
from job_radar.modules.hunt.profile import Profile
from job_radar.modules.jobs.enrich import extract_salary, infer_city
from job_radar.modules.stats.skills import classify_mentions


@dataclass(frozen=True)
class JobFacts:
    title: str
    location: str | None
    is_remote: bool
    is_kenya: bool
    employment_type: str | None
    description: str
    salary_text: str | None
    posted_at: datetime | None
    expires_at: datetime | None
    last_seen_at: datetime


@dataclass
class Analysis:
    category_id: int | None = None
    category_name: str | None = None
    score: int = 0
    reasons: list[str] = field(default_factory=list)
    stack: list[str] = field(default_factory=list)
    flags: list[str] = field(default_factory=list)
    filtered_reason: str | None = None
    arrangement: str = "not stated"
    employment_class: str = "not stated"
    location_tier: str = "outside Kenya"
    salary: str | None = None
    verification: str = "unverified"
    verification_reason: str = ""
    days_left: int | None = None
    # (skill, "required" | "advantage", is it one of your priority technologies)
    skills: list[tuple[str, str, bool]] = field(default_factory=list)
    city: str | None = None
    experience_years: int | None = None
    seniority: str = "not stated"


def _any(patterns: list[re.Pattern[str]], text: str) -> re.Match[str] | None:
    for pattern in patterns:
        match = pattern.search(text)
        if match:
            return match
    return None


def detect_stack(profile: Profile, text: str) -> tuple[list[str], list[str]]:
    """(priority technologies found, other technologies found)."""
    priority = [n for n, ps in profile.priority_tech.items() if _any(ps, text)]
    other = [n for n, ps in profile.other_tech.items() if _any(ps, text)]
    return priority, other


def _employment_class(profile: Profile, facts: JobFacts) -> str:
    field_text = f"{facts.employment_type or ''} {facts.title}"
    if _any(profile.contract_field, field_text) or _any(profile.contract_text, facts.description):
        return "contract / short-term"
    if _any(profile.permanent, f"{facts.employment_type or ''} {facts.description}"):
        return "permanent / full-time"
    return "not stated"


def _arrangement(profile: Profile, facts: JobFacts) -> str:
    text = f"{facts.title} {facts.location or ''} {facts.employment_type or ''} {facts.description}"
    if _any(profile.hybrid, text):
        return "hybrid"
    if _any(profile.on_site, text):
        return "on-site"
    if facts.is_remote or _any(profile.remote_only, text):
        return "remote"
    return "not stated"


def analyze(facts: JobFacts, profile: Profile, now: datetime) -> Analysis:
    a = Analysis()
    title, text = facts.title, f"{facts.title}\n{facts.description}"

    # --- group: title decides; otherwise requirements can still qualify a job -------------
    priority, other = detect_stack(profile, text)
    a.stack = priority + [t for t in other if t not in priority]
    hits = [c for c in profile.categories if _any(c.title, title)]
    base = 0
    if hits:
        best = min(hits, key=lambda c: c.id if c.id != 6 else 99)  # specific groups win over 6
        a.category_id, a.category_name = best.id, best.name
        matched = _any(best.title, title)
        base = 50 if best.id != 6 else 35
        a.reasons.append(f"Title matches {best.name} (“{matched.group(0) if matched else title}”)")
    elif len(priority) >= 3:
        a.category_id, a.category_name = 6, next(c.name for c in profile.categories if c.id == 6)
        base = 25
        a.reasons.append("Requirements mention " + ", ".join(priority[:5]))
    if a.category_id is not None and priority and hits:
        a.reasons.append("Mentions " + ", ".join(priority[:6]))
    # Tech mentions only matter once a role group matched; otherwise just a tie-breaker.
    a.score = base + (min(len(priority) * 6, 30) if base else min(len(priority), 3))

    # --- skills: what it asks for, and which of those are on your priority list ------------------
    catalog = {**profile.priority_tech, **profile.other_tech, **profile.business_tech}
    mentions = classify_mentions(title, facts.description, catalog, profile.advantage)
    a.skills = sorted(
        ((name, level, name in profile.priority_tech) for name, level in mentions.items()),
        key=lambda s: (not s[2], s[1] != "required", s[0]),
    )

    # --- how senior ---------------------------------------------------------------------------
    a.experience_years = experience_years(facts.description)
    a.seniority = seniority(title, a.experience_years)

    # --- where -----------------------------------------------------------------------------
    location = facts.location or ""
    if facts.is_kenya:
        a.city = "Nairobi" if profile.nairobi.search(location) else None
        stated_in_text = False
        if a.city is None:
            a.city = infer_city(location, facts.description, title)
            stated_in_text = a.city is not None and a.city.lower() not in location.lower()
    if facts.is_kenya and a.city == "Nairobi":
        a.location_tier, a.score = "Nairobi", a.score + 10
        a.reasons.append("Nairobi (stated in the posting text)" if stated_in_text else "Nairobi")
    elif facts.is_kenya:
        a.location_tier, a.score = "Kenya", a.score + 5
        if a.city:
            a.reasons.append(
                f"Kenya ({a.city}" + (", stated in the posting text)" if stated_in_text else ")")
            )
        else:
            a.reasons.append("Kenya" + (f" ({location})" if location else ""))

    # --- how: arrangement, employment, salary ----------------------------------------------
    a.arrangement = _arrangement(profile, facts)
    a.employment_class = _employment_class(profile, facts)
    if a.arrangement in ("on-site", "hybrid"):
        a.score += 5
        a.reasons.append(a.arrangement.capitalize())
    elif a.arrangement == "not stated":
        a.flags.append("work arrangement not stated")
    if a.employment_class == "permanent / full-time":
        a.score += 5
        a.reasons.append("Permanent / full-time stated")
    elif a.employment_class == "not stated":
        a.flags.append("employment type not stated")
    a.salary = facts.salary_text or (extract_salary(text))

    # --- exclusions: first reason wins, the rest stay as flags --------------------------------
    frontend = bool(_any(profile.frontend_title, title))
    backend_in_title = bool(_any(profile.categories[0].title, title))
    problems: list[str] = []
    if not facts.is_kenya:
        problems.append("Outside Kenya")
    if a.employment_class == "contract / short-term":
        problems.append("Contract / short-term / internship")
    if a.arrangement == "remote":
        if facts.is_kenya:
            a.flags.append("remote (Kenya-based)")  # doable from Nairobi: keep it
        else:
            problems.append("Remote-only")
    if frontend and not backend_in_title:
        problems.append("Frontend / React focused")
    elif "React" in a.stack and "Java" not in a.stack:
        a.flags.append("mentions React")
        a.score -= 10
    a.filtered_reason = problems[0] if problems else None
    a.flags.extend(problems[1:])

    # --- is it still open? -----------------------------------------------------------------
    today = now.replace(hour=0, minute=0, second=0, microsecond=0)
    if facts.expires_at is not None:
        a.days_left = (facts.expires_at - today).days
        if a.days_left <= 7:
            a.flags.append("closing soon")
            a.reasons.append(
                "Closes "
                + (
                    "today"
                    if a.days_left == 0
                    else "tomorrow"
                    if a.days_left == 1
                    else f"in {a.days_left} days"
                )
            )
    recent = now - facts.last_seen_at <= timedelta(days=profile.recently_seen_days)
    old = facts.posted_at is not None and now - facts.posted_at > timedelta(
        days=profile.max_age_without_deadline_days
    )
    if not recent:
        a.verification_reason = "Not seen on the employer's page in the last "
        a.verification_reason += f"{profile.recently_seen_days} days"
    elif facts.expires_at is None and facts.posted_at is None:
        a.verification_reason = "No deadline or posting date published"
    elif facts.expires_at is None and old:
        a.verification_reason = "No deadline published and posted over "
        a.verification_reason += f"{profile.max_age_without_deadline_days} days ago"
    else:
        a.verification = "confirmed"
        a.verification_reason = (
            "Listed on the employer's page; deadline in the future"
            if facts.expires_at is not None
            else "Listed on the employer's page; no deadline published"
        )
    a.score = max(0, min(100, a.score))
    return a


def role_group_of_title(profile: Profile, title: str) -> int | None:
    """Role group a title belongs to, or None. Specific groups win over group 6."""
    hits = [c for c in profile.categories if _any(c.title, title)]
    if not hits:
        return None
    return min(hits, key=lambda c: c.id if c.id != 6 else 99).id

"""Builds the job-hunt view: analyses every live job and attaches your decisions."""

import re
from datetime import datetime, timedelta
from functools import lru_cache
from pathlib import Path
from typing import Any

from sqlalchemy.orm import Session

from job_radar.modules.hunt import cv as cv_module
from job_radar.modules.hunt import howto, previous, repository
from job_radar.modules.hunt.analyzer import JobFacts, analyze, detect_stack, role_group_of_title
from job_radar.modules.hunt.calendar import CalendarEvent, build_ics
from job_radar.modules.hunt.learning import Taste, taste_from
from job_radar.modules.hunt.models import LIKED, PIPELINE, DecisionType, JobDecision
from job_radar.modules.hunt.mutes import Mutes
from job_radar.modules.hunt.profile import DEFAULT_PROFILE, Profile, load_profile, load_profile_text
from job_radar.modules.hunt.schemas import (
    ChecklistItem,
    Contact,
    CvMatch,
    DecisionIn,
    DecisionOut,
    HuntCategory,
    HuntJob,
    HuntResponse,
    Interview,
    JobSkill,
    PreviousApplication,
    StageEvent,
    TrackedJob,
    TrackerResponse,
    WeeklyReview,
    WeekStats,
)
from job_radar.modules.jobs import service as jobs_service
from job_radar.modules.jobs.models import Job, JobStatus
from job_radar.modules.jobs.roles import RoleMatcher
from job_radar.shared import preferences as prefs
from job_radar.shared.exceptions import NotFoundError
from job_radar.shared.utils import utcnow


@lru_cache
def get_profile(path: Path | None) -> Profile:
    return load_profile(path)


@lru_cache(maxsize=8)
def _profile_from_text(text: str) -> Profile:
    return load_profile_text(text)


def effective_profile(db: Session, path: Path | None) -> Profile:
    """Your saved profile (editable in the UI) if there is one, else the packaged/default file."""
    custom = prefs.hunt_profile_toml(db)
    return _profile_from_text(custom) if custom is not None else get_profile(path)


def default_profile_text(path: Path | None) -> str:
    return (path or DEFAULT_PROFILE).read_text(encoding="utf-8")


def validate_profile_text(text: str) -> None:
    load_profile_text(text)


# Jobs the Jobs page flags as "your role" (JOBRADAR_ROLE_KEYWORDS / Settings) that fit none of
# the profile's role groups still belong in the hunt, in a group of their own.
KEYWORD_GROUP = HuntCategory(id=99, name="Matches your role keywords")
KEYWORD_GROUP_BASE = 20


def _hunt_job(
    job: Job,
    profile: Profile,
    now: datetime,
    decision: JobDecision | None,
    taste: Taste,
    mutes: Mutes | None = None,
    cv: frozenset[str] | None = None,
    role_matcher: RoleMatcher | None = None,
    priors: list[previous.Prior] | None = None,
) -> HuntJob:
    """Analyses one job against the profile and attaches your decision."""
    a = analyze(
        JobFacts(
            title=job.title,
            location=job.location,
            is_remote=job.is_remote,
            is_kenya=job.is_kenya,
            employment_type=job.employment_type,
            description=job.description_text,
            salary_text=job.salary_text,
            posted_at=job.posted_at,
            expires_at=job.expires_at,
            last_seen_at=job.last_seen_at,
        ),
        profile,
        now,
    )
    score, reasons = a.score, a.reasons
    if a.category_id is None and role_matcher is not None and role_matcher.matches(job.title):
        # The Jobs page flags it "your role": keep both pages in agreement.
        a.category_id, a.category_name = KEYWORD_GROUP.id, KEYWORD_GROUP.name
        score = min(100, score + KEYWORD_GROUP_BASE)
        reasons = [*reasons, "Title matches your role keywords"]
    muted = mutes.reason(job.employer_id, job.title) if mutes else None
    filtered = muted or a.filtered_reason
    if decision is not None and decision.decision in LIKED and filtered:
        # You saved / applied to it anyway: your call overrides the rule, and says which one.
        reasons = [*reasons, f"You kept this although it was filtered out ({filtered})"]
        filtered = None
    if decision is None and taste:
        delta, extra = taste.adjust(job.title)
        score, reasons = max(0, min(100, score + delta)), [*reasons, *extra]
    return HuntJob(
        job_id=job.id,
        employer_id=job.employer_id,
        employer_name=job.employer.name,
        title=job.title,
        location=job.location,
        location_tier=a.location_tier,
        arrangement=a.arrangement,
        employment_class=a.employment_class,
        salary=a.salary,
        posted_at=job.posted_at,
        expires_at=job.expires_at,
        days_left=a.days_left,
        apply_url=job.url,
        category_id=a.category_id,
        category_name=a.category_name,
        score=score,
        reasons=reasons,
        stack=a.stack,
        skills=[JobSkill(name=n, level=lv, yours=y) for n, lv, y in a.skills],
        first_seen_at=job.first_seen_at,
        experience_years=a.experience_years,
        seniority=a.seniority,
        cv_match=_cv_match(a.skills, cv),
        flags=a.flags,
        filtered_reason=filtered,
        verification=a.verification,
        verification_reason=a.verification_reason,
        duplicates=0,
        decision=decision.decision if decision else None,
        note=decision.note if decision else None,
        previous_application=_previous(priors, job) if decision is None else None,
        apply_email=howto.apply_email(job.description_text),
        apply_subject=howto.apply_subject(job.description_text),
    )


def _previous(priors: list[previous.Prior] | None, job: Job) -> PreviousApplication | None:
    """An earlier application at this employer for a near-identical title (a repost)."""
    prior = previous.find_prior(priors or [], job.employer_id, job.external_id, job.title)
    if prior is None:
        return None
    return PreviousApplication(
        title=prior.title,
        stage=prior.stage,
        applied_on=prior.applied_on,
        updated_on=prior.updated_on,
    )


def _priors(db: Session) -> list[previous.Prior]:
    return [
        previous.build_prior(employer_id, external_id, title, stage, history)
        for employer_id, external_id, title, stage, history in repository.application_history(db)
    ]


def _cv_match(skills: list[tuple[str, str, bool]], cv: frozenset[str] | None) -> CvMatch | None:
    if cv is None:
        return None
    score, matched, missing = cv_module.match([(n, lv) for n, lv, _ in skills], cv)
    return CvMatch(score=score, matched=matched, missing=missing)


def _catalog(profile: Profile) -> dict[str, list[re.Pattern[str]]]:
    return {**profile.priority_tech, **profile.other_tech, **profile.business_tech}


def cv_skill_names(db: Session, profile_path: Path | None, text: str) -> list[str]:
    """Skills of your hunt profile that the CV text mentions (profile order)."""
    have = cv_module.cv_skills(text, _catalog(effective_profile(db, profile_path)))
    return [name for name in _catalog(effective_profile(db, profile_path)) if name in have]


def _mutes(db: Session) -> Mutes:
    return Mutes(frozenset(prefs.muted_employer_ids(db)), tuple(prefs.muted_title_words(db)))


def _cv_skills(db: Session, profile: Profile) -> frozenset[str] | None:
    text = prefs.cv_text(db)
    return cv_module.cv_skills(text, _catalog(profile)) if text else None


def build_hunt(db: Session, profile_path: Path | None) -> HuntResponse:
    profile = effective_profile(db, profile_path)
    now = utcnow()
    decisions = repository.all_decisions(db)
    taste = taste_from(repository.decided_titles(db))
    mutes, cv = _mutes(db), _cv_skills(db, profile)
    items: list[HuntJob] = []
    groups: dict[tuple[int, str, str], list[int]] = {}
    matcher = RoleMatcher(prefs.role_keywords(db))
    priors = _priors(db)
    for job in jobs_service.list_live_jobs(db):
        groups.setdefault(_dup_key(job), []).append(job.id)
        decision = decisions.get((job.employer_id, job.external_id))
        items.append(_hunt_job(job, profile, now, decision, taste, mutes, cv, matcher, priors))
    items = _fold_duplicates(items, groups)
    # Best fit first; among equals, the soonest deadline, then the newest posting.
    items.sort(
        key=lambda j: (-j.score, j.days_left if j.days_left is not None else 9999, -j.job_id)
    )
    return HuntResponse(
        generated_at=now,
        total=len(items),
        categories=[HuntCategory(id=c.id, name=c.name) for c in profile.categories]
        + [KEYWORD_GROUP],
        priority_stack=list(profile.priority_tech),
        items=items,
    )


def get_hunt_job(db: Session, profile_path: Path | None, job_id: int) -> HuntJob:
    """The analysis of a single live job (404 when it is unknown, closed or expired)."""
    jobs_service.get_job(db, job_id)  # raises NotFoundError for anything not live
    job = jobs_service.get_job_entity(db, job_id)
    profile = effective_profile(db, profile_path)
    return _hunt_job(
        job,
        profile,
        utcnow(),
        repository.get(db, job.employer_id, job.external_id),
        taste_from(repository.decided_titles(db)),
        _mutes(db),
        _cv_skills(db, profile),
        RoleMatcher(prefs.role_keywords(db)),
        _priors(db),
    )


def _dup_key(job: Job) -> tuple[int, str, str]:
    """Same employer, title and place = the same vacancy posted more than once."""
    return (job.employer_id, job.normalized_title, (job.location or "").strip().lower())


def _fold_duplicates(
    items: list[HuntJob], groups: dict[tuple[int, str, str], list[int]]
) -> list[HuntJob]:
    """Keeps one posting per vacancy: the one you decided on, else the newest."""
    by_id = {i.job_id: i for i in items}
    keep: list[HuntJob] = []
    for ids in groups.values():
        members = [by_id[i] for i in ids]
        best = max(members, key=lambda m: (m.decision is not None, m.job_id))
        keep.append(best.model_copy(update={"duplicates": len(members) - 1}))
    return keep


def set_decision(db: Session, data: DecisionIn) -> DecisionOut:
    job = jobs_service.get_job_entity(db, data.job_id)
    follow_up_on = data.follow_up_on
    if "follow_up_on" not in data.model_fields_set:  # omitted: keep the reminder you set earlier
        previous = repository.get(db, job.employer_id, job.external_id)
        follow_up_on = previous.follow_up_on if previous else None
    details: dict[str, list[dict[str, Any]]] = {
        key: [item.model_dump(mode="json") for item in getattr(data, key)]
        for key in ("contacts", "interviews", "checklist")
        if key in data.model_fields_set and getattr(data, key) is not None
    }
    row = repository.upsert(
        db, job.employer_id, job.external_id, data.decision, data.note, follow_up_on, details
    )
    db.commit()
    return DecisionOut(
        job_id=job.id,
        decision=row.decision,
        note=row.note,
        follow_up_on=row.follow_up_on,
        contacts=[Contact(**c) for c in row.contacts],
        interviews=[Interview(**i) for i in row.interviews],
        checklist=[ChecklistItem(**c) for c in row.checklist],
    )


def tracker(db: Session, *, include_ruled_out: bool = False) -> TrackerResponse:
    now = utcnow()
    today = now.replace(hour=0, minute=0, second=0, microsecond=0)
    items: list[TrackedJob] = []
    for decision, job in repository.tracked(db, include_ruled_out=include_ruled_out):
        events = [
            StageEvent(stage=DecisionType(e["stage"]), at=datetime.fromisoformat(e["at"]))
            for e in decision.history
        ]
        expired = job.expires_at is not None and job.expires_at < today
        items.append(
            TrackedJob(
                job_id=job.id,
                employer_id=job.employer_id,
                employer_name=job.employer.name,
                title=job.title,
                location=job.location,
                url=job.url,
                decision=decision.decision,
                note=decision.note,
                follow_up_on=decision.follow_up_on,
                is_live=job.status == JobStatus.open and not expired,
                expires_at=job.expires_at,
                closed_at=job.closed_at,
                days_left=None if job.expires_at is None else max(0, (job.expires_at - today).days),
                stage_changed_at=events[-1].at if events else decision.updated_at,
                history=events,
                contacts=[Contact(**c) for c in decision.contacts],
                interviews=[Interview(**i) for i in decision.interviews],
                checklist=[ChecklistItem(**c) for c in decision.checklist],
            )
        )
    items.sort(key=lambda t: t.stage_changed_at, reverse=True)
    return TrackerResponse(generated_at=now, stages=list(PIPELINE), items=items)


def calendar_ics(db: Session) -> str:
    """Deadlines of saved / applied / interview jobs and your follow-up days, as an .ics file."""
    now = utcnow()
    today = now.date()
    events: list[CalendarEvent] = []
    for t in tracker(db).items:
        if t.decision not in (DecisionType.saved, DecisionType.applied, DecisionType.interview):
            continue
        if t.is_live and t.expires_at is not None and t.expires_at.date() >= today:
            events.append(
                CalendarEvent(
                    uid=f"job-{t.job_id}-deadline",
                    day=t.expires_at.date(),
                    summary=f"Deadline: {t.title} ({t.employer_name})",
                    description=f"Stage: {t.decision.value}. {t.note or ''}".strip(),
                    url=t.url,
                )
            )
        for interview in t.interviews:
            if interview.at >= now:
                events.append(
                    CalendarEvent(
                        uid=f"job-{t.job_id}-interview-{int(interview.at.timestamp())}",
                        day=interview.at.date(),
                        start=interview.at,
                        summary=f"Interview: {t.title} ({t.employer_name}) - {interview.kind}",
                        description=interview.notes or "",
                        url=t.url,
                    )
                )
        if t.follow_up_on is not None:
            events.append(
                CalendarEvent(
                    uid=f"job-{t.job_id}-follow-up",
                    day=t.follow_up_on,
                    summary=f"Follow up: {t.title} ({t.employer_name})",
                    description=t.note or "",
                    url=t.url,
                )
            )
    return build_ics(events, now)


def _bucket_week(at: datetime, week_start: datetime) -> str | None:
    if at >= week_start:
        return "this"
    if at >= week_start - timedelta(days=7):
        return "last"
    return None


_STAGE_FIELD = {
    DecisionType.saved: "saved",
    DecisionType.applied: "applied",
    DecisionType.interview: "interviews",
    DecisionType.offer: "offers",
    DecisionType.rejected: "rejected",
}


def weekly_review(db: Session, profile_path: Path | None) -> WeeklyReview:
    """What you did and what turned up this week compared with last week (Monday start, UTC)."""
    now = utcnow()
    today = now.replace(hour=0, minute=0, second=0, microsecond=0)
    week_start = today - timedelta(days=today.weekday())
    counts = {
        "this": dict.fromkeys(WeekStats.model_fields, 0),
        "last": dict.fromkeys(WeekStats.model_fields, 0),
    }

    for item in tracker(db).items:
        events = item.history or [StageEvent(stage=item.decision, at=item.stage_changed_at)]
        for event in events:
            bucket, field = _bucket_week(event.at, week_start), _STAGE_FIELD.get(event.stage)
            if bucket and field:
                counts[bucket][field] += 1
    for job in build_hunt(db, profile_path).items:
        bucket = _bucket_week(job.first_seen_at, week_start)
        if bucket and job.filtered_reason is None and job.category_id is not None:
            counts[bucket]["new_matches"] += 1
    return WeeklyReview(
        week_start=week_start,
        this_week=WeekStats(**counts["this"]),
        last_week=WeekStats(**counts["last"]),
    )


def clear_decision(db: Session, job_id: int) -> None:
    job = jobs_service.get_job_entity(db, job_id)
    row = repository.get(db, job.employer_id, job.external_id)
    if row is None:
        raise NotFoundError(f"No decision stored for job {job_id}")
    repository.delete(db, row)
    db.commit()


def skill_catalog(profile: Profile) -> dict[str, list[re.Pattern[str]]]:
    """Every technology / tool the summary can count: priority, other and business tools."""
    return {**profile.priority_tech, **profile.other_tech, **profile.business_tech}


def advantage_patterns(profile: Profile) -> list[re.Pattern[str]]:
    return profile.advantage


def is_role_group_job(title: str, description: str, profile: Profile) -> bool:
    """Same rule as the hunt page: a title in one of your role groups, or requirements that
    mention at least three of your priority technologies."""
    if role_group_of_title(profile, title) is not None:
        return True
    priority, _ = detect_stack(profile, f"{title}\n{description}")
    return len(priority) >= 3


def count_decisions(db: Session, keys: list[tuple[int, str]] | None = None) -> int:
    """Decisions for the given (employer_id, external_id) keys, or every decision."""
    return repository.count_all(db) if keys is None else repository.count_for_keys(db, keys)


def delete_decisions(db: Session, keys: list[tuple[int, str]] | None = None) -> int:
    return repository.delete_all(db) if keys is None else repository.delete_for_keys(db, keys)


__all__ = [
    "DecisionType",
    "advantage_patterns",
    "build_hunt",
    "calendar_ics",
    "clear_decision",
    "count_decisions",
    "cv_skill_names",
    "default_profile_text",
    "delete_decisions",
    "effective_profile",
    "get_hunt_job",
    "is_role_group_job",
    "set_decision",
    "skill_catalog",
    "tracker",
    "validate_profile_text",
    "weekly_review",
]

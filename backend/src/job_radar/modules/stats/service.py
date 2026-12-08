from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path
from statistics import median
from typing import Any, Literal

from sqlalchemy import select
from sqlalchemy.orm import Session

from job_radar.modules.employers.models import Employer
from job_radar.modules.hunt import service as hunt_service
from job_radar.modules.hunt.models import DecisionType, JobDecision
from job_radar.modules.jobs.roles import RoleMatcher, postgres_pattern
from job_radar.modules.stats import repository
from job_radar.modules.stats import skills as skills_rules
from job_radar.modules.stats.schemas import (
    EmployerCount,
    EmployerOutcome,
    EmployerTrend,
    FunnelOut,
    FunnelStage,
    PostingBucket,
    SkillCount,
    SkillsSummary,
    StatsSeries,
    SummaryOut,
    TimeToClose,
    TitleCount,
    TrendsOut,
    WeekCount,
)
from job_radar.shared.exceptions import BadRequestError
from job_radar.shared.schemas import Region
from job_radar.shared.utils import ensure_utc, utcnow

DEFAULT_RANGE_DAYS = 30
Interval = Literal["day", "week"]


@dataclass(frozen=True)
class DateRange:
    start: datetime
    end: datetime
    region: Region | None = None


def resolve_range(
    start: datetime | None, end: datetime | None, region: Region | None = None
) -> DateRange:
    """Defaults to the last 30 days; naive datetimes are treated as UTC."""
    resolved_end = ensure_utc(end) if end else utcnow()
    resolved_start = (
        ensure_utc(start) if start else resolved_end - timedelta(days=DEFAULT_RANGE_DAYS)
    )
    if resolved_start > resolved_end:
        raise BadRequestError("'from' must not be after 'to'.")
    return DateRange(resolved_start, resolved_end, region)


def top_titles(
    db: Session,
    r: DateRange,
    limit: int,
    role_keywords: Sequence[str] = (),
    role_first: bool = True,
) -> StatsSeries[TitleCount]:
    pattern = postgres_pattern(role_keywords) if role_first else None
    rows = repository.top_titles(db, r.start, r.end, r.region, limit, pattern)
    matcher = RoleMatcher(role_keywords)
    items = [TitleCount(title=t, count=n, role_match=matcher.matches(t)) for t, n in rows]
    return StatsSeries(from_=r.start, to=r.end, items=items)


def top_employers(db: Session, r: DateRange, limit: int) -> StatsSeries[EmployerCount]:
    rows = repository.top_employers(db, r.start, r.end, r.region, limit)
    items = [EmployerCount(employer_id=i, employer_name=name, count=n) for i, name, n in rows]
    return StatsSeries(from_=r.start, to=r.end, items=items)


def _bucket_start(value: datetime, interval: Interval) -> datetime:
    day = value.replace(hour=0, minute=0, second=0, microsecond=0)
    return day - timedelta(days=day.weekday()) if interval == "week" else day


def postings_over_time(db: Session, r: DateRange, interval: Interval) -> StatsSeries[PostingBucket]:
    counts = {
        ensure_utc(bucket): n
        for bucket, n in repository.postings_per_bucket(
            db, r.start, r.end, r.region, interval
        ).items()
    }
    step = timedelta(weeks=1) if interval == "week" else timedelta(days=1)
    items: list[PostingBucket] = []
    cursor = _bucket_start(r.start, interval)
    while cursor <= r.end:  # zero-filled so charts get a continuous series
        items.append(PostingBucket(bucket_start=cursor, count=counts.get(cursor, 0)))
        cursor += step
    return StatsSeries(from_=r.start, to=r.end, items=items)


def trends(db: Session, weeks: int, region: Region | None, top_employers: int = 8) -> TrendsOut:
    """Weekly new vs closed postings, overall and for the busiest employers."""
    first = _bucket_start(utcnow(), "week") - timedelta(weeks=weeks - 1)
    starts = [first + timedelta(weeks=i) for i in range(weeks)]
    new = repository.weekly_new(db, first, region)
    closed = {ensure_utc(w): n for w, n in repository.weekly_closed(db, first, region).items()}

    per_employer: dict[int, tuple[str, list[int]]] = {}
    totals = [0] * weeks
    for (employer_id, name, week), n in new.items():
        idx = (ensure_utc(week) - first).days // 7
        if not 0 <= idx < weeks:
            continue
        totals[idx] += n
        per_employer.setdefault(employer_id, (name, [0] * weeks))[1][idx] += n
    ranked = sorted(per_employer.items(), key=lambda kv: (-sum(kv[1][1]), kv[1][0]))
    return TrendsOut(
        weeks=starts,
        new_per_week=totals,
        closed_per_week=[closed.get(s, 0) for s in starts],
        employers=[
            EmployerTrend(
                employer_id=eid, employer_name=name, total=sum(counts), new_per_week=counts
            )
            for eid, (name, counts) in ranked[:top_employers]
        ],
    )


def time_to_close(db: Session, region: Region | None, min_jobs: int = 3) -> list[TimeToClose]:
    return [
        TimeToClose(employer_id=i, employer_name=n, closed_jobs=c, median_days=round(m, 1))
        for i, n, c, m in repository.time_to_close(db, min_jobs, region)
    ]


def skills(
    db: Session,
    r: DateRange,
    *,
    profile_path: Path | None,
    extra_keywords: Sequence[str],
    scope: str,
    limit: int,
) -> SkillsSummary:
    profile = hunt_service.effective_profile(db, profile_path)
    catalog = hunt_service.skill_catalog(profile)
    catalog = {**catalog, **skills_rules.extra_keyword_patterns(extra_keywords, catalog)}
    jobs = repository.live_texts(db, r.start, r.end, r.region)
    if scope == "roles":
        jobs = [j for j in jobs if hunt_service.is_role_group_job(j[0], j[1], profile)]
    tallies = skills_rules.tally(jobs, catalog, hunt_service.advantage_patterns(profile))
    considered = len(jobs)
    ranked = sorted(tallies.items(), key=lambda kv: (-kv[1].total, kv[0]))[:limit]
    return SkillsSummary(
        from_=r.start,
        to=r.end,
        scope=scope,
        jobs_considered=considered,
        jobs_without_description=sum(1 for _, d in jobs if len(d.strip()) < 40),
        items=[
            SkillCount(
                skill=name,
                count=t.total,
                required_count=t.required,
                advantage_count=t.advantage,
                share=round(t.total / considered, 3) if considered else 0.0,
            )
            for name, t in ranked
        ],
    )


def summary(db: Session) -> SummaryOut:
    midnight = utcnow().replace(hour=0, minute=0, second=0, microsecond=0)
    return SummaryOut(
        open_jobs=repository.count_open_jobs(db),
        new_today=repository.count_first_seen_since(db, midnight),
        kenya_open_jobs=repository.count_open_jobs(db, "kenya"),
        kenya_new_today=repository.count_first_seen_since(db, midnight, "kenya"),
        closed_today=repository.count_closed_since(db, midnight),
        employers_count=repository.count_active_employers(db),
        last_successful_run_at=repository.last_successful_run_at(db),
    )


# ---- application funnel ---------------------------------------------------------------------

_LATER = ("interview", "offer", "rejected")


def _when(event: dict[str, Any]) -> datetime | None:
    try:
        return datetime.fromisoformat(str(event["at"]))
    except (KeyError, ValueError):
        return None


def funnel(db: Session) -> FunnelOut:
    """Applied -> interview -> offer from the stage history you recorded in the tracker."""
    rows = db.execute(
        select(JobDecision, Employer)
        .join(Employer, Employer.id == JobDecision.employer_id)
        .order_by(JobDecision.id)
    ).all()
    per: dict[int, dict[str, Any]] = {}
    totals = {"applied": 0, "interview": 0, "offer": 0, "rejected": 0, "waiting": 0}
    saved = ruled_out = 0
    waits: list[float] = []
    weeks: dict[datetime, int] = {}
    for decision, employer in rows:
        if decision.decision == DecisionType.ruled_out:
            ruled_out += 1
            continue
        history = [(e.get("stage"), _when(e)) for e in decision.history or []]
        stages = {stage for stage, _ in history} | {decision.decision.value}
        if decision.decision == DecisionType.saved and "applied" not in stages:
            saved += 1
            continue
        if not stages & {"applied", "interview", "offer", "rejected"}:
            continue
        applied_at = next((at for stage, at in history if stage == "applied" and at), None)
        later_at = next(
            (
                at
                for stage, at in history
                if stage in _LATER and at and applied_at and at >= applied_at
            ),
            None,
        )
        reached = {s for s in ("interview", "offer", "rejected") if s in stages}
        entry = per.setdefault(
            employer.id,
            {"name": employer.name, "applications": 0, "interviews": 0, "offers": 0,
             "rejections": 0, "waiting": 0, "waits": []},
        )  # fmt: skip
        entry["applications"] += 1
        totals["applied"] += 1
        for stage in ("interview", "offer", "rejected"):
            if stage in reached:
                totals[stage] += 1
        entry["interviews"] += "interview" in reached or "offer" in reached
        entry["offers"] += "offer" in reached
        entry["rejections"] += "rejected" in reached
        if not reached:
            entry["waiting"] += 1
            totals["waiting"] += 1
        if applied_at and later_at:
            days = (later_at - applied_at).total_seconds() / 86400
            waits.append(days)
            entry["waits"].append(days)
        if applied_at:
            monday = (applied_at - timedelta(days=applied_at.weekday())).replace(
                hour=0, minute=0, second=0, microsecond=0
            )
            weeks[monday] = weeks.get(monday, 0) + 1
    interviews = sum(e["interviews"] for e in per.values())  # an offer implies an interview
    offers = totals["offer"]
    applied = totals["applied"]

    def rate(part: int, whole: int) -> float | None:
        return round(part / whole, 3) if whole else None

    this_monday = utcnow().replace(hour=0, minute=0, second=0, microsecond=0)
    this_monday -= timedelta(days=this_monday.weekday())
    weekly = [
        WeekCount(week_start=start, applications=weeks.get(start, 0))
        for start in (this_monday - timedelta(weeks=n) for n in range(11, -1, -1))
    ]
    by_employer = sorted(
        (
            EmployerOutcome(
                employer_id=employer_id,
                employer_name=e["name"],
                applications=e["applications"],
                interviews=e["interviews"],
                offers=e["offers"],
                rejections=e["rejections"],
                waiting=e["waiting"],
                median_days_to_response=round(median(e["waits"]), 1) if e["waits"] else None,
            )
            for employer_id, e in per.items()
        ),
        key=lambda o: (-o.applications, o.employer_name),
    )
    return FunnelOut(
        applications=applied,
        stages=[
            FunnelStage(stage="applied", count=applied, rate_from_previous=None),
            FunnelStage(
                stage="interview", count=interviews, rate_from_previous=rate(interviews, applied)
            ),
            FunnelStage(stage="offer", count=offers, rate_from_previous=rate(offers, interviews)),
        ],
        rejected=totals["rejected"],
        waiting=totals["waiting"],
        median_days_to_response=round(median(waits), 1) if waits else None,
        saved=saved,
        ruled_out=ruled_out,
        by_employer=by_employer,
        weekly=weekly,
    )

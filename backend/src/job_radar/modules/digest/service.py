"""The "since you last looked" digest: what is new, closing, due and gone."""

from collections.abc import Sequence
from datetime import datetime, timedelta

from sqlalchemy.orm import Session

from job_radar.modules.digest.schemas import Digest, DigestInterview, DigestJob, DigestSeen
from job_radar.modules.hunt import service as hunt_service
from job_radar.modules.hunt.models import DecisionType
from job_radar.modules.hunt.schemas import TrackedJob
from job_radar.modules.jobs import service as jobs_service
from job_radar.shared import preferences as prefs
from job_radar.shared.utils import ensure_utc, utcnow

NEW_LIMIT = 30
CLOSING_WITHIN_DAYS = 7
STALE_AFTER_DAYS = 14
_ACTIVE = (DecisionType.saved, DecisionType.applied, DecisionType.interview)


def _from_tracked(t: TrackedJob) -> DigestJob:
    return DigestJob(
        job_id=t.job_id,
        employer_name=t.employer_name,
        title=t.title,
        location=t.location,
        url=t.url,
        is_kenya=False,  # not needed for tracked jobs
        role_match=False,
        expires_at=t.expires_at,
        days_left=t.days_left,
        stage=t.decision,
        follow_up_on=t.follow_up_on,
        first_seen_at=None,
        days_in_stage=None,
    )


def build_digest(
    db: Session,
    *,
    since: datetime | None,
    role_keywords: Sequence[str],
    stale_after_days: int = STALE_AFTER_DAYS,
) -> Digest:
    now = utcnow()
    previous = prefs.last_digest_seen_at(db)
    start = ensure_utc(since) if since else (previous or now - timedelta(hours=24))

    page = jobs_service.new_jobs(db, since=start, limit=30, offset=0, role_keywords=role_keywords)
    tracked = hunt_service.tracker(db).items
    stage_of = {t.job_id: t.decision for t in tracked}
    new = [
        DigestJob(
            job_id=j.id,
            employer_name=j.employer_name,
            title=j.title,
            location=j.location,
            url=j.url,
            is_kenya=j.is_kenya,
            role_match=j.role_match,
            expires_at=j.expires_at,
            days_left=None
            if j.expires_at is None
            else max(0, (j.expires_at.date() - now.date()).days),
            stage=stage_of.get(j.id),
            follow_up_on=None,
            first_seen_at=j.first_seen_at,
            days_in_stage=None,
        )
        for j in page.items
    ]

    closing = sorted(
        (
            t
            for t in tracked
            if t.decision == DecisionType.saved
            and t.is_live
            and t.days_left is not None
            and t.days_left <= CLOSING_WITHIN_DAYS
        ),
        key=lambda t: t.days_left or 0,
    )
    today = now.date()
    due = sorted(
        (
            t
            for t in tracked
            if t.decision in _ACTIVE and t.follow_up_on is not None and t.follow_up_on <= today
        ),
        key=lambda t: t.follow_up_on or today,
    )
    waiting = sorted(
        (
            t
            for t in tracked
            if t.decision in (DecisionType.applied, DecisionType.interview)
            and (now - t.stage_changed_at).days >= stale_after_days
        ),
        key=lambda t: t.stage_changed_at,
    )
    stale = [
        _from_tracked(t).model_copy(update={"days_in_stage": (now - t.stage_changed_at).days})
        for t in waiting
    ]
    interviews = sorted(
        (
            DigestInterview(
                job_id=t.job_id,
                title=t.title,
                employer_name=t.employer_name,
                url=t.url,
                at=i.at,
                kind=i.kind,
            )
            for t in tracked
            for i in t.interviews
            if now <= i.at <= now + timedelta(days=7)
        ),
        key=lambda i: i.at,
    )
    gone = [
        t
        for t in tracked
        if t.decision in _ACTIVE
        and not t.is_live
        and (
            (t.closed_at is not None and t.closed_at >= start)
            or (t.expires_at is not None and start <= t.expires_at <= now)
        )
    ]
    return Digest(
        generated_at=now,
        since=start,
        previous_visit_at=previous,
        new_total=page.total,
        new_jobs=new,
        closing_soon=[_from_tracked(t) for t in closing],
        follow_ups=[_from_tracked(t) for t in due],
        stale_applications=stale,
        upcoming_interviews=interviews,
        gone=[_from_tracked(t) for t in gone],
    )


def mark_seen(db: Session) -> DigestSeen:
    now = utcnow()
    prefs.set_override(db, prefs.LAST_DIGEST_SEEN_AT, now.isoformat())
    db.commit()
    return DigestSeen(last_visit_at=now)

"""Mass-close safety net: a suspiciously small response must not close a whole board."""

from datetime import timedelta

from sqlalchemy.orm import Session

from job_radar.modules.jobs import service as jobs
from job_radar.modules.jobs.models import JobStatus
from job_radar.modules.jobs.repository import by_external_id
from job_radar.modules.jobs.service import CloseGuard
from job_radar.modules.sources.base import RawJob
from job_radar.shared.utils import utcnow
from tests.factories import make_employer

GUARD = CloseGuard(ratio=0.5, min_open=5, grace_days=7)


def raw(i: int) -> RawJob:
    return RawJob(external_id=str(i), title=f"Job {i}", url=f"https://x/{i}")


def seed_open(db: Session, employer_id: int, count: int, seen_days_ago: int = 0) -> None:
    jobs.sync_employer_jobs(
        db, employer_id, [raw(i) for i in range(count)], utcnow() - timedelta(days=seen_days_ago)
    )
    db.commit()


def statuses(db: Session, employer_id: int) -> dict[str, JobStatus]:
    db.expire_all()
    return {k: j.status for k, j in by_external_id(db, employer_id).items()}


def test_tiny_response_does_not_close_the_board(db: Session) -> None:
    emp = make_employer(db)
    seed_open(db, emp.id, 10)
    result = jobs.sync_employer_jobs(db, emp.id, [raw(0), raw(1)], utcnow(), guard=GUARD)
    db.commit()
    assert (result.closed, result.close_skipped, result.open_before, result.source_listed) == (
        0,
        8,
        10,
        2,
    )
    assert list(statuses(db, emp.id).values()).count(JobStatus.open) == 10


def test_normal_churn_still_closes(db: Session) -> None:
    emp = make_employer(db)
    seed_open(db, emp.id, 10)
    result = jobs.sync_employer_jobs(db, emp.id, [raw(i) for i in range(7)], utcnow(), guard=GUARD)
    db.commit()
    assert (result.closed, result.close_skipped) == (3, 0)  # 7 of 10 returned: not suspicious


def test_absent_for_longer_than_the_grace_period_does_close(db: Session) -> None:
    emp = make_employer(db)
    seed_open(db, emp.id, 10, seen_days_ago=10)  # last seen 10 days ago
    jobs.sync_employer_jobs(db, emp.id, [raw(0), raw(1)], utcnow(), guard=GUARD)
    db.commit()
    states = statuses(db, emp.id)
    assert states["0"] is JobStatus.open and states["1"] is JobStatus.open
    assert all(states[str(i)] is JobStatus.closed for i in range(2, 10))


def test_small_boards_are_exempt(db: Session) -> None:
    emp = make_employer(db)
    seed_open(db, emp.id, 3)  # below min_open
    result = jobs.sync_employer_jobs(db, emp.id, [], utcnow(), guard=GUARD)
    db.commit()
    assert (result.closed, result.close_skipped) == (3, 0)  # a 3-job employer can really empty


def test_known_gone_jobs_close_even_when_suspicious(db: Session) -> None:
    emp = make_employer(db)
    seed_open(db, emp.id, 10)
    # source lists 2 jobs live; job 5 is known-gone (e.g. stale undated, dropped upstream)
    jobs.sync_employer_jobs(
        db, emp.id, [raw(0), raw(1)], utcnow(), guard=GUARD, known_gone=frozenset({"5"})
    )
    db.commit()
    states = statuses(db, emp.id)
    assert states["5"] is JobStatus.closed
    assert states["6"] is JobStatus.open  # merely missing: protected by the guard


def test_without_a_guard_behaviour_is_unchanged(db: Session) -> None:
    emp = make_employer(db)
    seed_open(db, emp.id, 10)
    result = jobs.sync_employer_jobs(db, emp.id, [raw(0)], utcnow())
    assert result.closed == 9

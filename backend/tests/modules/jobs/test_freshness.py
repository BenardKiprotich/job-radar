"""The core feature: new / updated / closed / reopened, and a failed fetch closes nothing."""

from datetime import timedelta
from typing import Any

import httpx
import respx
from sqlalchemy.orm import Session, sessionmaker

from job_radar.config.settings import Settings
from job_radar.modules.ingestion import service as ingestion
from job_radar.modules.ingestion.models import RunStatus
from job_radar.modules.jobs import service as jobs
from job_radar.modules.jobs.models import Job, JobStatus
from job_radar.modules.jobs.repository import by_external_id
from job_radar.modules.sources.base import RawJob
from job_radar.shared.utils import utcnow
from tests.factories import make_employer


def raw(external_id: str, title: str = "Engineer", **kw: Any) -> RawJob:
    return RawJob(external_id=external_id, title=title, url=f"https://x/{external_id}", **kw)


def job(db: Session, employer_id: int, external_id: str) -> Job:
    db.expire_all()
    return by_external_id(db, employer_id)[external_id]


def test_new_jobs_are_created_open(db: Session) -> None:
    emp = make_employer(db)
    now = utcnow()
    result = jobs.sync_employer_jobs(db, emp.id, [raw("1", "Senior  Java Dev"), raw("2")], now)
    db.commit()
    assert (result.found, result.new, result.closed) == (2, 2, 0)
    created = job(db, emp.id, "1")
    assert created.status is JobStatus.open
    assert created.first_seen_at == created.last_seen_at == now
    assert created.normalized_title == "senior java dev"
    assert len(result.seen_job_ids) == 2


def test_seen_again_updates_last_seen_but_not_first_seen(db: Session) -> None:
    emp = make_employer(db)
    t0 = utcnow() - timedelta(days=1)
    jobs.sync_employer_jobs(db, emp.id, [raw("1")], t0)
    db.commit()
    t1 = utcnow()
    result = jobs.sync_employer_jobs(db, emp.id, [raw("1")], t1)
    db.commit()
    assert (result.new, result.updated) == (0, 0)
    same = job(db, emp.id, "1")
    assert same.first_seen_at == t0
    assert same.last_seen_at == t1


def test_changed_content_is_updated(db: Session) -> None:
    emp = make_employer(db)
    jobs.sync_employer_jobs(db, emp.id, [raw("1", "Engineer", location="Nairobi")], utcnow())
    db.commit()
    result = jobs.sync_employer_jobs(
        db, emp.id, [raw("1", "Staff Engineer", location="Remote")], utcnow()
    )
    db.commit()
    assert result.updated == 1
    changed = job(db, emp.id, "1")
    assert (changed.title, changed.normalized_title, changed.location) == (
        "Staff Engineer", "staff engineer", "Remote",
    )  # fmt: skip


def test_missing_jobs_are_closed_and_reappearing_jobs_reopen(db: Session) -> None:
    emp = make_employer(db)
    jobs.sync_employer_jobs(db, emp.id, [raw("1"), raw("2")], utcnow())
    db.commit()

    closed_at = utcnow()
    result = jobs.sync_employer_jobs(db, emp.id, [raw("1")], closed_at)
    db.commit()
    assert result.closed == 1
    gone = job(db, emp.id, "2")
    assert gone.status is JobStatus.closed
    assert gone.closed_at == closed_at
    assert job(db, emp.id, "1").status is JobStatus.open

    # closing is not repeated for an already-closed job
    again = jobs.sync_employer_jobs(db, emp.id, [raw("1")], utcnow())
    assert again.closed == 0

    reopened = jobs.sync_employer_jobs(db, emp.id, [raw("1"), raw("2")], utcnow())
    db.commit()
    assert reopened.reopened == 1
    back = job(db, emp.id, "2")
    assert back.status is JobStatus.open
    assert back.closed_at is None


def test_jobs_of_other_employers_are_untouched(db: Session) -> None:
    a, b = make_employer(db, "a"), make_employer(db, "b")
    jobs.sync_employer_jobs(db, a.id, [raw("1")], utcnow())
    jobs.sync_employer_jobs(db, b.id, [raw("1")], utcnow())
    db.commit()
    jobs.sync_employer_jobs(db, a.id, [], utcnow())  # a's board is now empty
    db.commit()
    assert job(db, a.id, "1").status is JobStatus.closed
    assert job(db, b.id, "1").status is JobStatus.open


def _settings(settings: Settings) -> Settings:
    return settings.model_copy(
        update={
            "scrape_host_delay_seconds": 0,
            "scrape_backoff_seconds": 0,
            "scrape_max_retries": 1,
        }
    )


@respx.mock
def test_failed_fetch_closes_nothing(db: Session, engine: Any, settings: Settings) -> None:
    emp = make_employer(db, "acme")
    jobs.sync_employer_jobs(db, emp.id, [raw("1"), raw("2")], utcnow())
    db.commit()

    respx.get("https://boards-api.greenhouse.io/v1/boards/acme/jobs").mock(
        return_value=httpx.Response(503)
    )
    factory = sessionmaker(bind=engine, expire_on_commit=False)
    with factory() as s:
        run_id = ingestion.start_run(s).id
    ingestion.execute_run(run_id, None, factory, _settings(settings))

    db.expire_all()
    assert job(db, emp.id, "1").status is JobStatus.open
    assert job(db, emp.id, "2").status is JobStatus.open
    with factory() as s:
        run = ingestion.get_run(s, run_id)
    assert run.status is RunStatus.failed
    assert run.employers_failed == 1
    assert run.employers[0].error_message
    assert run.jobs_closed == 0


def test_expired_postings_are_not_stored_and_close_open_copies(db: Session) -> None:
    emp = make_employer(db)
    now = utcnow()
    today = now.replace(hour=0, minute=0, second=0, microsecond=0)
    live = raw("live", expires_at=today + timedelta(days=3))
    dead = raw("dead", expires_at=today - timedelta(days=1))
    ends_today = raw("today", expires_at=today)

    result = jobs.sync_employer_jobs(db, emp.id, [live, dead, ends_today], now)
    db.commit()
    assert (result.found, result.new) == (2, 2)  # the expired one never became a job
    stored = by_external_id(db, emp.id)
    assert set(stored) == {"live", "today"}
    assert stored["live"].expires_at == today + timedelta(days=3)

    # a posting that was open and then passed its deadline gets closed
    later = now + timedelta(days=2)
    again = jobs.sync_employer_jobs(db, emp.id, [live, raw("today", expires_at=today)], later)
    db.commit()
    assert again.closed == 1
    db.expire_all()
    assert by_external_id(db, emp.id)["today"].status is JobStatus.closed

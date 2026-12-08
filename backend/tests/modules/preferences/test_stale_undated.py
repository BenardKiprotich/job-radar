"""The stale-undated rule: postings with no closing date, posted too long ago, are not live."""

from datetime import timedelta
from typing import Any

import httpx
import respx
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from job_radar.config.settings import Settings
from job_radar.modules.ingestion import service as ingestion
from job_radar.modules.jobs.models import Job
from job_radar.shared.utils import utcnow
from tests.factories import make_employer, make_job


def seed(db: Any) -> dict[str, int]:
    now = utcnow()
    emp = make_employer(db, "bank", country="Kenya")
    old = now - timedelta(days=100)
    return {
        "old_undated": make_job(db, emp, "1", "Old Undated", posted_at=old, expires_at=None, now=now).id,
        "old_with_deadline": make_job(
            db, emp, "2", "Old With Deadline", posted_at=old, expires_at=now + timedelta(days=5), now=now
        ).id,
        "recent_undated": make_job(
            db, emp, "3", "Recent Undated", posted_at=now - timedelta(days=10), expires_at=None, now=now
        ).id,
        "no_posted_date": make_job(db, emp, "4", "No Posted Date", posted_at=None, expires_at=None, now=now).id,
        "just_inside": make_job(
            db, emp, "5", "Just Inside", posted_at=now - timedelta(days=59), expires_at=None, now=now
        ).id,
    }  # fmt: skip


def titles(client: TestClient) -> set[str]:
    return {j["title"] for j in client.get("/api/v1/jobs?limit=100").json()["items"]}


def test_default_hides_old_undated_only(client: TestClient, db: Session) -> None:
    ids = seed(db)
    assert titles(client) == {
        "Old With Deadline",
        "Recent Undated",
        "No Posted Date",
        "Just Inside",
    }
    assert client.get(f"/api/v1/jobs/{ids['old_undated']}").status_code == 404
    assert client.get(f"/api/v1/jobs/{ids['old_with_deadline']}").status_code == 200


def test_hidden_everywhere_not_only_in_the_list(client: TestClient, db: Session) -> None:
    seed(db)
    assert client.get("/api/v1/stats/summary").json()["open_jobs"] == 4
    names = {t["title"] for t in client.get("/api/v1/stats/top-titles").json()["items"]}
    assert "old undated" not in names
    hunt = {i["title"] for i in client.get("/api/v1/hunt").json()["items"]}
    assert "Old Undated" not in hunt


def test_preferences_endpoint_changes_the_limit_immediately(
    client: TestClient, db: Session
) -> None:
    seed(db)
    before = client.get("/api/v1/preferences").json()
    assert {k: before[k] for k in ("max_undated_age_days", "default_max_undated_age_days", "is_default", "hidden_jobs")} == {
        "max_undated_age_days": 60, "default_max_undated_age_days": 60,
        "is_default": True, "hidden_jobs": 1,
    }  # fmt: skip

    off = client.put("/api/v1/preferences", json={"max_undated_age_days": 0}).json()
    assert (off["max_undated_age_days"], off["is_default"], off["hidden_jobs"]) == (0, False, 0)
    assert "Old Undated" in titles(client)  # shown again at once

    strict = client.put("/api/v1/preferences", json={"max_undated_age_days": 7}).json()
    assert strict["hidden_jobs"] == 3  # old, recent (10d) and just-inside (59d) undated
    assert titles(client) == {"Old With Deadline", "No Posted Date"}

    reset = client.put("/api/v1/preferences", json={"max_undated_age_days": None}).json()
    assert (reset["max_undated_age_days"], reset["is_default"]) == (60, True)


def test_preferences_validation_and_auth(client: TestClient) -> None:
    assert client.put("/api/v1/preferences", json={"max_undated_age_days": -1}).status_code == 422
    assert (
        client.put("/api/v1/preferences", json={"max_undated_age_days": 99999}).status_code == 422
    )
    assert client.put("/api/v1/preferences", json={}).status_code == 422


GREENHOUSE = "https://boards-api.greenhouse.io/v1/boards/acme/jobs"


def _board(now: Any) -> dict[str, Any]:
    def job(
        job_id: int, title: str, published_days_ago: int, deadline: str | None = None
    ) -> dict[str, Any]:
        return {
            "id": job_id, "title": title, "absolute_url": f"https://x/{job_id}",
            "location": {"name": "Nairobi"}, "content": "",
            "first_published": (now - timedelta(days=published_days_ago)).isoformat(),
            "application_deadline": deadline,
        }  # fmt: skip

    return {
        "jobs": [
            job(1, "Fresh", 5),
            job(2, "Ancient No Deadline", 120),
            job(3, "Ancient With Deadline", 120, (now + timedelta(days=9)).date().isoformat()),
        ]
    }


@respx.mock
def test_ingestion_does_not_store_stale_undated_postings(
    db: Session, engine: Any, settings: Settings
) -> None:
    make_employer(db, "acme")
    respx.get(GREENHOUSE).mock(return_value=httpx.Response(200, json=_board(utcnow())))
    fast = settings.model_copy(update={"scrape_host_delay_seconds": 0, "scrape_max_retries": 0})
    factory = sessionmaker(bind=engine, expire_on_commit=False)
    with factory() as s:
        run_id = ingestion.start_run(s).id
    ingestion.execute_run(run_id, None, factory, fast)

    db.expire_all()
    stored = {j.title for j in db.scalars(select(Job))}
    assert stored == {"Fresh", "Ancient With Deadline"}  # the undated ancient one was never saved
    with factory() as s:
        assert ingestion.get_run(s, run_id).jobs_found == 2


@respx.mock
def test_ingestion_closes_a_previously_stored_posting_that_became_stale(
    db: Session, engine: Any, settings: Settings
) -> None:
    emp = make_employer(db, "acme")
    now = utcnow()
    make_job(
        db,
        emp,
        "2",
        "Ancient No Deadline",
        posted_at=now - timedelta(days=120),
        expires_at=None,
        now=now,
    )
    respx.get(GREENHOUSE).mock(return_value=httpx.Response(200, json=_board(now)))
    fast = settings.model_copy(update={"scrape_host_delay_seconds": 0, "scrape_max_retries": 0})
    factory = sessionmaker(bind=engine, expire_on_commit=False)
    with factory() as s:
        run_id = ingestion.start_run(s).id
    ingestion.execute_run(run_id, None, factory, fast)

    db.expire_all()
    ancient = db.scalars(select(Job).where(Job.title == "Ancient No Deadline")).one()
    assert ancient.status.value == "closed"


@respx.mock
def test_limit_zero_keeps_everything(
    db: Session, engine: Any, settings: Settings, no_age_limit: None
) -> None:
    make_employer(db, "acme")
    respx.get(GREENHOUSE).mock(return_value=httpx.Response(200, json=_board(utcnow())))
    fast = settings.model_copy(update={"scrape_host_delay_seconds": 0, "scrape_max_retries": 0})
    factory = sessionmaker(bind=engine, expire_on_commit=False)
    with factory() as s:
        run_id = ingestion.start_run(s).id
    ingestion.execute_run(run_id, None, factory, fast)
    db.expire_all()
    assert len(list(db.scalars(select(Job)))) == 3


def test_an_employer_can_have_its_own_undated_limit(client: TestClient, db: Session) -> None:
    now = utcnow()
    posted = now - timedelta(days=100)
    longer = make_employer(db, "longer", selector_config={"max_undated_age_days": 120})
    shorter = make_employer(db, "shorter", selector_config={"max_undated_age_days": 30})
    none = make_employer(db, "unlimited", selector_config={"max_undated_age_days": 0})
    plain = make_employer(db, "plain", selector_config={"keep_locations": ["Nairobi"]})
    junk = make_employer(db, "junk", selector_config={"max_undated_age_days": "soon"})
    for emp, title in (
        (longer, "Longer 120"), (shorter, "Shorter 30"), (none, "No limit"),
        (plain, "Global 60"), (junk, "Junk value"),
    ):  # fmt: skip
        make_job(db, emp, emp.slug, title, posted_at=posted, expires_at=None, now=now)
    recent = make_job(
        db,
        shorter,
        "r",
        "Shorter recent",
        posted_at=now - timedelta(days=10),
        expires_at=None,
        now=now,
    )
    # 100 days old: kept only where the limit is above 100 or off; a bad value falls back to 60
    assert titles(client) == {"Longer 120", "No limit", recent.title}
    assert client.get("/api/v1/preferences").json()["hidden_jobs"] == 3  # shorter, plain, junk
    client.put("/api/v1/preferences", json={"max_undated_age_days": 0})  # global off
    assert titles(client) == {"Longer 120", "No limit", "Global 60", "Junk value", recent.title}
    client.put("/api/v1/preferences", json={"max_undated_age_days": 200})
    assert "Shorter 30" not in titles(client) and "Global 60" in titles(client)


@respx.mock
def test_ingestion_uses_the_employers_own_undated_limit(
    db: Session, engine: Any, settings: Settings
) -> None:
    make_employer(
        db, "acme", selector_config={"max_undated_age_days": 150}
    )  # board has a 120-day job
    respx.get(GREENHOUSE).mock(return_value=httpx.Response(200, json=_board(utcnow())))
    fast = settings.model_copy(update={"scrape_host_delay_seconds": 0, "scrape_max_retries": 0})
    factory = sessionmaker(bind=engine, expire_on_commit=False)
    with factory() as s:
        run_id = ingestion.start_run(s).id
    ingestion.execute_run(run_id, None, factory, fast)

    db.expire_all()
    assert {j.title for j in db.scalars(select(Job))} == {
        "Fresh",
        "Ancient No Deadline",
        "Ancient With Deadline",
    }

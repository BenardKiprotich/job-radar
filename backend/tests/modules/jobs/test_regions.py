"""Kenya-first: classification, ordering, filters, stats scoping, reclassification."""

from datetime import timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from job_radar.modules.jobs import service as jobs
from job_radar.modules.jobs.regions import is_kenya_job
from job_radar.modules.jobs.repository import by_external_id
from job_radar.modules.sources.base import RawJob
from job_radar.shared.utils import utcnow
from tests.factories import make_employer, make_job


@pytest.mark.parametrize(
    ("location", "country", "title", "expected"),
    [
        ("Nairobi, Kenya", None, "", True),
        ("nairobi", "United States", "", True),  # global company hiring in Nairobi
        ("Kenya", "Kenya", "", True),
        ("Mombasa", None, "", True),
        ("Kampala, Uganda", "Kenya", "", False),  # Kenyan bank, regional branch
        ("Rwanda", "Kenya", "", False),
        ("Tanzania", "Kenya", "", False),
        ("Arusha region", "Kenya", "", False),
        ("London or Nairobi", None, "", True),  # lists Nairobi
        ("Remote", "Kenya", "", True),  # Kenyan employer, unspecific location
        ("Remote", "United States", "", False),
        (None, "Kenya", "Senior Accountant", True),
        (None, "Kenya", "Branch Manager, Uganda", False),
        (None, None, "Engineer", False),
        ("Avoidance Street", "United States", "", False),  # \b: 'voi' inside a word is not Voi
    ],
)
def test_classification(
    location: str | None, country: str | None, title: str, expected: bool
) -> None:
    assert is_kenya_job(location, country, title) is expected


def raw(external_id: str, location: str | None, title: str = "Engineer") -> RawJob:
    return RawJob(
        external_id=external_id, title=title, url=f"https://x/{external_id}", location=location
    )


def test_sync_sets_and_refreshes_is_kenya(db: Session) -> None:
    emp = make_employer(db, "bank", country="Kenya")
    jobs.sync_employer_jobs(
        db, emp.id, [raw("1", "Nairobi"), raw("2", "Kampala"), raw("3", None)], utcnow(), "Kenya"
    )
    db.commit()
    by_id = {j.external_id: j for j in by_external_id(db, emp.id).values()}
    assert (by_id["1"].is_kenya, by_id["2"].is_kenya, by_id["3"].is_kenya) == (True, False, True)

    # employer country corrected later: an unchanged posting is reclassified on the next run
    jobs.sync_employer_jobs(db, emp.id, [raw("3", None)], utcnow(), "Uganda")
    db.commit()
    db.expire_all()
    assert by_external_id(db, emp.id)["3"].is_kenya is False


def seed(db: Any) -> None:
    now = utcnow()
    ke = make_employer(db, "kcb", country="Kenya")
    gl = make_employer(db, "globex", country="United States")
    make_job(
        db,
        gl,
        "g-new",
        "Global Newest",
        location="London",
        is_kenya=False,
        now=now - timedelta(hours=1),
    )
    make_job(
        db,
        ke,
        "k-old",
        "Kenya Oldest",
        location="Nairobi",
        is_kenya=True,
        now=now - timedelta(days=5),
    )
    make_job(
        db,
        ke,
        "k-mid",
        "Kenya Middle",
        location="Mombasa",
        is_kenya=True,
        now=now - timedelta(days=2),
    )
    make_job(
        db,
        ke,
        "k-ug",
        "Uganda Role",
        location="Kampala",
        is_kenya=False,
        now=now - timedelta(hours=3),
    )


def test_kenya_jobs_come_first_then_sort_applies(client: TestClient, db: Any) -> None:
    seed(db)
    body = client.get("/api/v1/jobs").json()
    assert [j["title"] for j in body["items"]] == [
        "Kenya Middle", "Kenya Oldest",  # Kenya first, newest first within the group
        "Global Newest", "Uganda Role",
    ]  # fmt: skip
    assert [j["is_kenya"] for j in body["items"]] == [True, True, False, False]
    assert body["total"] == 4  # secondary jobs are NOT removed


def test_kenya_first_can_be_disabled(client: TestClient, db: Any) -> None:
    seed(db)
    titles = [j["title"] for j in client.get("/api/v1/jobs?kenya_first=false").json()["items"]]
    assert titles == ["Global Newest", "Uganda Role", "Kenya Middle", "Kenya Oldest"]


def test_region_filter(client: TestClient, db: Any) -> None:
    seed(db)
    assert client.get("/api/v1/jobs?region=kenya").json()["total"] == 2
    other = client.get("/api/v1/jobs?region=other").json()
    assert {j["title"] for j in other["items"]} == {"Global Newest", "Uganda Role"}
    assert client.get("/api/v1/jobs?region=mars").status_code == 422


def test_new_jobs_are_kenya_first_and_filterable(client: TestClient, db: Any) -> None:
    seed(db)
    since = (utcnow() - timedelta(days=10)).strftime("%Y-%m-%dT%H:%M:%SZ")
    items = client.get(f"/api/v1/jobs/new?since={since}").json()["items"]
    assert [j["is_kenya"] for j in items] == [True, True, False, False]
    only = client.get(f"/api/v1/jobs/new?since={since}&region=kenya").json()
    assert only["total"] == 2


def test_stats_region_scoping_and_summary(client: TestClient, db: Any) -> None:
    seed(db)
    all_titles = client.get("/api/v1/stats/top-titles").json()["items"]
    kenya_titles = client.get("/api/v1/stats/top-titles?region=kenya").json()["items"]
    assert len(all_titles) == 4
    assert {t["title"] for t in kenya_titles} == {"kenya oldest", "kenya middle"}
    employers = client.get("/api/v1/stats/top-employers?region=other").json()["items"]
    assert {(e["employer_name"], e["count"]) for e in employers} == {("Globex", 1), ("Kcb", 1)}
    summary = client.get("/api/v1/stats/summary").json()
    assert summary["open_jobs"] == 4
    assert summary["kenya_open_jobs"] == 2


def test_kenyan_employers_listed_first(client: TestClient, db: Any) -> None:
    make_employer(db, "aaa-global", country="United States")
    make_employer(db, "zzz-bank", country="Kenya")
    make_employer(db, "mmm-none", country=None)
    names = [e["slug"] for e in client.get("/api/v1/employers").json()["items"]]
    assert names == ["zzz-bank", "aaa-global", "mmm-none"]


def test_reclassify(db: Session) -> None:
    emp = make_employer(db, "bank", country="Kenya")
    wrong = make_job(db, emp, "1", location="Nairobi", is_kenya=False)
    right = make_job(db, emp, "2", location="Kigali", is_kenya=False)
    examined, changed = jobs.reclassify_regions(db)
    db.expire_all()
    assert (examined, changed) == (2, 1)
    assert wrong.is_kenya is True
    assert right.is_kenya is False

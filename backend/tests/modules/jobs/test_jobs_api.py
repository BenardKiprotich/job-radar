from datetime import timedelta
from typing import Any

from fastapi.testclient import TestClient

from job_radar.modules.jobs.models import JobStatus
from job_radar.shared.utils import utcnow
from tests.factories import make_employer, make_job


def _seed(db: Any) -> tuple[Any, Any]:
    now = utcnow()
    acme = make_employer(db, "acme")
    globex = make_employer(db, "globex")
    make_job(
        db,
        acme,
        "1",
        "Java Developer",
        location="Nairobi, Kenya",
        is_remote=False,
        employment_type="Full-time",
        now=now - timedelta(days=3),
    )
    make_job(
        db,
        acme,
        "2",
        "Python Engineer",
        location="Remote",
        is_remote=True,
        description_text="We use Spring and 100% Kubernetes",
        employment_type="Contract",
        now=now - timedelta(hours=2),
    )
    make_job(db, globex, "3", "Data Analyst", location="Mombasa", now=now - timedelta(days=10))
    make_job(
        db,
        globex,
        "4",
        "Old Role",
        status=JobStatus.closed,
        closed_at=now,
        now=now - timedelta(days=20),
    )
    return acme, globex


def test_default_lists_open_jobs_newest_first(client: TestClient, db: Any) -> None:
    _seed(db)
    body = client.get("/api/v1/jobs").json()
    assert body["total"] == 3
    assert [j["external_id"] for j in body["items"]] == ["2", "1", "3"]
    assert body["items"][0]["employer_name"] == "Acme"


def test_text_search_title_and_description(client: TestClient, db: Any) -> None:
    _seed(db)
    assert client.get("/api/v1/jobs?q=java").json()["total"] == 1
    assert client.get("/api/v1/jobs?q=kubernetes").json()["total"] == 1
    # '%' must be treated literally, not as a wildcard
    assert client.get("/api/v1/jobs?q=100%25").json()["total"] == 1
    assert client.get("/api/v1/jobs?q=%25").json()["total"] == 1


def test_field_filters(client: TestClient, db: Any) -> None:
    acme, _ = _seed(db)
    assert client.get("/api/v1/jobs?remote=true").json()["total"] == 1
    assert client.get("/api/v1/jobs?location=nairobi").json()["total"] == 1
    assert client.get("/api/v1/jobs?employment_type=full-time").json()["total"] == 1
    assert client.get(f"/api/v1/jobs?employer_id={acme.id}").json()["total"] == 2


def test_first_seen_range(client: TestClient, db: Any) -> None:
    _seed(db)
    since = (utcnow() - timedelta(days=5)).strftime("%Y-%m-%dT%H:%M:%SZ")
    assert client.get(f"/api/v1/jobs?first_seen_from={since}").json()["total"] == 2
    until = (utcnow() - timedelta(days=5)).strftime("%Y-%m-%dT%H:%M:%SZ")
    assert client.get(f"/api/v1/jobs?first_seen_to={until}").json()["total"] == 1


def test_sorting_and_pagination(client: TestClient, db: Any) -> None:
    _seed(db)
    asc = client.get("/api/v1/jobs?sort=title&role_first=false").json()["items"]
    assert [j["title"] for j in asc] == ["Data Analyst", "Java Developer", "Python Engineer"]
    page = client.get("/api/v1/jobs?sort=-title&limit=1&offset=1&role_first=false").json()
    assert page["total"] == 3
    assert [j["title"] for j in page["items"]] == ["Java Developer"]
    assert client.get("/api/v1/jobs?sort=salary").status_code == 422


def test_new_jobs_defaults_to_last_24h(client: TestClient, db: Any) -> None:
    _seed(db)
    assert [j["external_id"] for j in client.get("/api/v1/jobs/new").json()["items"]] == ["2"]
    since = (utcnow() - timedelta(days=5)).strftime("%Y-%m-%dT%H:%M:%SZ")
    assert client.get(f"/api/v1/jobs/new?since={since}").json()["total"] == 2


def test_get_job_and_404(client: TestClient, db: Any) -> None:
    acme, _ = _seed(db)
    job_id = client.get("/api/v1/jobs?q=java").json()["items"][0]["id"]
    body = client.get(f"/api/v1/jobs/{job_id}").json()
    assert body["title"] == "Java Developer"
    assert body["employer_id"] == acme.id
    assert client.get("/api/v1/jobs/99999").json()["error"]["code"] == "NOT_FOUND"


def test_text_search_also_matches_employer_name(client: TestClient, db: Any) -> None:
    emp = make_employer(db, "quirkbank", name="Quirkbank Kenya")
    make_job(db, emp, "q1", "Teller")
    assert client.get("/api/v1/jobs?q=quirkbank").json()["total"] == 1


def test_collapse_duplicates_folds_same_vacancy_and_counts(client: TestClient, db: Any) -> None:
    emp = make_employer(db, "dupco")
    make_job(db, emp, "a", "Java Developer", location="Nairobi")
    newest = make_job(db, emp, "b", "Java  Developer", location="nairobi")
    make_job(db, emp, "c", "Java Developer", location="Mombasa")

    everything = client.get("/api/v1/jobs").json()
    folded = client.get("/api/v1/jobs", params={"collapse_duplicates": True}).json()

    assert everything["total"] == 3
    assert folded["total"] == 2
    by_id = {j["id"]: j for j in folded["items"]}
    assert by_id[newest.id]["duplicates"] == 1
    assert all(j["duplicates"] == 0 for j in everything["items"])


def test_csv_export_uses_the_same_filters(client: TestClient, db: Any) -> None:
    emp = make_employer(db, "csvco", name="Csv, Co")
    make_job(db, emp, "1", "Java Developer", location="Nairobi")
    make_job(db, emp, "2", "Accountant", location="Nairobi")

    response = client.get("/api/v1/jobs/export.csv", params={"q": "java"})

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/csv")
    lines = response.text.strip().splitlines()
    assert lines[0].startswith("id,employer,title,location")
    assert len(lines) == 2
    assert '"Csv, Co"' in lines[1]  # quoted because of the comma

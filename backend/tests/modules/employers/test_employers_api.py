from typing import Any

from fastapi.testclient import TestClient

from job_radar.config.settings import Settings, get_settings
from job_radar.main import create_app
from job_radar.modules.jobs.models import Job, JobStatus
from tests.factories import make_employer, make_job

PAYLOAD: dict[str, Any] = {
    "name": "Stripe",
    "slug": "stripe",
    "careers_url": "https://stripe.com/jobs",
    "ats_type": "greenhouse",
    "ats_identifier": "stripe",
}


def test_create_and_get(client: TestClient) -> None:
    created = client.post("/api/v1/employers", json=PAYLOAD)
    assert created.status_code == 201
    body = created.json()
    assert body["slug"] == "stripe"
    assert body["is_active"] is True
    assert client.get(f"/api/v1/employers/{body['id']}").json() == body


def test_duplicate_slug_conflicts(client: TestClient) -> None:
    client.post("/api/v1/employers", json=PAYLOAD)
    response = client.post("/api/v1/employers", json=PAYLOAD)
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "CONFLICT"


def test_ats_identifier_required_for_ats_types(client: TestClient) -> None:
    response = client.post("/api/v1/employers", json={**PAYLOAD, "ats_identifier": None})
    assert response.status_code == 400
    generic = {**PAYLOAD, "ats_type": "generic_html", "ats_identifier": None, "slug": "kcb"}
    assert client.post("/api/v1/employers", json=generic).status_code == 201


def test_invalid_slug_is_validation_error(client: TestClient) -> None:
    response = client.post("/api/v1/employers", json={**PAYLOAD, "slug": "Bad Slug"})
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "VALIDATION_ERROR"


def test_patch_updates_only_sent_fields(client: TestClient) -> None:
    employer_id = client.post("/api/v1/employers", json=PAYLOAD).json()["id"]
    response = client.patch(
        f"/api/v1/employers/{employer_id}", json={"is_active": False, "country": "US"}
    )
    assert response.status_code == 200
    body = response.json()
    assert body["is_active"] is False
    assert body["country"] == "US"
    assert body["name"] == "Stripe"


def test_patch_rejects_null_for_required_field(client: TestClient) -> None:
    employer_id = client.post("/api/v1/employers", json=PAYLOAD).json()["id"]
    response = client.patch(f"/api/v1/employers/{employer_id}", json={"name": None})
    assert response.status_code == 400


def test_get_missing_is_404(client: TestClient) -> None:
    response = client.get("/api/v1/employers/999")
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "NOT_FOUND"


def test_list_pagination_and_filters(client: TestClient, db: Any) -> None:
    for i in range(5):
        make_employer(db, f"co-{i}", is_active=i % 2 == 0)
    page = client.get("/api/v1/employers?limit=2&offset=2").json()
    assert (page["total"], page["limit"], page["offset"], len(page["items"])) == (5, 2, 2, 2)
    active = client.get("/api/v1/employers?is_active=true").json()
    assert active["total"] == 3
    assert client.get("/api/v1/employers?limit=101").status_code == 422


def test_delete_cascades_to_jobs(client: TestClient, db: Any) -> None:
    employer = make_employer(db)
    job = make_job(db, employer, "1")
    job_id = job.id
    assert client.delete(f"/api/v1/employers/{employer.id}").status_code == 204
    db.expire_all()  # the test shares one session; real requests get a fresh one
    assert db.get(Job, job_id) is None


def test_write_endpoints_require_api_key_when_configured(settings: Settings, db: Any) -> None:
    from job_radar.config.database import get_db

    locked = settings.model_copy(update={"api_key": "k"})
    app = create_app(locked)
    app.dependency_overrides[get_settings] = lambda: locked
    app.dependency_overrides[get_db] = lambda: db
    client = TestClient(app)
    assert client.post("/api/v1/employers", json=PAYLOAD).status_code == 401
    assert client.get("/api/v1/employers").status_code == 200  # reads stay open
    ok = client.post("/api/v1/employers", json=PAYLOAD, headers={"X-API-Key": "k"})
    assert ok.status_code == 201


def test_with_jobs_filter_lists_only_employers_with_open_jobs(client: TestClient, db: Any) -> None:
    hiring = make_employer(db, "hiring")
    make_employer(db, "placeholder")
    closed_only = make_employer(db, "closedonly")
    make_job(db, hiring, "1")
    make_job(db, closed_only, "2", status=JobStatus.closed)

    everyone = client.get("/api/v1/employers").json()
    with_jobs = client.get("/api/v1/employers", params={"with_jobs": True}).json()

    assert everyone["total"] == 3
    assert [e["slug"] for e in with_jobs["items"]] == ["hiring"]
    assert with_jobs["total"] == 1


def test_search_matches_name_slug_url_and_country(client: TestClient, db: Any) -> None:
    make_employer(db, "kcb", name="KCB Group", country="Kenya")
    make_employer(db, "stripe", name="Stripe", country="USA")

    def slugs(q: str) -> list[str]:
        return [e["slug"] for e in client.get("/api/v1/employers", params={"q": q}).json()["items"]]

    assert slugs("kcb gr") == ["kcb"]
    assert slugs("STRIPE") == ["stripe"]
    assert slugs("usa") == ["stripe"]
    assert slugs("stripe.example.com") == ["stripe"]
    assert slugs("%") == []

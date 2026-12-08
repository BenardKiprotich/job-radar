"""The employer inbox: add (checked), accept (creates the employer), dismiss, delete, scan."""

from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from job_radar.modules.discovery import service as discovery_service
from job_radar.modules.discovery.schemas import DiscoverOut
from job_radar.modules.employers.models import AtsType
from tests.factories import make_employer, make_job


def found(**over: Any) -> DiscoverOut:
    data: dict[str, Any] = {
        "url": "https://careers.finserve.africa", "detected": True, "ats_type": AtsType.greenhouse,
        "ats_identifier": "finserve", "matched_url": "https://boards.greenhouse.io/finserve",
        "selector_config": None, "suggested_name": "Finserve", "suggested_slug": "finserve",
        "verified": True, "jobs_found": 4, "sample_titles": ["Java Developer"],
        "already_tracked_as": None, "notes": [],
    }  # fmt: skip
    data.update(over)
    return DiscoverOut(**data)


@pytest.fixture
def stub(monkeypatch: pytest.MonkeyPatch) -> dict[str, DiscoverOut]:
    state = {"result": found()}
    monkeypatch.setattr(discovery_service, "discover", lambda db, url, settings: state["result"])
    return state


def add(client: TestClient, url: str = "https://careers.finserve.africa/", **extra: Any) -> Any:
    return client.post("/api/v1/employers/suggestions", json={"careers_url": url, **extra})


def test_add_checks_the_page_keeps_it_and_refuses_a_duplicate(
    client: TestClient, stub: dict[str, DiscoverOut]
) -> None:
    response = add(client, name="Finserve Africa", note="Payments, Nairobi")
    assert response.status_code == 201
    body = response.json()
    assert (
        body["status"] == "new" and body["source"] == "manual" and body["name"] == "Finserve Africa"
    )
    assert body["discovery"]["verified"] is True and body["discovery"]["jobs_found"] == 4
    assert add(client, url="https://CAREERS.finserve.africa").status_code == 409  # same page
    assert [
        s["id"] for s in client.get("/api/v1/employers/suggestions?status=new").json()["items"]
    ] == [body["id"]]
    assert client.get("/api/v1/employers/suggestions?status=dismissed").json()["items"] == []


def test_accept_creates_the_employer_with_a_free_slug(
    client: TestClient, db: Session, stub: dict[str, DiscoverOut]
) -> None:
    make_employer(db, "finserve")  # the slug is taken: the new one gets a suffix
    db.commit()
    suggestion = add(client).json()
    response = client.post(f"/api/v1/employers/suggestions/{suggestion['id']}/accept")
    assert response.status_code == 201
    employer = response.json()
    assert employer["slug"] == "finserve-2" and employer["ats_identifier"] == "finserve"
    assert employer["is_active"] is True and employer["ats_type"] == "greenhouse"
    after = client.get("/api/v1/employers/suggestions").json()["items"][0]
    assert after["status"] == "accepted" and after["employer_id"] == employer["id"]
    assert (
        client.post(f"/api/v1/employers/suggestions/{suggestion['id']}/accept").status_code == 409
    )


def test_accept_refuses_a_page_with_no_readable_source_and_a_tracked_one(
    client: TestClient, stub: dict[str, DiscoverOut]
) -> None:
    stub["result"] = found(detected=False, verified=False, ats_type=None, ats_identifier=None)
    suggestion = add(client).json()
    response = client.post(f"/api/v1/employers/suggestions/{suggestion['id']}/accept")
    assert response.status_code == 400 and "selectors" in response.json()["error"]["message"]
    assert client.get("/api/v1/employers/suggestions").json()["items"][0]["status"] == "new"
    stub["result"] = found(already_tracked_as="finserve-old")
    assert (
        client.post(f"/api/v1/employers/suggestions/{suggestion['id']}/accept").status_code == 409
    )


def test_recheck_dismiss_and_delete(client: TestClient, stub: dict[str, DiscoverOut]) -> None:
    suggestion = add(client).json()
    stub["result"] = found(jobs_found=9)
    assert (
        client.post(f"/api/v1/employers/suggestions/{suggestion['id']}/check").json()["discovery"][
            "jobs_found"
        ]
        == 9
    )
    assert (
        client.post(f"/api/v1/employers/suggestions/{suggestion['id']}/dismiss").json()["status"]
        == "dismissed"
    )
    assert client.delete(f"/api/v1/employers/suggestions/{suggestion['id']}").status_code == 204
    assert client.delete(f"/api/v1/employers/suggestions/{suggestion['id']}").status_code == 404
    assert client.post("/api/v1/employers/suggestions/999/check").status_code == 404


def test_scan_adds_careers_links_from_adverts_once_and_skips_tracked_hosts(
    client: TestClient, db: Session, no_age_limit: None
) -> None:
    employer = make_employer(db, "acme")  # careers_url host: acme.example.com
    make_job(
        db, employer, "1", "Dev",
        description_text=(
            "Apply at https://boards.greenhouse.io/globex or see https://acme.example.com/jobs/1 "
            "and https://careers.initech.co.ke/openings. Read https://news.example.org/story."
        ),
    )  # fmt: skip
    db.commit()
    first = client.post("/api/v1/employers/suggestions/scan").json()
    assert first == {
        "added": 2,
        "examined_hosts": 3,
    }  # globex board + initech careers; news is no careers page
    urls = {s["careers_url"] for s in client.get("/api/v1/employers/suggestions").json()["items"]}
    assert urls == {"https://boards.greenhouse.io/globex", "https://careers.initech.co.ke/openings"}
    assert all(
        s["source"] == "advert" and s["discovery"] is None
        for s in client.get("/api/v1/employers/suggestions").json()["items"]
    )
    assert client.post("/api/v1/employers/suggestions/scan").json()["added"] == 0  # not again

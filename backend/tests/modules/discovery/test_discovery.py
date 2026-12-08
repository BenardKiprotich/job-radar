from typing import Any

import httpx
import pytest
import respx
from fastapi.testclient import TestClient

from job_radar.modules.discovery import service
from job_radar.modules.discovery.detect import detect_in_text, suggest_name, suggest_slug
from job_radar.modules.employers.models import AtsType
from tests.factories import make_employer


@pytest.mark.parametrize(
    ("url", "ats", "identifier"),
    [
        ("https://boards.greenhouse.io/acme", AtsType.greenhouse, "acme"),
        ("https://job-boards.greenhouse.io/acme/jobs/123", AtsType.greenhouse, "acme"),
        ("https://boards.greenhouse.io/embed/job_board?for=acme", AtsType.greenhouse, "acme"),
        ("https://jobs.lever.co/acme/abc-123", AtsType.lever, "acme"),
        ("https://jobs.ashbyhq.com/acme", AtsType.ashby, "acme"),
        ("https://apply.workable.com/acme/", AtsType.workable, "acme"),
        ("https://careers.smartrecruiters.com/AcmeCo", AtsType.smartrecruiters, "AcmeCo"),
        ("https://acme.bamboohr.com/careers", AtsType.bamboohr, "acme"),
        (
            "https://absa.wd3.myworkdayjobs.com/en-US/ABSAcareersite/job/Nairobi/x_1",
            AtsType.workday,
            "absa.wd3.myworkdayjobs.com/absa/ABSAcareersite",
        ),
        (
            "https://acme.wd3.myworkdayjobs.com/wday/cxs/acme/AcmeCareers/jobs",
            AtsType.workday,
            "acme.wd3.myworkdayjobs.com/acme/AcmeCareers",
        ),
        ("https://api.lever.co/v0/postings/acme?mode=json", AtsType.lever, "acme"),
        (
            "https://api.smartrecruiters.com/v1/companies/AcmeCo/postings?limit=100",
            AtsType.smartrecruiters,
            "AcmeCo",
        ),
        (
            "https://x.fa.em2.oraclecloud.com/hcmRestApi/resources/latest/recruitingCEJobRequisitions?finder=findReqs;siteNumber=CX_2001",
            AtsType.oracle_cloud,
            "x.fa.em2.oraclecloud.com/CX_2001",
        ),
        (
            "https://britam.taleo.net/careersection/ke/jobsearch.ftl",
            AtsType.taleo,
            "britam.taleo.net/ke",
        ),
        (
            "https://hcxx.fa.em2.oraclecloud.com/hcmUI/CandidateExperience/en/sites/CX_1/jobs",
            AtsType.oracle_cloud,
            "hcxx.fa.em2.oraclecloud.com/CX_1",
        ),
    ],
)
def test_detects_ats_and_identifier_from_urls(url: str, ats: AtsType, identifier: str) -> None:
    found = detect_in_text(url)
    assert found is not None
    assert (found.ats_type, found.ats_identifier) == (ats, identifier)


def test_detects_board_linked_from_a_page() -> None:
    html = '<html><a href="/about">About</a><a href="https://jobs.lever.co/acme">Jobs</a></html>'
    found = detect_in_text(html)
    assert found is not None and found.ats_identifier == "acme"


def test_unknown_page_is_not_guessed() -> None:
    assert detect_in_text("<html><a href='https://acme.co.ke/vacancies'>x</a></html>") is None


def test_name_and_slug_suggestions() -> None:
    assert (
        suggest_name("<title>Careers at KCB Group | KCB</title>", "x.com") == "Careers at KCB Group"
    )
    assert suggest_name("", "careers.safaricom.co.ke") == "Safaricom"
    assert suggest_slug("KCB Group Ltd.") == "kcb-group-ltd"


@pytest.fixture(autouse=True)
def _public_host(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(service, "_check_public_http_url", lambda url: "acme.co.ke")


@respx.mock
def test_endpoint_detects_verifies_and_flags_duplicates(client: TestClient, db: Any) -> None:
    respx.get("https://acme.co.ke/careers").mock(
        return_value=httpx.Response(
            200,
            text='<title>Acme Kenya | Careers</title><a href="https://jobs.lever.co/acme">j</a>',
        )
    )
    respx.get("https://api.lever.co/v0/postings/acme").mock(
        return_value=httpx.Response(
            200,
            json=[
                {
                    "id": "1",
                    "text": "Backend Engineer",
                    "hostedUrl": "https://jobs.lever.co/acme/1",
                    "categories": {"location": "Nairobi"},
                    "createdAt": 1760000000000,
                }
            ],
        )
    )
    make_employer(db, "acme-existing", ats_type=AtsType.lever, ats_identifier="acme")

    body = client.post(
        "/api/v1/employers/discover", json={"url": "https://acme.co.ke/careers"}
    ).json()

    assert body["detected"] is True
    assert (body["ats_type"], body["ats_identifier"]) == ("lever", "acme")
    assert body["suggested_name"] == "Acme Kenya"
    assert body["verified"] is True
    assert body["sample_titles"] == ["Backend Engineer"]
    assert body["already_tracked_as"] == "acme-existing"


@respx.mock
def test_endpoint_reports_page_without_ats(client: TestClient) -> None:
    respx.get("https://acme.co.ke/careers").mock(return_value=httpx.Response(200, text="<p>hi</p>"))
    body = client.post(
        "/api/v1/employers/discover", json={"url": "https://acme.co.ke/careers"}
    ).json()
    assert body["detected"] is False
    assert body["verified"] is False
    assert any("generic_html" in n for n in body["notes"])


def test_private_hosts_are_rejected(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.undo()
    response = client.post("/api/v1/employers/discover", json={"url": "http://127.0.0.1/admin"})
    assert response.status_code == 400

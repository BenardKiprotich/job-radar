import asyncio
import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from xml.etree import ElementTree as ET

import httpx
import pytest
import respx

from job_radar.modules.employers.models import AtsType, Employer
from job_radar.modules.sources.ashby import AshbySource
from job_radar.modules.sources.base import RawJob, SourceError
from job_radar.modules.sources.greenhouse import GreenhouseSource
from job_radar.modules.sources.http import HttpFetcher
from job_radar.modules.sources.lever import LeverSource
from job_radar.modules.sources.smartrecruiters import SmartRecruitersSource
from job_radar.modules.sources.workable import WorkableSource

FIXTURES = Path(__file__).parents[2] / "fixtures"


def load(name: str) -> Any:
    return json.loads((FIXTURES / f"{name}.json").read_text())


def employer(ats_type: AtsType, identifier: str | None = "acme") -> Employer:
    return Employer(
        name="Acme", slug="acme", careers_url="https://acme.example.com", ats_type=ats_type,
        ats_identifier=identifier,
    )  # fmt: skip


def fetch(source_cls: Any, emp: Employer, **kwargs: Any) -> list[RawJob]:
    async def go() -> list[RawJob]:
        async with httpx.AsyncClient() as client:
            fetcher = HttpFetcher(client, max_retries=0, backoff_seconds=0, host_delay_seconds=0)
            jobs: list[RawJob] = await source_cls(fetcher, **kwargs).fetch(emp)
            return jobs

    return asyncio.run(go())


@respx.mock
def test_greenhouse() -> None:
    route = respx.get("https://boards-api.greenhouse.io/v1/boards/acme/jobs").mock(
        return_value=httpx.Response(200, json=load("greenhouse"))
    )
    jobs = fetch(GreenhouseSource, employer(AtsType.greenhouse))
    assert route.calls[0].request.url.params["content"] == "true"
    assert len(jobs) == 2
    first = jobs[0]
    assert first.external_id == "8860302002"
    assert first.title == "Account Executive - France"
    assert first.url.startswith("https://job-boards.greenhouse.io/gitlab/jobs/")
    assert first.location == "Remote, France"
    assert first.is_remote is True
    assert first.department == "EMEA - Commercial"
    assert first.posted_at is not None
    assert first.posted_at.utcoffset().total_seconds() == 0  # type: ignore[union-attr]
    assert "<" not in first.description_text  # HTML stripped


@respx.mock
def test_lever() -> None:
    respx.get("https://api.lever.co/v0/postings/acme").mock(
        return_value=httpx.Response(200, json=load("lever"))
    )
    jobs = fetch(LeverSource, employer(AtsType.lever))
    assert len(jobs) == 2
    first = jobs[0]
    assert first.external_id == "ad208490-4052-4f91-a57e-433f2d1e484b"
    assert first.title == "Customer Success Manager"
    assert first.employment_type == "Regular Full Time (Salary)"
    assert first.department == "Customer Success"
    assert first.salary_text == "85000-175000 USD per-year-salary"
    assert first.posted_at is not None
    assert first.description_text.startswith("This is a test job")


@respx.mock
def test_ashby() -> None:
    respx.get("https://api.ashbyhq.com/posting-api/job-board/acme").mock(
        return_value=httpx.Response(200, json=load("ashby"))
    )
    jobs = fetch(AshbySource, employer(AtsType.ashby))
    assert len(jobs) == 2
    first = jobs[0]
    assert first.external_id == "7458d4e9-da2e-47bd-98cb-adfda43d42b2"
    assert first.is_remote is True
    assert first.employment_type == "FullTime"
    assert first.url == "https://jobs.ashbyhq.com/ashby/7458d4e9-da2e-47bd-98cb-adfda43d42b2"
    assert first.posted_at is not None
    assert first.salary_text and "110K" in first.salary_text


@respx.mock
def test_workable() -> None:
    respx.get("https://apply.workable.com/api/v1/widget/accounts/acme").mock(
        return_value=httpx.Response(200, json=load("workable"))
    )
    jobs = fetch(WorkableSource, employer(AtsType.workable))
    assert [j.external_id for j in jobs] == ["ABC123DEF4", "XYZ987UVW6"]
    assert jobs[0].location == "Nairobi, Kenya"
    assert jobs[0].is_remote is True
    assert jobs[0].description_text == "Build APIs with\nJava\nand Spring."
    assert jobs[1].url.endswith("/XYZ987UVW6/apply")  # falls back to application_url


SR = "https://api.smartrecruiters.com/v1/companies/acme/postings"


def _sr_detail(posting_id: str, description: str = "<p>Build services.</p>") -> dict[str, Any]:
    return {
        "id": posting_id,
        "location": {
            "fullLocation": "Nairobi, Nairobi County, Kenya",
            "city": "Nairobi",
            "country": "ke",
        },
        "typeOfEmployment": {"id": "permanent", "label": "Full-time"},
        "jobAd": {
            "sections": {
                "companyDescription": {"text": "<p>We are a big group.</p>"},
                "jobDescription": {"text": description},
                "qualifications": {"text": "<ul><li>Java</li></ul>"},
            }
        },
    }


@respx.mock
def test_smartrecruiters_paginates_and_reads_details() -> None:
    data = load("smartrecruiters")
    page1 = {**data, "totalFound": 150, "content": [data["content"][0]]}
    page2 = {**data, "offset": 100, "totalFound": 150, "content": [data["content"][1]]}
    listing = respx.get(SR).mock(
        side_effect=[httpx.Response(200, json=page1), httpx.Response(200, json=page2)]
    )
    respx.get(f"{SR}/744000012345678").mock(
        return_value=httpx.Response(200, json=_sr_detail("744000012345678"))
    )
    respx.get(f"{SR}/744000087654321").mock(return_value=httpx.Response(404))  # detail optional
    jobs = fetch(SmartRecruitersSource, employer(AtsType.smartrecruiters))

    assert listing.call_count == 2
    assert listing.calls[1].request.url.params["offset"] == "100"
    assert listing.calls[0].request.url.params["destination"] == "PUBLIC"
    assert [j.external_id for j in jobs] == ["744000012345678", "744000087654321"]
    first, second = jobs
    assert first.url == "https://jobs.smartrecruiters.com/acme/744000012345678"
    assert first.location == "Nairobi, Nairobi County, Kenya"
    assert first.employment_type == "Full-time"
    assert first.description_text == "Build services.\n\nJava"  # company boilerplate excluded
    assert second.is_remote is True
    assert second.description_text == ""  # kept from the list although its detail failed


@respx.mock
def test_smartrecruiters_country_filter_and_job_url_template() -> None:
    data = load("smartrecruiters")
    listing = respx.get(SR).mock(
        return_value=httpx.Response(
            200, json={**data, "totalFound": 1, "content": [data["content"][0]]}
        )
    )
    respx.get(f"{SR}/744000012345678").mock(
        return_value=httpx.Response(200, json=_sr_detail("744000012345678"))
    )
    emp = employer(AtsType.smartrecruiters)
    emp.selector_config = {
        "country": "ke",
        "job_url_template": "https://www.example.com/careers/job-detail?jobID={id}",
    }
    jobs = fetch(SmartRecruitersSource, emp)

    params = listing.calls[0].request.url.params
    assert (params["country"], params["destination"]) == ("ke", "PUBLIC")
    assert jobs[0].url == "https://www.example.com/careers/job-detail?jobID=744000012345678"


@respx.mock
def test_unexpected_shape_is_source_error() -> None:
    respx.get("https://boards-api.greenhouse.io/v1/boards/acme/jobs").mock(
        return_value=httpx.Response(200, json={"nope": 1})
    )
    with pytest.raises(SourceError, match="Unexpected Greenhouse"):
        fetch(GreenhouseSource, employer(AtsType.greenhouse))


def test_missing_identifier_is_source_error() -> None:
    with pytest.raises(SourceError, match="ats_identifier"):
        fetch(GreenhouseSource, employer(AtsType.greenhouse, identifier=None))


# ---- Kenyan sources: Oracle Recruiting Cloud and WordPress RSS feeds -----------------

ORACLE = "eoin.fa.em3.oraclecloud.com"
ORACLE_API = f"https://{ORACLE}/hcmRestApi/resources/latest"


@respx.mock
def test_oracle_cloud() -> None:
    from job_radar.modules.sources.oracle_cloud import OracleCloudSource

    listing = respx.get(f"{ORACLE_API}/recruitingCEJobRequisitions").mock(
        return_value=httpx.Response(200, json=load("oracle_list"))
    )
    for job_id in ("6615", "6674"):
        respx.get(f"{ORACLE_API}/recruitingCEJobRequisitionDetails", params__contains={}).mock(
            side_effect=lambda request, ids=job_id: (
                httpx.Response(200, json=load(f"oracle_detail_{ids}"))
                if f'Id="{ids}"' in str(request.url.params.get("finder"))
                else httpx.Response(404)
            )
        )
    emp = employer(AtsType.oracle_cloud, identifier=f"{ORACLE}/CX_3001")
    jobs = fetch(OracleCloudSource, emp)

    finder = str(listing.calls[0].request.url.params["finder"])
    assert finder.startswith("findReqs;siteNumber=CX_3001,limit=")
    by_id = {j.external_id: j for j in jobs}
    assert set(by_id) == {"6615", "6674"}
    kenya = by_id["6674"]
    assert kenya.title == "Senior Relationship Manager, Infrastructure & Energy"
    assert kenya.location == "Kenya"
    assert kenya.url == f"https://{ORACLE}/hcmUI/CandidateExperience/en/sites/CX_3001/job/6674"
    assert kenya.posted_at is not None
    assert len(kenya.description_text) > 50  # came from the detail request
    assert by_id["6615"].location == "Rwanda"


def test_oracle_cloud_bad_identifier() -> None:
    from job_radar.modules.sources.oracle_cloud import OracleCloudSource

    with pytest.raises(SourceError, match="host>/<siteNumber"):
        fetch(OracleCloudSource, employer(AtsType.oracle_cloud, identifier="CX_3001"))


NOW = datetime(2026, 10, 12, tzinfo=UTC)
FEED_URL = "https://careers.example.co.ke/?feed=job_feed"


def feed_links() -> list[str]:
    root = ET.fromstring((FIXTURES / "wordpress_cic.xml").read_bytes())
    return [it.findtext("link") or "" for it in root.findall("./channel/item")]


def mock_details(expiry: str = "Closes: October 15, 2026") -> None:
    """Every posting page carries a deadline line (like CIC's `li.application-deadline`)."""
    for link in feed_links():
        respx.get(link).mock(
            return_value=httpx.Response(200, html=f"<html><body><p>{expiry}</p></body></html>")
        )


@respx.mock
def test_wordpress_feed_fallback_uses_age_window_and_reads_deadline() -> None:
    from job_radar.modules.sources.wordpress import WordPressSource

    feed = (FIXTURES / "wordpress_cic.xml").read_bytes()
    empty = b'<?xml version="1.0"?><rss version="2.0"><channel><title>x</title></channel></rss>'
    route = respx.get("https://careers.example.co.ke/").mock(
        side_effect=[httpx.Response(200, content=feed), httpx.Response(200, content=empty)]
    )
    mock_details("Closes: October 15, 2026")
    jobs = fetch(
        WordPressSource, employer(AtsType.wordpress, identifier=FEED_URL), clock=lambda: NOW
    )

    assert route.calls[0].request.url.params["feed"] == "job_feed"
    assert route.calls[1].request.url.params["paged"] == "2"
    assert len(jobs) == 2
    first = jobs[0]
    assert first.title == "ACTUARIAL MANAGER"
    assert first.location == "Nairobi"
    assert first.employment_type == "Full Time"
    assert first.posted_at is not None
    assert first.expires_at == datetime(2026, 10, 15, tzinfo=UTC)
    assert "<" not in first.description_text


@respx.mock
def test_wordpress_visible_listing_decides_what_is_live() -> None:
    from job_radar.modules.sources.wordpress import WordPressSource

    links = feed_links()
    # The employer's page shows only the first posting (second one is archived/hidden).
    respx.get("https://careers.example.co.ke/vacancies/").mock(
        return_value=httpx.Response(
            200,
            html=f'<html><nav><a href="/about">About</a></nav><a href="{links[0]}#apply">Apply</a></html>',
        )
    )
    respx.get("https://careers.example.co.ke/vacancies/page/2/").mock(
        return_value=httpx.Response(404)
    )
    respx.get("https://careers.example.co.ke/").mock(
        return_value=httpx.Response(200, content=(FIXTURES / "wordpress_cic.xml").read_bytes())
    )
    mock_details("Job Ad expires on August 17th, 2026")
    emp = employer(AtsType.wordpress, identifier=FEED_URL)
    emp.selector_config = {"visible_listing_url": "https://careers.example.co.ke/vacancies/"}

    jobs = fetch(WordPressSource, emp, clock=lambda: NOW)
    assert [j.url for j in jobs] == [links[0]]
    assert jobs[0].expires_at == datetime(2026, 8, 17, tzinfo=UTC)  # kept; the sync drops it


@respx.mock
def test_wordpress_reads_visible_vacancies_the_stale_feed_lacks() -> None:
    from job_radar.modules.sources.wordpress import WordPressSource

    base = "https://careers.example.co.ke"
    respx.get(f"{base}/vacancies/").mock(
        return_value=httpx.Response(
            200,
            html=(
                '<html><a href="/jobs/new-engineer/">x</a><a href="/jobs/">all</a>'
                '<a href="/about/">About</a></html>'
            ),
        )
    )
    respx.get(f"{base}/vacancies/page/2/").mock(return_value=httpx.Response(404))
    respx.get(f"{base}/").mock(  # the feed is stale: none of its items is on the listing
        return_value=httpx.Response(200, content=(FIXTURES / "wordpress_cic.xml").read_bytes())
    )
    respx.get(f"{base}/jobs/new-engineer/").mock(
        return_value=httpx.Response(
            200,
            html=(
                '<html><head><meta property="og:title" content="New Engineer | Acme"></head>'
                "<body><main><nav>Menu</nav><h2>New Engineer</h2>"
                "<p>Job Ad expires on  November 9th, 2026</p>"
                '<div class="prose"><p>Build things.</p></div></main></body></html>'
            ),
        )
    )
    emp = employer(AtsType.wordpress, identifier=FEED_URL)
    emp.selector_config = {
        "visible_listing_url": f"{base}/vacancies/",
        "vacancy_path_prefix": "/jobs/",
        "description_selector": "div.prose",
    }

    jobs = fetch(WordPressSource, emp, clock=lambda: NOW)
    assert [j.title for j in jobs] == ["New Engineer"]
    assert jobs[0].url == f"{base}/jobs/new-engineer/"
    assert jobs[0].expires_at == datetime(2026, 11, 9, tzinfo=UTC)
    assert "Build things." in jobs[0].description_text
    assert jobs[0].description_text == "Build things."


@respx.mock
def test_wordpress_empty_visible_listing_means_no_vacancies_and_skips_the_feed() -> None:
    from job_radar.modules.sources.wordpress import WordPressSource

    respx.get("https://careers.example.co.ke/vacancies/").mock(
        return_value=httpx.Response(
            200, html="<html><p>We currently do not have an opening.</p></html>"
        )
    )
    feed_route = respx.get("https://careers.example.co.ke/").mock(return_value=httpx.Response(500))
    emp = employer(AtsType.wordpress, identifier=FEED_URL)
    emp.selector_config = {"visible_listing_url": "https://careers.example.co.ke/vacancies/"}

    assert fetch(WordPressSource, emp, clock=lambda: NOW) == []
    assert not feed_route.called


@respx.mock
def test_wordpress_job_manager_ajax_listing() -> None:
    from job_radar.modules.sources.wordpress import WordPressSource

    links = feed_links()
    listing_html = f'<li class="job_listing"><a href="{links[1]}"><h3>x</h3></a></li>'
    ajax = respx.get("https://careers.example.co.ke/jm-ajax/get_listings/").mock(
        return_value=httpx.Response(200, json={"html": listing_html, "max_num_pages": 1})
    )
    respx.get("https://careers.example.co.ke/").mock(
        return_value=httpx.Response(200, content=(FIXTURES / "wordpress_cic.xml").read_bytes())
    )
    mock_details("Closing date: 30/11/2026")
    emp = employer(AtsType.wordpress, identifier=FEED_URL)
    emp.selector_config = {"job_manager_ajax": True}

    jobs = fetch(WordPressSource, emp, clock=lambda: NOW)
    assert ajax.calls[0].request.url.params["page"] == "1"
    assert [j.url for j in jobs] == [links[1]]
    assert jobs[0].expires_at == datetime(2026, 11, 30, tzinfo=UTC)


@respx.mock
def test_wordpress_feed_without_location_fields() -> None:
    from job_radar.modules.sources.wordpress import WordPressSource

    feed = (FIXTURES / "wordpress_coop.xml").read_bytes()
    respx.get("https://bank.example.co.ke/careers/feed/").mock(
        side_effect=[httpx.Response(200, content=feed), httpx.Response(404)]
    )
    root = ET.fromstring(feed)
    for item in root.findall("./channel/item"):  # postings pages without any deadline text
        respx.get(item.findtext("link") or "").mock(
            return_value=httpx.Response(200, html="<p>No date</p>")
        )
    jobs = fetch(
        WordPressSource,
        employer(AtsType.wordpress, identifier="https://bank.example.co.ke/careers/feed/"),
        clock=lambda: NOW,
    )
    assert [j.title for j in jobs] == [
        "Portfolio Manager – Alternative Investments(CISL)",  # noqa: RUF001
        "Network Engineer",
    ]
    assert all(j.location is None and j.expires_at is None for j in jobs)


@respx.mock
def test_wordpress_invalid_feed_is_source_error() -> None:
    from job_radar.modules.sources.wordpress import WordPressSource

    respx.get("https://bank.example.co.ke/feed/").mock(
        return_value=httpx.Response(200, text="<html>nope")
    )
    with pytest.raises(SourceError, match="not valid XML"):
        fetch(
            WordPressSource,
            employer(AtsType.wordpress, identifier="https://bank.example.co.ke/feed/"),
        )


@respx.mock
def test_wordpress_ignores_postings_older_than_max_age_and_stops_paging() -> None:
    from job_radar.modules.sources.wordpress import WordPressSource

    feed = (FIXTURES / "wordpress_cic.xml").read_bytes()  # items published 23 Sep 2026
    route = respx.get("https://careers.example.co.ke/").mock(
        return_value=httpx.Response(200, content=feed)
    )
    emp = employer(AtsType.wordpress, identifier="https://careers.example.co.ke/?feed=job_feed")
    mock_details()

    def at(day: int) -> Any:
        return lambda: datetime(2026, 10, day, tzinfo=UTC)

    assert len(fetch(WordPressSource, emp, clock=at(12))) == 2  # 19 days old: inside 60d window
    route.reset()
    emp.selector_config = {"max_age_days": 10}
    assert fetch(WordPressSource, emp, clock=at(12)) == []  # older than the override
    assert route.call_count == 1  # stopped at the first old item


# ---- Workday (Absa) ------------------------------------------------------------------

WORKDAY = "https://absa.wd3.myworkdayjobs.com/wday/cxs/absa/ABSAcareersite"


@respx.mock
def test_workday_lists_pages_and_reads_details() -> None:
    from job_radar.modules.sources.workday import WorkdaySource

    listing = load("workday_list")
    list_route = respx.post(f"{WORKDAY}/jobs").mock(return_value=httpx.Response(200, json=listing))
    ke, za = listing["jobPostings"]
    respx.get(f"{WORKDAY}{ke['externalPath']}").mock(
        return_value=httpx.Response(200, json=load("workday_detail_ke"))
    )
    respx.get(f"{WORKDAY}{za['externalPath']}").mock(
        return_value=httpx.Response(200, json=load("workday_detail_za"))
    )
    emp = employer(AtsType.workday, identifier="absa.wd3.myworkdayjobs.com/absa/ABSAcareersite")
    jobs = {j.external_id: j for j in fetch(WorkdaySource, emp)}

    body = json.loads(list_route.calls[0].request.content)
    assert body == {"appliedFacets": {}, "limit": 20, "offset": 0, "searchText": ""}
    assert len(jobs) == 2
    kenya = next(j for j in jobs.values() if "Kenya" in j.title)
    assert kenya.location is not None
    assert kenya.location.endswith(", Kenya")
    assert kenya.posted_at is not None
    assert kenya.expires_at is not None
    assert kenya.employment_type == "Full time"
    assert len(kenya.description_text) > 50
    other = next(j for j in jobs.values() if j is not kenya)
    assert other.location is not None
    assert other.location.endswith("South Africa")


@respx.mock
def test_workday_pages_through_every_posting_although_total_is_only_on_page_one() -> None:
    from job_radar.modules.sources.workday import WorkdaySource

    def answer(request: httpx.Request) -> httpx.Response:
        offset = json.loads(request.content)["offset"]
        count = min(20, 45 - offset)
        postings = [
            {"title": f"Job {offset + i}", "externalPath": f"/job/{offset + i}"}
            for i in range(count)
        ]
        # Workday reports the total on the first page only; later pages say 0.
        return httpx.Response(
            200, json={"total": 45 if offset == 0 else 0, "jobPostings": postings}
        )

    respx.post(f"{WORKDAY}/jobs").mock(side_effect=answer)

    def detail(request: httpx.Request) -> httpx.Response:
        body = load("workday_detail_ke")
        body["jobPostingInfo"]["jobReqId"] = request.url.path.rsplit("/", 1)[-1]
        return httpx.Response(200, json=body)

    respx.get(url__regex=rf"{WORKDAY}/job/\d+").mock(side_effect=detail)
    emp = employer(AtsType.workday, identifier="absa.wd3.myworkdayjobs.com/absa/ABSAcareersite")

    assert len(fetch(WorkdaySource, emp)) == 45


@respx.mock
def test_workday_skips_postings_it_marks_hidden_or_not_applicable() -> None:
    from job_radar.modules.sources.workday import WorkdaySource

    listing = load("workday_list")
    respx.post(f"{WORKDAY}/jobs").mock(return_value=httpx.Response(200, json=listing))
    ke, za = listing["jobPostings"]
    hidden = load("workday_detail_ke")
    hidden["jobPostingInfo"]["posted"] = False
    closed = load("workday_detail_za")
    closed["jobPostingInfo"]["canApply"] = False
    respx.get(f"{WORKDAY}{ke['externalPath']}").mock(return_value=httpx.Response(200, json=hidden))
    respx.get(f"{WORKDAY}{za['externalPath']}").mock(return_value=httpx.Response(200, json=closed))
    emp = employer(AtsType.workday, identifier="absa.wd3.myworkdayjobs.com/absa/ABSAcareersite")

    assert fetch(WorkdaySource, emp) == []


def test_workday_bad_identifier() -> None:
    from job_radar.modules.sources.workday import WorkdaySource

    with pytest.raises(SourceError, match="host>/<tenant>/<site"):
        fetch(WorkdaySource, employer(AtsType.workday, identifier="absa.wd3.myworkdayjobs.com"))


# ---- Taleo (Britam) ------------------------------------------------------------------

TALEO = "https://britam.taleo.net/careersection"


def taleo_detail(contest: str) -> str:
    return (FIXTURES / f"taleo_detail_{contest}.html").read_text()


@respx.mock
def test_taleo_reads_list_and_detail_pages() -> None:
    from job_radar.modules.sources.taleo import TaleoSource

    respx.get(f"{TALEO}/ke/jobsearch.ftl").mock(
        return_value=httpx.Response(200, text='<a href="x?portal=101430233&lang=en">search</a>')
    )
    search = respx.post(f"{TALEO}/rest/jobboard/searchjobs").mock(
        return_value=httpx.Response(200, json=load("taleo_search"))
    )
    for contest in ("26000069", "26000068", "26000066"):
        respx.get(f"{TALEO}/ke/jobdetail.ftl", params={"job": contest}).mock(
            return_value=httpx.Response(200, text=taleo_detail(contest))
        )
    emp = employer(AtsType.taleo, identifier="britam.taleo.net/ke")
    jobs = {j.external_id: j for j in fetch(TaleoSource, emp)}

    request = search.calls[0].request
    assert request.url.params["portal"] == "101430233"
    assert request.headers["tzname"] == "Africa/Nairobi"  # Taleo 500s without it
    assert json.loads(request.content)["pageNo"] == 1
    assert set(jobs) == {"26000069", "26000068", "26000066"}

    manager = jobs["26000069"]
    assert manager.title == "Assistant Finance Manager - BAM"
    assert manager.location == "Nairobi, Kenya"
    assert manager.employment_type == "Permanent, Full-time"
    assert manager.posted_at == datetime(2026, 10, 5, tzinfo=UTC)
    assert manager.expires_at == datetime(2026, 10, 12, tzinfo=UTC)  # the "unposting date"
    assert manager.description_text.startswith("Job Purpose")
    assert manager.url == f"{TALEO}/ke/jobdetail.ftl?job=26000069&lang=en"

    assert jobs["26000068"].expires_at is None  # no unposting date published
    assert jobs["26000068"].employment_type == "Full-time"
    # list says "Multiple Locations": the detail page's real location is used
    assert jobs["26000066"].location == "Kigali, Rwanda"


@respx.mock
def test_taleo_pages_until_total() -> None:
    from job_radar.modules.sources.taleo import TaleoSource

    respx.get(f"{TALEO}/ke/jobsearch.ftl").mock(return_value=httpx.Response(200, text="portal=1"))
    base = load("taleo_search")
    first = {
        **base,
        "requisitionList": base["requisitionList"][:2],
        "pagingData": {"totalCount": 3},
    }
    second = {
        **base,
        "requisitionList": base["requisitionList"][2:],
        "pagingData": {"totalCount": 3},
    }
    route = respx.post(f"{TALEO}/rest/jobboard/searchjobs").mock(
        side_effect=[httpx.Response(200, json=first), httpx.Response(200, json=second)]
    )
    respx.get(f"{TALEO}/ke/jobdetail.ftl").mock(
        return_value=httpx.Response(404)
    )  # details optional
    jobs = fetch(TaleoSource, employer(AtsType.taleo, identifier="britam.taleo.net/ke"))
    assert route.call_count == 2
    assert len(jobs) == 3  # kept from the list even though details failed
    assert all(j.description_text == "" and j.expires_at is None for j in jobs)


def test_taleo_bad_identifier() -> None:
    from job_radar.modules.sources.taleo import TaleoSource

    with pytest.raises(SourceError, match="host>/<careerSection"):
        fetch(TaleoSource, employer(AtsType.taleo, identifier="britam.taleo.net"))


def test_taleo_location_formatting() -> None:
    from job_radar.modules.sources.taleo import format_location

    assert format_location("Kenya-Nairobi") == "Nairobi, Kenya"
    assert format_location("Kenya-Nairobi-Nairobi") == "Nairobi, Kenya"
    assert format_location("Tanzania, United Republic of-Dar es Salaam") == (
        "Dar es Salaam, Tanzania, United Republic of"
    )


# ---- BambooHR (Cellulant, Africa's Talking) ---------------------------------------------

BHR = "https://cellulant.bamboohr.com/careers"


@respx.mock
def test_bamboohr_reads_list_and_details() -> None:
    from job_radar.modules.sources.bamboohr import BambooHrSource

    respx.get(f"{BHR}/list").mock(return_value=httpx.Response(200, json=load("bamboohr_list")))
    for job_id in ("303", "333", "342"):
        respx.get(f"{BHR}/{job_id}/detail").mock(
            return_value=httpx.Response(200, json=load(f"bamboohr_detail_{job_id}"))
        )
    jobs = {
        j.external_id: j
        for j in fetch(BambooHrSource, employer(AtsType.bamboohr, identifier="cellulant"))
    }

    assert set(jobs) == {"303", "333", "342"}
    tz = jobs["303"]
    assert tz.title == "Analyst: Treasury Operations - Tanzania"
    assert tz.location == "Dar Es Salaam, Tanzania"  # country comes from the detail page
    assert tz.employment_type == "Full-Time Employee (FTE)- Hybrid"
    assert tz.department == "Treasury"
    assert tz.posted_at == datetime(2026, 5, 20, tzinfo=UTC)
    assert tz.url == "https://cellulant.bamboohr.com/careers/303"
    assert tz.expires_at is None
    assert tz.is_remote is False  # hybrid is not remote
    assert jobs["333"].location is not None
    assert jobs["333"].location.startswith("Nairobi")
    assert jobs["342"].employment_type is not None
    assert "Fixed Term" in jobs["342"].employment_type
    assert len(jobs["342"].description_text) > 50


@respx.mock
def test_bamboohr_empty_board_is_not_an_error() -> None:
    from job_radar.modules.sources.bamboohr import BambooHrSource

    respx.get("https://africastalking.bamboohr.com/careers/list").mock(
        return_value=httpx.Response(200, json={"meta": {"totalCount": 0}, "result": []})
    )
    emp = employer(AtsType.bamboohr, identifier="africastalking")
    assert fetch(BambooHrSource, emp) == []


@respx.mock
def test_bamboohr_detail_failure_keeps_the_job() -> None:
    from job_radar.modules.sources.bamboohr import BambooHrSource

    listing = load("bamboohr_list")
    respx.get(f"{BHR}/list").mock(return_value=httpx.Response(200, json=listing))
    respx.get(url__regex=rf"{BHR}/\d+/detail").mock(return_value=httpx.Response(500))
    jobs = fetch(BambooHrSource, employer(AtsType.bamboohr, identifier="cellulant"))
    assert len(jobs) == 3
    assert all(j.description_text == "" for j in jobs)
    assert jobs[0].location == "Dar Es Salaam"  # city only without the detail's country


def test_bamboohr_rejects_a_full_domain() -> None:
    from job_radar.modules.sources.bamboohr import BambooHrSource

    with pytest.raises(SourceError, match="bare subdomain"):
        fetch(BambooHrSource, employer(AtsType.bamboohr, identifier="cellulant.bamboohr.com"))


@respx.mock
def test_smartrecruiters_skips_stale_postings_without_requesting_their_details() -> None:
    data = load("smartrecruiters")
    old = {**data["content"][0], "id": "111", "releasedDate": "2026-05-01T09:30:00.000Z"}
    new = {**data["content"][1], "id": "222", "releasedDate": "2026-10-10T09:30:00.000Z"}
    respx.get(SR).mock(
        return_value=httpx.Response(200, json={**data, "totalFound": 2, "content": [old, new]})
    )
    old_detail = respx.get(f"{SR}/111").mock(
        return_value=httpx.Response(200, json=_sr_detail("111"))
    )
    new_detail = respx.get(f"{SR}/222").mock(
        return_value=httpx.Response(200, json=_sr_detail("222"))
    )

    jobs = fetch(
        SmartRecruitersSource,
        employer(AtsType.smartrecruiters),
        max_undated_age_days=60,
        clock=lambda: datetime(2026, 10, 12, tzinfo=UTC),
    )
    assert [j.external_id for j in jobs] == ["222"]
    assert not old_detail.called  # not even requested
    assert new_detail.called


@respx.mock
def test_taleo_closing_date_column_is_the_deadline() -> None:
    from job_radar.modules.sources.taleo import TaleoSource

    base = "https://equitybank.taleo.net/careersection"
    page = (
        'portal=12300100254<th scope="col">Location</th>'
        '<th width="20%" scope="col">Closing Date</th>'
    )
    respx.get(f"{base}/ext_new/jobsearch.ftl").mock(return_value=httpx.Response(200, text=page))
    respx.post(f"{base}/rest/jobboard/searchjobs").mock(
        return_value=httpx.Response(
            200,
            json={
                "requisitionList": [
                    {
                        "contestNo": "26000162",
                        "column": ["Head of Tax", '["Kenya"]', "Oct 21, 2026"],
                    }
                ],
                "pagingData": {"totalCount": 1},
            },
        )
    )
    respx.get(f"{base}/ext_new/jobdetail.ftl").mock(return_value=httpx.Response(200, text="<p/>"))
    emp = employer(AtsType.taleo, identifier="equitybank.taleo.net/ext_new")

    (job,) = fetch(TaleoSource, emp)

    assert job.expires_at == datetime(2026, 10, 21, tzinfo=UTC)
    assert job.posted_at is None  # the listed date is not a posting date on this board


# ---- SuccessFactors (Standard Chartered, EY) ----------------------------------------------

SF = "https://jobs.example-bank.com"
SF_SITEMAP = (
    '<?xml version="1.0"?><urlset>'
    f"<url><loc>{SF}/job/Nairobi-Relationship-Manager%2C-SME-Banking/1374567057/</loc></url>"
    f"<url><loc>{SF}/job/Nairobi-Head%2C-Cash-Product-Kenya-&amp;-East-Africa/1374203557/</loc></url>"
    f"<url><loc>{SF}/job/Mumbai-Analyst/1361800457/</loc></url>"
    f"<url><loc>{SF}/job/Mombasa-Branch-Manager/1370000001/</loc></url>"
    "</urlset>"
)


def sf_page(title: str, posted: str = "", expires: str = "") -> str:
    meta = f'<meta itemprop="datePosted" content="{posted}"/>' if posted else ""
    valid = f'<span itemprop="validThrough" content="{expires}"></span>' if expires else ""
    return (
        f'<html><body><span itemprop="title">{title}</span>{meta}{valid}'
        '<span itemprop="description"><p>Lead SME banking.</p><p>Based in Nairobi.</p></span>'
        "</body></html>"
    )


@respx.mock
def test_successfactors_reads_sitemap_and_job_pages() -> None:
    from job_radar.modules.sources.successfactors import SuccessFactorsSource

    respx.get(f"{SF}/sitemap.xml").mock(return_value=httpx.Response(200, text=SF_SITEMAP))
    respx.get(f"{SF}/job/Nairobi-Relationship-Manager%2C-SME-Banking/1374567057/").mock(
        return_value=httpx.Response(
            200,
            text=sf_page(
                "Relationship Manager, SME Banking",
                "Thu Oct 08 00:00:00 UTC 2026",
                "Fri Oct 30 18:30:00 UTC 2026",
            ),
        )
    )
    respx.get(f"{SF}/job/Nairobi-Head%2C-Cash-Product-Kenya-&-East-Africa/1374203557/").mock(
        return_value=httpx.Response(200, text=sf_page("Head, Cash Product"))
    )
    respx.get(f"{SF}/job/Mombasa-Branch-Manager/1370000001/").mock(
        return_value=httpx.Response(404)  # one broken page must not fail the employer
    )
    emp = employer(AtsType.successfactors, identifier="jobs.example-bank.com")
    emp.country = "Kenya"
    jobs = {j.external_id: j for j in fetch(SuccessFactorsSource, emp)}

    assert set(jobs) == {"1374567057", "1374203557"}  # Mumbai is not a Kenyan city
    rm = jobs["1374567057"]
    assert rm.title == "Relationship Manager, SME Banking"
    assert rm.location == "Nairobi, Kenya"
    assert rm.posted_at == datetime(2026, 10, 8, tzinfo=UTC)
    assert rm.expires_at == datetime(2026, 10, 30, 18, 30, tzinfo=UTC)
    assert "Based in Nairobi." in rm.description_text
    assert jobs["1374203557"].expires_at is None  # this site publishes no deadline


def test_successfactors_job_urls_filter_by_city_and_decode_entities() -> None:
    from job_radar.modules.sources.successfactors import job_urls

    found = job_urls(SF_SITEMAP, ("Nairobi",))
    assert [city for _, city in found] == ["Nairobi", "Nairobi"]
    assert all("&amp;" not in url for url, _ in found)
    assert job_urls(SF_SITEMAP, ("Kisumu",)) == []


def test_successfactors_needs_a_host() -> None:
    from job_radar.modules.sources.successfactors import SuccessFactorsSource

    with pytest.raises(SourceError, match="career site host"):
        fetch(SuccessFactorsSource, employer(AtsType.successfactors, identifier="nohost"))


# ---- Cornerstone OnDemand (World Bank Group) ----------------------------------------------

CSOD = "https://acme.csod.com"
CSOD_API = "https://us.api.csod.com/rec-job-search/external/jobs"


def _csod_job(job_id: int, title: str, city: str, country: str) -> dict[str, object]:
    return {
        "requisitionId": job_id,
        "displayJobTitle": title,
        "locations": [{"city": city, "country": country}],
        "externalDescription": f"<p>About {title}</p><p>Apply now.</p>",
        "postingEffectiveDate": "10/12/2026",
        "postingExpirationDate": "11/5/2026",
    }


@respx.mock
def test_cornerstone_reads_token_then_pages_the_search() -> None:
    from job_radar.modules.sources.cornerstone import CornerstoneSource

    respx.get(f"{CSOD}/ux/ats/careersite/1/home").mock(
        return_value=httpx.Response(
            200, text='{"cloud":"https://us.api.csod.com/","token":"eyJabc.def.ghi"}'
        )
    )
    pages = {
        1: [_csod_job(i, f"Role {i}", "Washington, DC", "US") for i in range(25)],
        2: [_csod_job(100, "Cloud Engineer", "Nairobi", "KE")],
    }

    def answer(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        assert request.headers["authorization"] == "Bearer eyJabc.def.ghi"
        assert body["careerSiteId"] == 1
        return httpx.Response(
            200, json={"data": {"totalCount": 26, "requisitions": pages[body["pageNumber"]]}}
        )

    respx.post(CSOD_API).mock(side_effect=answer)
    emp = employer(AtsType.cornerstone, identifier="acme.csod.com/1")

    jobs = {j.external_id: j for j in fetch(CornerstoneSource, emp)}

    assert len(jobs) == 26
    nairobi = jobs["100"]
    assert nairobi.location == "Nairobi, Kenya"
    assert nairobi.url == f"{CSOD}/ux/ats/careersite/1/home/requisition/100?c=acme"
    assert nairobi.posted_at == datetime(2026, 10, 12, tzinfo=UTC)  # month first
    assert nairobi.expires_at == datetime(2026, 11, 5, tzinfo=UTC)
    assert "About Cloud Engineer" in nairobi.description_text


@respx.mock
def test_cornerstone_fails_clearly_without_a_token() -> None:
    from job_radar.modules.sources.cornerstone import CornerstoneSource

    respx.get(f"{CSOD}/ux/ats/careersite/1/home").mock(return_value=httpx.Response(200, text="x"))
    with pytest.raises(SourceError, match="access token"):
        fetch(CornerstoneSource, employer(AtsType.cornerstone, identifier="acme.csod.com/1"))


def test_cornerstone_bad_identifier() -> None:
    from job_radar.modules.sources.cornerstone import CornerstoneSource

    with pytest.raises(SourceError, match="careerSiteId"):
        fetch(CornerstoneSource, employer(AtsType.cornerstone, identifier="acme.csod.com"))


def test_raw_job_text_is_tidied_of_stray_spaces_and_blank_lines() -> None:
    messy = "  Bachelor\N{NO-BREAK SPACE}degree  required \t\n\n\n\n  Five   years \r\n\r\n\r\n\r\nexperience \n\n "
    job = RawJob(external_id="1", title="T", url="https://x.example/1", description_text=messy)

    assert job.description_text == "Bachelor degree required\n\nFive years\n\nexperience"


# ---- Postbank recruitment portal ------------------------------------------------------

POSTBANK = "https://recruitment.postbank.co.ke"


@respx.mock
def test_postbank_reads_list_and_detail_with_deadline() -> None:
    from job_radar.modules.sources.postbank import PostbankSource

    respx.get(f"{POSTBANK}/api/jobs").mock(
        return_value=httpx.Response(
            200,
            json=[
                {"jobId": 7, "department": "ICT", "position": "ICT Officer", "location": "Nairobi, Kenya", "employment_type": "Full-Time"},
                {"jobId": 8, "department": "HR", "position": "Pharmacist", "location": "Nairobi, Kenya", "employment_type": "Full-Time"},
            ],
        )
    )  # fmt: skip
    respx.get(f"{POSTBANK}/api/jobs/7").mock(
        return_value=httpx.Response(
            200,
            json={
                "job": {
                    "jobId": 7, "position": "ICT Officer/Application Development", "department": "ICT",
                    "location": "Nairobi, Kenya", "employmentType": "Full-Time",
                    "summary": "External advert for ICT Officer (Ref: KPOSB/ICT/4/26).",
                    "role": "Builds applications.", "responsibilites": ["Analyse requirements", "Test code"],
                    "qualifications": ["Degree in IT"], "deadline": "2026-11-16T14:00:00Z",
                }
            },
        )
    )  # fmt: skip
    respx.get(f"{POSTBANK}/api/jobs/8").mock(return_value=httpx.Response(500))
    emp = employer(AtsType.postbank, identifier="recruitment.postbank.co.ke")

    jobs = {j.external_id: j for j in fetch(PostbankSource, emp)}

    ict = jobs["7"]
    assert ict.title == "ICT Officer/Application Development"
    assert ict.url == f"{POSTBANK}/jobs/7" and ict.location == "Nairobi, Kenya"
    assert ict.expires_at == datetime(2026, 11, 16, 14, tzinfo=UTC)
    assert (
        "• Analyse requirements" in ict.description_text
        and "Qualifications" in ict.description_text
    )
    assert "KPOSB/ICT/4/26" in ict.description_text
    broken = jobs["8"]  # a failing detail keeps the job from the list
    assert (
        broken.title == "Pharmacist" and broken.expires_at is None and broken.description_text == ""
    )


@respx.mock
def test_postbank_bad_shape_and_identifier_are_source_errors() -> None:
    from job_radar.modules.sources.postbank import PostbankSource

    respx.get(f"{POSTBANK}/api/jobs").mock(return_value=httpx.Response(200, json={"oops": 1}))

    with pytest.raises(SourceError):
        fetch(PostbankSource, employer(AtsType.postbank, identifier="recruitment.postbank.co.ke"))
    with pytest.raises(SourceError):
        fetch(PostbankSource, employer(AtsType.postbank, identifier="not-a-host"))


# ---- SnapStar Talent portal -----------------------------------------------------------

SNAPSTAR = "https://snapstartalent.com"


def _snapstar_page(title: str, job_id: str, valid: str = "2026-11-06") -> str:
    posting = {
        "@type": "JobPosting", "title": title, "description": "<p><b>Job Purpose:</b></p><p>Advise.</p>",
        "datePosted": "2026-11-02", "employmentType": "FULL_TIME", "validThrough": valid,
        "identifier": {"value": job_id},
        "jobLocation": {"address": {"addressLocality": "Nairobi"}},
    }  # fmt: skip
    return f'<html><script type="application/ld+json">{json.dumps(posting)}</script></html>'


@respx.mock
def test_snapstar_reads_only_this_companys_jobs_from_sitemap_and_page_data() -> None:
    from job_radar.modules.sources.snapstar import SnapStarSource

    respx.get(f"{SNAPSTAR}/sitemap.xml").mock(
        return_value=httpx.Response(
            200,
            text=(
                f"<urlset><url><loc>{SNAPSTAR}/vcb/vacancies</loc></url>"
                f"<url><loc>{SNAPSTAR}/vcb/jobs/abc123</loc></url>"
                f"<url><loc>{SNAPSTAR}/vcb/jobs/def456</loc></url>"
                f"<url><loc>{SNAPSTAR}/other/jobs/zzz999</loc></url></urlset>"
            ),
        )
    )
    respx.get(f"{SNAPSTAR}/vcb/jobs/abc123").mock(
        return_value=httpx.Response(200, text=_snapstar_page("Legal Officer", "abc123"))
    )
    respx.get(f"{SNAPSTAR}/vcb/jobs/def456").mock(return_value=httpx.Response(500))
    other = respx.get(f"{SNAPSTAR}/other/jobs/zzz999").mock(return_value=httpx.Response(200))

    jobs = fetch(SnapStarSource, employer(AtsType.snapstar, identifier="vcb"))

    assert [j.external_id for j in jobs] == ["abc123"]  # the broken page is skipped
    job = jobs[0]
    assert job.title == "Legal Officer" and job.location == "Nairobi"
    assert job.url == f"{SNAPSTAR}/vcb/jobs/abc123" and job.employment_type == "Full-time"
    assert job.posted_at == datetime(2026, 11, 2, tzinfo=UTC)
    assert job.expires_at == datetime(2026, 11, 6, tzinfo=UTC)
    assert "Job Purpose" in job.description_text and "Advise." in job.description_text
    assert not other.called


@respx.mock
def test_snapstar_no_jobs_is_empty_and_bad_slug_is_a_source_error() -> None:
    from job_radar.modules.sources.snapstar import SnapStarSource

    respx.get(f"{SNAPSTAR}/sitemap.xml").mock(
        return_value=httpx.Response(200, text="<urlset></urlset>")
    )
    assert fetch(SnapStarSource, employer(AtsType.snapstar, identifier="vcb")) == []
    with pytest.raises(SourceError):
        fetch(SnapStarSource, employer(AtsType.snapstar, identifier="vcb/vacancies"))


# ---- WordPress REST custom post type (Craft Silicon) ----------------------------------

CRAFT = "https://www.craftsilicon.com/wp-json/wp/v2/job_opportunity"


def _wp_post(
    pid: int, title: str, city: str, lang: str, sibling: int, tabs: bool = True
) -> dict[str, Any]:
    return {
        "id": pid, "lang": lang, "translations": {lang: pid, "fr" if lang == "en" else "en": sibling},
        "date_gmt": "2026-07-23T07:00:00", "link": f"https://www.craftsilicon.com/careers/{pid}/",
        "title": {"rendered": title}, "content": {"rendered": "<p>Intro.</p>"},
        "acf": {
            "job_location": city, "job_department": "Audit & Risk", "job_time_type": " Office",
            "job_detail_tabs": [{"tab_title": "Duties", "tab_content": "<ul><li>Audit systems</li></ul>"}]
            if tabs else [],
        },
    }  # fmt: skip


@respx.mock
def test_wp_rest_keeps_nairobi_once_per_opening_and_fills_missing_details() -> None:
    from job_radar.modules.sources.wp_rest import WpRestSource

    posts = [
        _wp_post(1, "Risk Officer", "Nairobi", "en", 2, tabs=False),  # English copy has no details
        _wp_post(2, "Risk Officer", "Nairobi", "fr", 1),
        _wp_post(3, "Audit Officer &#038; Risk", "Nairobi", "fr", 4),
        _wp_post(4, "Audit Officer &#038; Risk", "Nairobi", "en", 3),
        _wp_post(5, "Test Engineer", "Bangalore", "en", 6),
        _wp_post(6, "Test Engineer", "Bangalore", "fr", 5),
    ]
    respx.get(CRAFT).mock(return_value=httpx.Response(200, json=posts))
    emp = employer(AtsType.wp_rest, identifier=CRAFT)
    emp.selector_config = {"keep_locations": ["Nairobi", "Kenya"]}

    jobs = fetch(WpRestSource, emp)

    assert sorted(j.external_id for j in jobs) == ["1", "4"]  # English copies; Bangalore dropped
    risk = next(j for j in jobs if j.external_id == "1")
    assert risk.title == "Risk Officer" and risk.location == "Nairobi"
    assert risk.department == "Audit & Risk" and risk.employment_type == "Office"
    assert "Audit systems" in risk.description_text  # taken from its French twin
    assert risk.posted_at == datetime(2026, 7, 23, 7, 0, tzinfo=UTC)
    assert next(j for j in jobs if j.external_id == "4").title == "Audit Officer & Risk"


@respx.mock
def test_wp_rest_without_a_location_filter_keeps_all_and_bad_urls_are_errors() -> None:
    from job_radar.modules.sources.wp_rest import WpRestSource

    respx.get(CRAFT).mock(
        return_value=httpx.Response(200, json=[_wp_post(5, "Test Engineer", "Bangalore", "en", 6)])
    )
    assert len(fetch(WpRestSource, employer(AtsType.wp_rest, identifier=CRAFT))) == 1
    with pytest.raises(SourceError):
        fetch(WpRestSource, employer(AtsType.wp_rest, identifier="https://example.com/jobs"))
    respx.get(CRAFT).mock(return_value=httpx.Response(200, json={"code": "rest_no_route"}))
    with pytest.raises(SourceError):
        fetch(WpRestSource, employer(AtsType.wp_rest, identifier=CRAFT))


# ---- hSenid Biz / PeoplesHR job portal (APA Insurance) ----------------------------------

PORTAL = "https://apollogrouprec.peopleshr.com"


def _portal_pdf(*lines: str) -> bytes:
    import io

    from reportlab.pdfgen import canvas

    buffer = io.BytesIO()
    page = canvas.Canvas(buffer)
    for number, line in enumerate(lines):
        page.drawString(72, 760 - 20 * number, line)
    page.save()
    return buffer.getvalue()


def _portal_advert(
    opening: str, closing: str, attachment: str | None = "/Common/DownloadAttachment/29348"
) -> str:
    link = (
        f'<tr><td><span>Advert.pdf</span></td><td><a href="{attachment}" title="Download">x</a></td></tr>'
        if attachment
        else ""
    )
    return (
        '<div class="modal-dialog"><div class="modal-content"><div class="modal-body">'
        f'<div class="col-sm-6">Opening Date: <strong>{opening}</strong></div>'
        f'<div class="col-sm-6">Closing Date: <strong>{closing}</strong></div>'
        '<div class="col-sm-12"><p>To design and run cloud infrastructure.</p></div>'
        f'<div class="col-sm-12"><table class="table"><thead>{link}</thead></table></div>'
        "</div></div></div>"
    )


def _vacancy(req: str, adv: int, title: str, close_ms: int = 1794508199000) -> dict[str, Any]:
    return {
        "Vacancy": title, "OpenDate": "/Date(1793817000000)/", "CloseDate": f"/Date({close_ms})/",
        "BizUnit": "HEAD OFFICE", "Location": None, "IsActive": 0, "ReqId": req, "AdvId": adv,
    }  # fmt: skip


@respx.mock
def test_peopleshr_reads_the_list_the_advert_and_its_pdf() -> None:
    from job_radar.modules.sources.peopleshr import PeoplesHrSource

    respx.get(f"{PORTAL}/Home/GetVacanciesToApply").mock(
        return_value=httpx.Response(
            200,
            json={
                "Status": 1,
                "Vacancys": [
                    _vacancy("000200", 191, "CLOUD      ENGINEER   "),
                    _vacancy("000199", 192, "  SOFTWARE EN   GINEER"),
                    {"Vacancy": "", "ReqId": "x"},  # no title: skipped
                ],
            },
        )
    )
    respx.get(f"{PORTAL}/Advertisements/ViewAdvertisement", params={"id": "191"}).mock(
        return_value=httpx.Response(200, text=_portal_advert("11/5/2026", "11/12/2026"))
    )
    respx.get(f"{PORTAL}/Advertisements/ViewAdvertisement", params={"id": "192"}).mock(
        return_value=httpx.Response(200, text=_portal_advert("11/5/2026", "11/12/2026", None))
    )
    respx.get(f"{PORTAL}/Common/DownloadAttachment/29348").mock(
        return_value=httpx.Response(
            200,
            content=_portal_pdf(
                "PURPOSE OF THE ROLE", "Run cloud infrastructure and CI/CD.", "Location: Nairobi"
            ),
        )
    )

    jobs = fetch(
        PeoplesHrSource, employer(AtsType.peopleshr, identifier="apollogrouprec.peopleshr.com")
    )

    assert [j.external_id for j in jobs] == ["000200", "000199"]
    cloud, software = jobs
    assert cloud.title == "CLOUD ENGINEER" and cloud.department == "HEAD OFFICE"
    assert cloud.url == f"{PORTAL}/#vacancy-000200"
    assert "Run cloud infrastructure and CI/CD." in cloud.description_text  # the PDF advert
    assert cloud.location == "Nairobi"  # from the advert's own "Location:" line
    assert cloud.posted_at == datetime(2026, 11, 5, tzinfo=UTC)  # the day the advert page shows
    assert cloud.expires_at == datetime(2026, 11, 12, tzinfo=UTC)
    assert (
        software.description_text == "To design and run cloud infrastructure."
    )  # no PDF: the purpose text
    assert software.title == "SOFTWARE EN GINEER"  # nothing in the text proves the join


@respx.mock
def test_peopleshr_repairs_a_split_word_only_when_the_advert_has_the_joined_word() -> None:
    from job_radar.modules.sources.peopleshr import PeoplesHrSource, _repair_title

    advert = "The Software ENGINEER designs systems. Business development is a function."
    assert _repair_title("SOFTWARE EN GINEER", advert) == "SOFTWARE ENGINEER"
    assert _repair_title("BUSINESS DEVELOPER", advert) == "BUSINESS DEVELOPER"  # not in the text
    assert _repair_title("SENIOR ENGINEER", advert) == "SENIOR ENGINEER"
    assert _repair_title("SOFTWARE EN GINEER", "") == "SOFTWARE EN GINEER"  # no evidence
    _ = PeoplesHrSource


@respx.mock
def test_peopleshr_keeps_a_job_when_its_advert_cannot_be_read_and_uses_the_listed_dates() -> None:
    from job_radar.modules.sources.peopleshr import PeoplesHrSource

    respx.get(f"{PORTAL}/Home/GetVacanciesToApply").mock(
        return_value=httpx.Response(200, json={"Vacancys": [_vacancy("1", 7, "CLERK")]})
    )
    respx.get(f"{PORTAL}/Advertisements/ViewAdvertisement", params={"id": "7"}).mock(
        return_value=httpx.Response(500)
    )

    jobs = fetch(
        PeoplesHrSource, employer(AtsType.peopleshr, identifier="apollogrouprec.peopleshr.com")
    )

    assert len(jobs) == 1 and jobs[0].title == "CLERK" and jobs[0].description_text == ""
    assert jobs[0].expires_at == datetime(2026, 11, 12, tzinfo=UTC)  # the timestamp's day


@respx.mock
def test_peopleshr_ignores_a_shown_date_that_disagrees_with_the_list() -> None:
    from job_radar.modules.sources.peopleshr import PeoplesHrSource

    respx.get(f"{PORTAL}/Home/GetVacanciesToApply").mock(
        return_value=httpx.Response(200, json={"Vacancys": [_vacancy("1", 7, "CLERK")]})
    )
    respx.get(f"{PORTAL}/Advertisements/ViewAdvertisement", params={"id": "7"}).mock(
        return_value=httpx.Response(200, text=_portal_advert("11/5/2026", "3/9/2027", None))
    )
    job = fetch(
        PeoplesHrSource, employer(AtsType.peopleshr, identifier="apollogrouprec.peopleshr.com")
    )[0]
    assert job.expires_at == datetime(2026, 11, 12, tzinfo=UTC)


@respx.mock
def test_peopleshr_no_openings_is_empty_and_bad_input_is_a_source_error() -> None:
    from job_radar.modules.sources.peopleshr import PeoplesHrSource

    respx.get(f"{PORTAL}/Home/GetVacanciesToApply").mock(
        return_value=httpx.Response(200, json={"Status": 1, "Vacancys": []})
    )
    assert (
        fetch(
            PeoplesHrSource, employer(AtsType.peopleshr, identifier="apollogrouprec.peopleshr.com")
        )
        == []
    )
    respx.get(f"{PORTAL}/Home/GetVacanciesToApply").mock(
        return_value=httpx.Response(200, json={"oops": 1})
    )
    with pytest.raises(SourceError):
        fetch(
            PeoplesHrSource, employer(AtsType.peopleshr, identifier="apollogrouprec.peopleshr.com")
        )
    with pytest.raises(SourceError):
        fetch(
            PeoplesHrSource,
            employer(AtsType.peopleshr, identifier="apollogrouprec.peopleshr.com/Home"),
        )

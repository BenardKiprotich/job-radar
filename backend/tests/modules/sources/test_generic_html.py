import asyncio

import httpx
import pytest
import respx

from job_radar.modules.employers.models import AtsType, Employer
from job_radar.modules.sources.base import RawJob, SourceError
from job_radar.modules.sources.generic_html import GenericHtmlSource
from job_radar.modules.sources.http import HttpFetcher

PAGE = """
<html><body>
  <div class="card"><a href="/jobs/1"><span class="t">Java Developer</span></a>
    <span class="loc">Nairobi</span></div>
  <div class="card"><a href="https://other.example.com/2"><span class="t">Remote Analyst</span></a>
    <span class="loc">Remote</span></div>
  <div class="card"><span class="t">No link here</span></div>
</body></html>
"""
CONFIG = {"item_selector": ".card", "title_selector": ".t", "location_selector": ".loc"}


def employer(config: dict[str, str] | None = CONFIG) -> Employer:
    return Employer(
        name="Kenya Co", slug="kenya-co", careers_url="https://careers.example.co.ke/jobs",
        ats_type=AtsType.generic_html, selector_config=config,
    )  # fmt: skip


def fetch(emp: Employer) -> list[RawJob]:
    async def go() -> list[RawJob]:
        async with httpx.AsyncClient() as c:
            fetcher = HttpFetcher(c, max_retries=0, backoff_seconds=0, host_delay_seconds=0)
            return await GenericHtmlSource(fetcher, "JobRadarBot/0.1").fetch(emp)

    return asyncio.run(go())


@respx.mock
def test_extracts_jobs_with_selectors() -> None:
    respx.get("https://careers.example.co.ke/robots.txt").mock(return_value=httpx.Response(404))
    respx.get("https://careers.example.co.ke/jobs").mock(
        return_value=httpx.Response(200, text=PAGE)
    )
    jobs = fetch(employer())
    assert [(j.title, j.url, j.location, j.is_remote) for j in jobs] == [
        ("Java Developer", "https://careers.example.co.ke/jobs/1", "Nairobi", False),
        ("Remote Analyst", "https://other.example.com/2", "Remote", True),
    ]


@respx.mock
def test_respects_robots_txt() -> None:
    respx.get("https://careers.example.co.ke/robots.txt").mock(
        return_value=httpx.Response(200, text="User-agent: *\nDisallow: /jobs\n")
    )
    page = respx.get("https://careers.example.co.ke/jobs").mock(
        return_value=httpx.Response(200, text=PAGE)
    )
    with pytest.raises(SourceError, match=r"robots\.txt disallows"):
        fetch(employer())
    assert not page.called


@respx.mock
def test_no_matching_items_is_an_error() -> None:
    respx.get("https://careers.example.co.ke/robots.txt").mock(return_value=httpx.Response(404))
    respx.get("https://careers.example.co.ke/jobs").mock(
        return_value=httpx.Response(200, text="<html></html>")
    )
    with pytest.raises(SourceError, match="matched no elements"):
        fetch(employer())


def test_empty_selector_config_is_an_error() -> None:
    with pytest.raises(SourceError, match="item_selector"):
        fetch(employer({}))


PDF_PAGE = """
<html><body>
  <p><a href="/images/dowloads/jobs/Teller_Advert.pdf">Branch Teller</a></p>
  <p><a href="/images/dowloads/jobs/Auditor_Advert.pdf">Head of Audit</a></p>
  <p><a href="/about">About us</a></p>
</body></html>
"""


@respx.mock
def test_item_can_be_the_link_itself_for_pdf_adverts() -> None:
    respx.get("https://careers.example.co.ke/robots.txt").mock(return_value=httpx.Response(404))
    respx.get("https://careers.example.co.ke/jobs").mock(
        return_value=httpx.Response(200, text=PDF_PAGE)
    )
    jobs = fetch(employer({"item_selector": 'a[href*="/dowloads/jobs/"]', "title_selector": "."}))
    assert [(j.title, j.url) for j in jobs] == [
        ("Branch Teller", "https://careers.example.co.ke/images/dowloads/jobs/Teller_Advert.pdf"),
        ("Head of Audit", "https://careers.example.co.ke/images/dowloads/jobs/Auditor_Advert.pdf"),
    ]


DATED_PAGE = """
<html><body>
  <div class="job"><a href="/j/1"><h2>Sales Manager</h2></a>
    <span class="posted">Posted on 05/10/2026</span>
    <span class="closing">Closing Date: November 30, 2026</span></div>
</body></html>
"""


@respx.mock
def test_posted_and_expiry_selectors() -> None:
    from datetime import UTC, datetime

    respx.get("https://careers.example.co.ke/robots.txt").mock(return_value=httpx.Response(404))
    respx.get("https://careers.example.co.ke/jobs").mock(
        return_value=httpx.Response(200, text=DATED_PAGE)
    )
    config = {
        "item_selector": ".job",
        "title_selector": "h2",
        "posted_selector": ".posted",
        "expiry_selector": ".closing",
    }
    (job,) = fetch(employer(config))
    assert job.posted_at == datetime(2026, 10, 5, tzinfo=UTC)
    assert job.expires_at == datetime(2026, 11, 30, tzinfo=UTC)


TABLE = """
<table>
 <tr style="color:Blue"><td>##</td><td>Advert Number</td><td>Position</td><td>Ministry</td>
     <td>Closes</td><td></td></tr>
 <tr><td>1</td><td> 147/2026 </td><td> ICT Officer II </td><td>Ministry of ICT</td>
     <td>13-10-2026</td><td><a href="javascript:__doPostBack('a','')">Advert Details</a></td></tr>
 <tr><td>2</td><td> 148/2026 </td><td> Chief Engineer </td><td>Ministry of Roads</td>
     <td>20-10-2026</td><td><a href="javascript:__doPostBack('b','')">Advert Details</a></td></tr>
</table>
"""


@respx.mock
def test_table_rows_without_links_use_the_id_cell_for_the_url() -> None:
    respx.get("https://careers.example.co.ke/robots.txt").mock(return_value=httpx.Response(404))
    respx.get("https://careers.example.co.ke/jobs").mock(
        return_value=httpx.Response(200, text=TABLE)
    )
    config = {
        "item_selector": "tr:not([style])",
        "title_selector": "td:nth-child(3)",
        "department_selector": "td:nth-child(4)",
        "expiry_selector": "td:nth-child(5)",
        "id_selector": "td:nth-child(2)",
        "url_template": "https://careers.example.co.ke/jobs#{id}",
    }

    jobs = fetch(employer(config))

    assert [(j.title, j.url, j.department) for j in jobs] == [
        ("ICT Officer II", "https://careers.example.co.ke/jobs#147-2026", "Ministry of ICT"),
        ("Chief Engineer", "https://careers.example.co.ke/jobs#148-2026", "Ministry of Roads"),
    ]
    assert jobs[0].expires_at is not None and jobs[0].expires_at.isoformat().startswith(
        "2026-10-13"
    )


@respx.mock
def test_watch_mode_accepts_the_no_vacancies_message_and_fails_when_it_disappears() -> None:
    respx.get("https://careers.example.co.ke/robots.txt").mock(return_value=httpx.Response(404))
    page = respx.get("https://careers.example.co.ke/jobs")
    config = {"empty_markers": ["No vacancies right now"]}

    page.mock(return_value=httpx.Response(200, text="<p>Sorry! No vacancies right now.</p>"))
    assert fetch(employer(config)) == []  # type: ignore[arg-type]

    page.mock(return_value=httpx.Response(200, text="<ul><li>Senior Java Developer</li></ul>"))
    with pytest.raises(SourceError, match="vacancy list has probably appeared"):
        fetch(employer(config))  # type: ignore[arg-type]


@respx.mock
def test_empty_list_is_accepted_only_with_its_marker() -> None:
    respx.get("https://careers.example.co.ke/robots.txt").mock(return_value=httpx.Response(404))
    page = respx.get("https://careers.example.co.ke/jobs")
    config = {**CONFIG, "empty_markers": ["No openings"]}

    page.mock(return_value=httpx.Response(200, text="<p>No openings at the moment</p>"))
    assert fetch(employer(config)) == []  # type: ignore[arg-type]

    page.mock(return_value=httpx.Response(200, text="<p>Something else entirely</p>"))
    with pytest.raises(SourceError):
        fetch(employer(config))  # type: ignore[arg-type]


LIST_WITH_DETAILS = """
<div class="card"><h2>Senior Engineer</h2><a href="/jobs/senior-engineer">View</a></div>
<div class="card"><h2>Broken Page</h2><a href="/jobs/broken">View</a></div>
<div class="card"><h2>Elsewhere</h2><a href="https://other.example.com/x">View</a></div>
"""
DETAIL = """
<html><body><header>Menu</header>
<section id="head"><h1>Senior Engineer</h1><p>Ksh 200,000 - 280,000 | Full Time</p></section>
<div id="body"><p>About the role</p><p>Java and Spring Boot. Closing date: 30th October 2026</p></div>
<footer>Contact us</footer></body></html>
"""


@respx.mock
def test_detail_page_deadline_is_read_from_the_advert_text_when_no_selector_gives_one() -> None:
    respx.get("https://careers.example.co.ke/robots.txt").mock(return_value=httpx.Response(404))
    respx.get("https://careers.example.co.ke/jobs").mock(
        return_value=httpx.Response(200, text=LIST_WITH_DETAILS)
    )
    respx.get("https://careers.example.co.ke/jobs/senior-engineer").mock(
        return_value=httpx.Response(
            200,
            text='<html><body><div id="body"><p>Java.</p><p>Send your CV by 12th November 2026'
            " to hr@x.ke.</p></div></body></html>",
        )
    )
    respx.get("https://careers.example.co.ke/jobs/broken").mock(return_value=httpx.Response(500))
    config = {"item_selector": ".card", "title_selector": "h2", "detail_selector": "#body"}

    senior = {j.title: j for j in fetch(employer(config))}["Senior Engineer"]

    assert senior.expires_at is not None and senior.expires_at.date().isoformat() == "2026-11-12"


@respx.mock
def test_detail_pages_become_the_description_on_the_same_host_only() -> None:
    respx.get("https://careers.example.co.ke/robots.txt").mock(return_value=httpx.Response(404))
    respx.get("https://careers.example.co.ke/jobs").mock(
        return_value=httpx.Response(200, text=LIST_WITH_DETAILS)
    )
    respx.get("https://careers.example.co.ke/jobs/senior-engineer").mock(
        return_value=httpx.Response(200, text=DETAIL)
    )
    respx.get("https://careers.example.co.ke/jobs/broken").mock(return_value=httpx.Response(500))
    other = respx.get("https://other.example.com/x").mock(return_value=httpx.Response(200))
    config = {
        "item_selector": ".card",
        "title_selector": "h2",
        "detail_selector": "#head, #body",
        "detail_expiry_selector": "#body",
    }

    jobs = {j.title: j for j in fetch(employer(config))}

    senior = jobs["Senior Engineer"]
    assert "Ksh 200,000 - 280,000" in senior.description_text  # both elements, document order
    assert "Java and Spring Boot" in senior.description_text
    assert "Menu" not in senior.description_text and "Contact us" not in senior.description_text
    assert senior.expires_at is not None and senior.expires_at.isoformat().startswith("2026-10-30")
    assert jobs["Broken Page"].description_text == ""  # a failing page keeps the job as listed
    assert (
        jobs["Elsewhere"].description_text == "" and not other.called
    )  # other hosts are not opened

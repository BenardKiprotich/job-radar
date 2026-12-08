import asyncio
from datetime import UTC, datetime

import httpx
import respx

from job_radar.modules.employers.models import AtsType, Employer
from job_radar.modules.sources.base import find_advert_deadline
from job_radar.modules.sources.generic_html import GenericHtmlSource
from job_radar.modules.sources.http import HttpFetcher
from job_radar.modules.sources.pdf import extract_text, find_location


def make_pdf(lines: list[str]) -> bytes:
    """A minimal one-page PDF with the given text lines (no PDF library needed to write it)."""

    def esc(s: str) -> str:
        return s.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")

    stream = "BT /F1 12 Tf 14 TL 50 750 Td " + " T* ".join(f"({esc(x)}) Tj" for x in lines) + " ET"
    objects = [
        "<< /Type /Catalog /Pages 2 0 R >>",
        "<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R "
        "/Resources << /Font << /F1 5 0 R >> >> >>",
        f"<< /Length {len(stream)} >>\nstream\n{stream}\nendstream",
        "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    out = b"%PDF-1.4\n"
    offsets = []
    for i, body in enumerate(objects, 1):
        offsets.append(len(out))
        out += f"{i} 0 obj\n{body}\nendobj\n".encode()
    xref = len(out)
    out += f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode()
    out += b"".join(f"{o:010d} 00000 n \n".encode() for o in offsets)
    out += f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF".encode()
    return out


ADVERT = [
    "JOB ADVERT",
    "Position Title: Integration Engineer",
    "Location: Nairobi",
    "How to Apply:",
    "Send your CV by  Wednesday, 7th October 2026.",
]


def test_extracts_text_and_location() -> None:
    text = extract_text(make_pdf(ADVERT))
    assert "Integration Engineer" in text
    assert find_location(text) == "Nairobi"


def test_unreadable_pdf_gives_empty_text() -> None:
    assert extract_text(b"not a pdf at all") == ""


def test_deadline_after_by_with_weekday() -> None:
    text = "Intro\nHow to apply:\nSubmit your CV by  Wednesday, 7th October 2026.\nApplications received after the deadline are not considered."
    assert find_advert_deadline(text) == datetime(2026, 10, 7, tzinfo=UTC)
    assert find_advert_deadline("We were founded by 1st May 2001.\nNo apply info") is None


@respx.mock
def test_generic_html_reads_pdf_adverts() -> None:
    page = '<a href="/jobs/ie.pdf">Integration Engineer</a><a href="/jobs/broken.pdf">Broken</a>'
    respx.get("https://bank.example.co.ke/robots.txt").mock(return_value=httpx.Response(404))
    respx.get("https://bank.example.co.ke/careers").mock(
        return_value=httpx.Response(200, text=page)
    )
    respx.get("https://bank.example.co.ke/jobs/ie.pdf").mock(
        return_value=httpx.Response(200, content=make_pdf(ADVERT))
    )
    respx.get("https://bank.example.co.ke/jobs/broken.pdf").mock(return_value=httpx.Response(404))
    employer = Employer(
        name="Bank", slug="bank", careers_url="https://bank.example.co.ke/careers",
        ats_type=AtsType.generic_html,
        selector_config={"item_selector": "a", "title_selector": ".", "pdf_detail": True},
    )  # fmt: skip

    async def go() -> list:  # type: ignore[type-arg]
        async with httpx.AsyncClient() as c:
            fetcher = HttpFetcher(c, max_retries=0, backoff_seconds=0, host_delay_seconds=0)
            return await GenericHtmlSource(fetcher, "JobRadarBot/0.1").fetch(employer)

    jobs = {j.title: j for j in asyncio.run(go())}

    ie = jobs["Integration Engineer"]
    assert "Position Title: Integration Engineer" in ie.description_text
    assert ie.location == "Nairobi"
    assert ie.expires_at == datetime(2026, 10, 7, tzinfo=UTC)
    assert jobs["Broken"].description_text == ""  # a bad PDF keeps the job as listed


@respx.mock
def test_detail_page_that_embeds_a_pdf_advert_uses_its_text_and_deadline() -> None:
    respx.get("https://jobs.example.co.ke/robots.txt").mock(return_value=httpx.Response(404))
    respx.get("https://jobs.example.co.ke/list.php").mock(
        return_value=httpx.Response(
            200,
            text='<div class="job-item"><h5>IT Support Officer</h5>'
            '<a class="go" href="detail.php?id=7">Apply</a><small>Closing Date: 2026-11-30</small></div>',
        )
    )
    respx.get("https://jobs.example.co.ke/detail.php?id=7").mock(
        return_value=httpx.Response(
            200, text='<html><iframe id="pdf" src="docs/it_support.pdf"></iframe></html>'
        )
    )
    pdf = respx.get("https://jobs.example.co.ke/docs/it_support.pdf").mock(
        return_value=httpx.Response(
            200,
            content=make_pdf(["Key duties", "Support users and maintain Linux servers."]),
        )
    )
    emp = Employer(
        name="Acme", slug="acme", careers_url="https://jobs.example.co.ke/list.php",
        ats_type=AtsType.generic_html,
        selector_config={
            "item_selector": ".job-item", "title_selector": "h5", "url_selector": "a.go",
            "expiry_selector": "small", "detail_pdf_selector": "#pdf",
        },
    )  # fmt: skip

    async def go() -> list:  # type: ignore[type-arg]
        async with httpx.AsyncClient() as client:
            fetcher = HttpFetcher(client, max_retries=0, backoff_seconds=0, host_delay_seconds=0)
            return await GenericHtmlSource(fetcher, "test-agent").fetch(emp)

    (job,) = asyncio.run(go())

    assert pdf.called
    assert "maintain Linux servers" in job.description_text
    assert job.expires_at == datetime(2026, 11, 30, tzinfo=UTC)

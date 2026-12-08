# ruff: noqa: RUF001
"""The applications report: rows, the PDF itself, and sending it by e-mail."""

import io
import smtplib
from datetime import UTC, date, datetime, timedelta
from email import message_from_string, policy
from typing import Any, ClassVar

import pytest
from fastapi.testclient import TestClient
from pypdf import PdfReader
from sqlalchemy.orm import Session

from job_radar.config.settings import Settings
from job_radar.modules.hunt import report
from job_radar.modules.hunt.models import DecisionType, JobDecision
from job_radar.modules.hunt.report import ApplicationRow
from job_radar.shared import preferences as prefs
from job_radar.shared.utils import utcnow
from tests.factories import make_employer, make_job

GENERATED = datetime(2026, 11, 10, 19, 30, tzinfo=UTC)


def row(n: int = 1, **over: Any) -> ApplicationRow:
    data: dict[str, Any] = {
        "employer": f"Employer {n}", "title": f"Job {n}", "url": f"https://example.com/{n}",
        "location": "Nairobi, Kenya", "applied_on": date(2026, 11, 3), "status": "applied",
        "closing": date(2026, 11, 12), "closing_note": "in 2 days", "follow_up": None, "note": None,
    }  # fmt: skip
    data.update(over)
    return ApplicationRow(**data)


def pdf_pages(data: bytes) -> list[str]:
    return [page.extract_text() for page in PdfReader(io.BytesIO(data)).pages]


def build(rows: list[ApplicationRow], **kw: Any) -> bytes:
    return report.build_pdf(rows, generated_at=GENERATED, timezone_name="Africa/Nairobi", **kw)


def test_the_pdf_has_the_columns_numbers_dates_and_status() -> None:
    rows = [
        row(1, employer="CIC Insurance Group", title="Observability Engineer", status="interview"),
        row(2, employer="Postbank Kenya", title="ICT Officer", closing=None, closing_note="", follow_up=date(2026, 11, 20), note="Call HR"),
        row(3, status="rejected", closing_note="closed"),
    ]  # fmt: skip
    data = build(rows, person="Jane Example")
    assert data.startswith(b"%PDF-")
    [text] = pdf_pages(data)
    text = " ".join(text.split())  # a cell can wrap onto two lines
    for header in (
        "#",
        "Employer",
        "Job title",
        "Location",
        "Applied on",
        "Closing day",
        "Status",
        "Follow-up / note",
    ):
        assert header in text
    assert "Job applications" in text and "Prepared for Jane Example" in text
    assert "3 applications" in text and "Generated 10 Nov 2026, 19:30 (Africa/Nairobi)" in text
    assert "CIC Insurance Group" in text and "Observability Engineer" in text
    assert "03 Nov 2026" in text and "12 Nov 2026" in text and "in 2 days" in text
    assert "Interview" in text and "Rejected" in text and "Applied" in text
    assert (
        "No closing day listed" in text and "Follow up: 20 Nov 2026" in text and "Call HR" in text
    )
    assert "Page 1 of 1" in text
    # the summary counts: 3 applications, 1 waiting, 1 interview, 0 offers, 1 rejected
    assert text.index("Applications") < text.index("Waiting for a reply") < text.index("Rejected")


def test_rows_are_numbered_in_the_order_given_and_titles_link_to_the_posting() -> None:
    data = build([row(1), row(2), row(3)])
    reader = PdfReader(io.BytesIO(data))
    text = reader.pages[0].extract_text()
    assert text.index("Job 1") < text.index("Job 2") < text.index("Job 3")
    links = [a.get_object()["/A"]["/URI"] for a in reader.pages[0].get("/Annots", [])]
    assert sorted(links) == [
        "https://example.com/1",
        "https://example.com/2",
        "https://example.com/3",
    ]


def test_a_long_list_continues_on_more_pages_with_the_header_and_page_numbers() -> None:
    data = build(
        [
            row(n, title="A long job title that needs wrapping across lines " * 2)
            for n in range(1, 41)
        ]
    )
    pages = pdf_pages(data)
    assert len(pages) >= 3
    for number, text in enumerate(pages, start=1):
        assert "Employer" in text and "Job title" in text  # the header row is repeated
        assert f"Page {number} of {len(pages)}" in text
    assert "Employer 40" in pages[-1]


def test_no_applications_gives_a_clear_page_not_an_empty_table() -> None:
    [text] = pdf_pages(build([]))
    assert "No applications yet" in text and "0 applications" in text and "Employer" not in text


def test_accents_dashes_and_characters_a_font_may_lack_do_not_break_the_pdf() -> None:
    data = build(
        [row(1, employer="Banque d'Afrique – Chargé(e)", title="Dev → Lead été", note="✓ done")]
    )
    [text] = pdf_pages(data)
    assert "Chargé(e)" in text and "Banque d'Afrique" in text


def test_text_in_a_row_cannot_inject_markup() -> None:
    [text] = pdf_pages(
        build([row(1, title="<b>Bold</b> & <link href='x'>Q</link>", employer="R&D <Ltd>")])
    )
    assert "<b>Bold</b> & <link href='x'>Q</link>" in text and "R&D <Ltd>" in text


# ---- rows from the tracker ---------------------------------------------------------------


def decide(
    db: Session,
    employer_id: int,
    external_id: str,
    final: DecisionType,
    stages: list[tuple[str, datetime]],
    **extra: Any,
) -> None:
    history = [{"stage": stage, "at": at.isoformat()} for stage, at in stages]
    db.add(
        JobDecision(
            employer_id=employer_id,
            external_id=external_id,
            decision=final,
            history=history,
            **extra,
        )
    )


@pytest.fixture
def tracked(db: Session, no_age_limit: None) -> dict[str, int]:
    now = utcnow()
    emp = make_employer(db, "acme", name="Acme Bank")
    jobs = {
        "old": make_job(db, emp, "1", "Oldest Application", expires_at=now + timedelta(days=5), location="Nairobi"),
        "new": make_job(db, emp, "2", "Newest Application", expires_at=None),
        "late": make_job(db, emp, "3", "Late Night Application", expires_at=now + timedelta(days=1)),
        "saved": make_job(db, emp, "4", "Only Saved"),
        "ruled": make_job(db, emp, "5", "Ruled Out"),
        "rejected": make_job(db, emp, "6", "Turned Down", expires_at=now - timedelta(days=2)),
    }  # fmt: skip
    decide(
        db,
        emp.id,
        "1",
        DecisionType.interview,
        [("applied", now - timedelta(days=20)), ("interview", now - timedelta(days=10))],
        note="Panel on Friday",
        follow_up_on=date(2026, 12, 1),
    )
    decide(db, emp.id, "2", DecisionType.applied, [("applied", now - timedelta(days=2))])
    # applied at 22:30 UTC = 01:30 the next day in Nairobi
    decide(
        db,
        emp.id,
        "3",
        DecisionType.applied,
        [("applied", datetime(2026, 11, 9, 22, 30, tzinfo=UTC))],
    )
    decide(db, emp.id, "4", DecisionType.saved, [("saved", now)])
    decide(
        db,
        emp.id,
        "5",
        DecisionType.ruled_out,
        [("applied", now - timedelta(days=30)), ("ruled_out", now)],
    )
    decide(
        db,
        emp.id,
        "6",
        DecisionType.rejected,
        [("applied", now - timedelta(days=15)), ("rejected", now - timedelta(days=3))],
    )
    db.commit()
    return {name: job.id for name, job in jobs.items()}


def get_pdf(client: TestClient, query: str = "") -> tuple[Any, str]:
    response = client.get(f"/api/v1/hunt/applications.pdf{query}")
    assert response.status_code == 200
    return response, " ".join(" ".join(pdf_pages(response.content)).split())  # wrapped lines joined


def test_the_endpoint_lists_only_jobs_you_applied_for_oldest_first(
    client: TestClient, tracked: dict[str, int]
) -> None:
    response, text = get_pdf(client)
    assert response.headers["content-type"] == "application/pdf"
    assert response.headers["content-disposition"].startswith(
        'attachment; filename="job-applications-'
    )
    assert response.headers["content-disposition"].endswith('.pdf"')
    assert "4 applications" in text
    assert "Only Saved" not in text and "Ruled Out" not in text  # not applications
    order = [text.index(t) for t in ("Oldest Application", "Turned Down", "Newest Application")]
    assert order == sorted(order)  # oldest application first
    assert "Panel on Friday" in text and "Follow up: 01 Dec 2026" in text
    assert "Interview" in text and "Rejected" in text


def test_dates_follow_the_configured_time_zone_and_closed_jobs_say_so(
    client: TestClient, tracked: dict[str, int]
) -> None:
    _, text = get_pdf(client)
    assert "10 Nov 2026" in text  # applied 22:30 UTC on the 9th = 01:30 on the 10th in Nairobi
    assert "closed" in text  # the rejected job's deadline has passed
    assert "No closing day listed" in text


def test_the_stage_filter_narrows_the_list_and_a_bad_stage_is_refused(
    client: TestClient, tracked: dict[str, int]
) -> None:
    _, text = get_pdf(client, "?stage=interview")
    assert (
        "1 application" in text
        and "Oldest Application" in text
        and "Newest Application" not in text
    )
    assert "At interview stage" in text
    assert client.get("/api/v1/hunt/applications.pdf?stage=saved").status_code == 422


def test_an_empty_tracker_still_gives_a_valid_pdf(client: TestClient) -> None:
    _, text = get_pdf(client)
    assert "No applications yet" in text


# ---- e-mail --------------------------------------------------------------------------------


class FakeSMTP:
    sent: ClassVar[list[Any]] = []
    fail: ClassVar[Exception | None] = None

    def __init__(self, host: str, port: int, timeout: float) -> None: ...

    def __enter__(self) -> "FakeSMTP":
        return self

    def __exit__(self, *args: object) -> None:
        return None

    def starttls(self) -> None: ...

    def login(self, user: str, password: str) -> None: ...

    def send_message(self, message: Any) -> None:
        if FakeSMTP.fail:
            raise FakeSMTP.fail
        FakeSMTP.sent.append(message)


@pytest.fixture
def mail(monkeypatch: pytest.MonkeyPatch, settings: Settings) -> type[FakeSMTP]:
    FakeSMTP.sent, FakeSMTP.fail = [], None
    monkeypatch.setattr(smtplib, "SMTP", FakeSMTP)
    settings.smtp_host, settings.smtp_from = "smtp.example.com", "radar@example.com"
    return FakeSMTP


def test_the_pdf_is_sent_as_an_attachment(
    client: TestClient, tracked: dict[str, int], mail: type[FakeSMTP]
) -> None:
    response = client.post(
        "/api/v1/hunt/applications/email",
        json={"to": "me@example.com", "message": "My list so far."},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["sent_to"] == "me@example.com" and body["applications"] == 4
    assert body["attachment"].startswith("job-applications-") and body["attachment"].endswith(
        ".pdf"
    )
    [sent] = mail.sent
    parsed = message_from_string(sent.as_string(), policy=policy.default)
    assert parsed["To"] == "me@example.com" and parsed["From"] == "radar@example.com"
    assert parsed["Subject"].startswith("Job applications (4) - ")
    assert "My list so far." in parsed.get_body(("plain",)).get_content()  # type: ignore[union-attr]
    [attachment] = list(parsed.iter_attachments())
    assert (
        attachment.get_content_type() == "application/pdf"
        and attachment.get_filename() == body["attachment"]
    )
    pdf = attachment.get_content()
    assert pdf.startswith(b"%PDF-") and "Oldest Application" in "\n".join(pdf_pages(pdf))


def test_without_an_address_the_notification_address_is_used(
    client: TestClient, db: Session, tracked: dict[str, int], mail: type[FakeSMTP]
) -> None:
    assert (
        client.post("/api/v1/hunt/applications/email", json={}).status_code == 400
    )  # none set anywhere
    prefs.set_override(db, prefs.NOTIFY_EMAIL_TO, "alerts@example.com")
    db.commit()
    response = client.post("/api/v1/hunt/applications/email", json={"stage": "interview"})
    assert response.status_code == 200 and response.json()["sent_to"] == "alerts@example.com"
    assert response.json()["applications"] == 1


@pytest.mark.parametrize(
    "address",
    [
        "not-an-email",
        "a@b.com, c@d.com",
        "Name <a@b.com>",
        "a@b.com\nBcc: x@y.com",
        "a@b",
        "@b.com",
        "a b@c.com",
    ],
)
def test_only_one_plain_address_is_accepted(
    client: TestClient, tracked: dict[str, int], mail: type[FakeSMTP], address: str
) -> None:
    response = client.post("/api/v1/hunt/applications/email", json={"to": address})
    assert response.status_code == 400 and "address" in response.json()["error"]["message"]
    assert mail.sent == []


def test_it_says_so_when_mail_is_not_set_up_or_the_server_refuses(
    client: TestClient, settings: Settings, tracked: dict[str, int], mail: type[FakeSMTP]
) -> None:
    mail.fail = smtplib.SMTPAuthenticationError(535, b"bad login")
    refused = client.post("/api/v1/hunt/applications/email", json={"to": "me@example.com"})
    assert refused.status_code == 503 and "Login refused" in refused.json()["error"]["message"]
    mail.fail = smtplib.SMTPServerDisconnected("gone")
    down = client.post("/api/v1/hunt/applications/email", json={"to": "me@example.com"})
    assert down.status_code == 503 and "not sent" in down.json()["error"]["message"]
    settings.smtp_host = None
    unset = client.post("/api/v1/hunt/applications/email", json={"to": "me@example.com"})
    assert unset.status_code == 400 and "JOBRADAR_SMTP_HOST" in unset.json()["error"]["message"]
    assert mail.sent == []

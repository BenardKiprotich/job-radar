from datetime import UTC, datetime
from email import message_from_string, policy
from typing import Any

import pytest

from job_radar.config.settings import Settings
from job_radar.modules.hunt.schemas import CvMatch, HuntJob, JobSkill
from job_radar.modules.notifications import email_template, service


def job(**over: Any) -> HuntJob:
    base: dict[str, Any] = dict(
        job_id=1, employer_id=1, employer_name="Zeraki", title="Senior <Java> Engineer",
        location="Nairobi, Kenya", location_tier="Nairobi", arrangement="hybrid",
        employment_class="permanent / full-time", salary="Ksh 200,000 - 280,000", posted_at=None,
        expires_at=None, days_left=3, apply_url="https://x.example/jobs/1?a=1&b=2", category_id=6,
        category_name="Related Software Engineering", score=68,
        reasons=["Title matches Related Software Engineering", "Nairobi", "Mentions Java"],
        stack=["Java"], skills=[JobSkill(name="Java", level="required", yours=True)],
        first_seen_at=datetime(2026, 10, 13, tzinfo=UTC), experience_years=5, seniority="mid",
        cv_match=CvMatch(score=83, matched=["Java"], missing=[]), flags=[], filtered_reason=None,
        verification="confirmed", verification_reason="", duplicates=0, decision=None, note=None, previous_application=None,
        apply_email=None, apply_subject=None,
    )  # fmt: skip
    base.update(over)
    return HuntJob(**base)


def test_html_and_text_carry_the_useful_facts_and_escape_user_content() -> None:
    text, html = email_template.matches_email(
        [job()], heading="Your 1 best match", intro="Intro line.", app_url="http://localhost:3000/"
    )

    assert "Senior &lt;Java&gt; Engineer" in html and "<Java>" not in html  # escaped
    assert 'href="https://x.example/jobs/1?a=1&amp;b=2"' in html
    assert "CV match 83%" in html and "5+ years asked" in html and "Ksh 200,000" in html
    assert "Closes in 3 days" in html
    assert 'href="http://localhost:3000/hunt"' in html  # trailing slash handled
    assert "Mentions Java" in html and "Nairobi<" not in html.split("Mentions Java")[0][-40:]
    assert "Apply: https://x.example/jobs/1?a=1&b=2" in text and "Closes in 3 days" in text


def test_missing_deadline_is_called_out() -> None:
    _, html = email_template.matches_email(
        [job(days_left=None)], heading="H", intro="I", app_url="http://app"
    )
    assert "No closing date published" in html


def test_the_message_is_multipart_with_plain_and_html_parts(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import smtplib

    captured: list[Any] = []

    class FakeSMTP:
        def __init__(self, host: str, port: int, timeout: float) -> None: ...

        def __enter__(self) -> "FakeSMTP":
            return self

        def __exit__(self, *args: object) -> None:
            return None

        def starttls(self) -> None: ...

        def login(self, user: str, password: str) -> None: ...

        def send_message(self, message: Any) -> None:
            captured.append(message)

    monkeypatch.setattr(smtplib, "SMTP", FakeSMTP)
    text, html = email_template.message_email("Hello", ["One line."], app_url="http://app")

    result = service.send_email(
        Settings(smtp_host="smtp.example.com", smtp_from="me@example.com"),
        "Subject", text, "you@example.com", html,
    )  # fmt: skip

    assert result.ok
    parsed = message_from_string(captured[0].as_string(), policy=policy.default)
    assert parsed.get_content_type() == "multipart/alternative"
    assert parsed.get_body(("plain",)) is not None and parsed.get_body(("html",)) is not None
    assert "One line." in parsed.get_body(("html",)).get_content()  # type: ignore[union-attr]

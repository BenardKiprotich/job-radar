# ruff: noqa: RUF001
"""CV ordered for a job, cover letter guard, interview preparation."""

import io
from collections.abc import Iterator, Sequence
from typing import Any

import pytest
from fastapi.testclient import TestClient
from pypdf import PdfReader
from sqlalchemy.orm import Session

from job_radar.modules.ai.provider import AiUnavailableError
from job_radar.modules.ai.router import get_provider
from job_radar.modules.apply import letter
from job_radar.modules.apply.cvdoc import CvFormatError, parse
from job_radar.shared import preferences as prefs
from tests.factories import make_employer, make_job
from tests.modules.ai.fakes import FakeProvider

CV = """AMINA OTIENO
Platform Engineer | Integration and Automation
Nairobi, Kenya | +254 700 000 000 | amina@example.com

PROFILE

Engineer who builds and runs integration platforms for banks.

TECHNICAL SKILLS

• Databases: PostgreSQL, MySQL, SQL query writing.
• Integration and APIs: REST APIs, webhooks, Kafka consumers.
• Monitoring: Prometheus and Grafana dashboards.

PROFESSIONAL EXPERIENCE

Automation Engineer | Acme Bank
Dec 2024 – Present

• Wrote SQL reports for the finance team every month.
• Exposed Prometheus metrics from a Spring Boot service and built Grafana dashboards.
• Built Kafka consumers that retry safely.

Teller | Acme Bank
Jan 2022 – Dec 2023

• Handled customer transactions at the branch counter.

EDUCATION

BSc Computer Science | Example University
2016 – 2020

CERTIFICATIONS

• Spring Professional, Example Academy
"""


class TopicProvider(FakeProvider):
    """Embeds by topic so ordering is predictable; the letter draft and questions are settable."""

    def __init__(self) -> None:
        super().__init__()
        self.draft: dict[str, Any] = {}
        self.letter = ""

    def embed(self, texts: Sequence[str]) -> list[list[float]]:
        if self.down:
            raise AiUnavailableError("Ollama is not reachable")
        out = []
        for t in texts:
            low = t.lower()
            out.append([1.0 if "prometheus" in low or "grafana" in low else 0.0,
                        1.0 if "kafka" in low else 0.0, 0.0])  # fmt: skip
        return out

    def chat_stream(self, messages: Sequence[dict[str, str]]) -> Iterator[str]:
        if self.down:
            raise AiUnavailableError("Ollama is not reachable")
        yield self.letter

    def generate_json(self, system: str, prompt: str, schema: dict[str, Any]) -> dict[str, Any]:
        if self.down:
            raise AiUnavailableError("Ollama is not reachable")
        self.json_calls += 1
        return self.draft


@pytest.fixture
def provider(client: TestClient) -> TopicProvider:
    fake = TopicProvider()
    client.app.dependency_overrides[get_provider] = lambda: fake  # type: ignore[attr-defined]
    return fake


@pytest.fixture
def job_id(db: Session, no_age_limit: None) -> int:
    prefs.set_override(db, prefs.CV_TEXT, CV)
    prefs.set_override(db, prefs.AI_ENABLED, True)
    employer = make_employer(db, "globex")
    job = make_job(
        db, employer, "1", "Observability Engineer",
        description_text="Own Prometheus and Grafana monitoring for our platform.",
    )  # fmt: skip
    db.commit()
    return job.id


def _text(pdf_bytes: bytes) -> str:
    return "\n".join(p.extract_text() for p in PdfReader(io.BytesIO(pdf_bytes)).pages)


def test_cv_is_read_into_roles_skills_and_education() -> None:
    doc = parse(CV)
    assert doc.name == "AMINA OTIENO" and doc.headline.startswith("Platform Engineer")
    assert [r.title for r in doc.roles] == ["Automation Engineer | Acme Bank", "Teller | Acme Bank"]
    assert doc.roles[0].dates == "Dec 2024 – Present" and len(doc.roles[0].bullets) == 3
    assert len(doc.skills) == 3 and doc.education[0][1].startswith("2016")
    assert doc.certifications == ["Spring Professional, Example Academy"]
    with pytest.raises(CvFormatError):
        parse("just some text without sections")


def test_cv_pdf_puts_the_relevant_lines_first_and_loses_nothing(
    client: TestClient, provider: TopicProvider, job_id: int
) -> None:
    response = client.get(f"/api/v1/apply/jobs/{job_id}/cv")
    assert response.status_code == 200 and response.headers["content-type"] == "application/pdf"
    assert response.headers["x-ordering"] == "embeddings"
    text = _text(response.content)
    assert text.index("Monitoring: Prometheus") < text.index("Databases: PostgreSQL")
    assert text.index("Exposed Prometheus metrics") < text.index("Wrote SQL reports")
    assert text.index("Automation Engineer | Acme Bank") < text.index("Teller | Acme Bank")  # dates
    for kept in ("Handled customer transactions", "Spring Professional", "BSc Computer Science"):
        assert kept in text


def test_cv_pdf_works_without_ai_and_accepts_your_own_headline(
    client: TestClient, db: Session, provider: TopicProvider, job_id: int
) -> None:
    prefs.set_override(db, prefs.AI_ENABLED, False)
    db.commit()
    response = client.get(f"/api/v1/apply/jobs/{job_id}/cv?headline=My own headline")
    assert response.status_code == 200 and response.headers["x-ordering"] == "keywords"
    text = _text(response.content)
    assert "My own headline" in text and "Platform Engineer | Integration" not in text
    assert text.index("Monitoring: Prometheus") < text.index("Databases: PostgreSQL")


def test_cv_pdf_needs_a_saved_cv_in_the_expected_layout(
    client: TestClient, db: Session, provider: TopicProvider, job_id: int
) -> None:
    prefs.set_override(db, prefs.CV_TEXT, "no layout here")
    db.commit()
    assert client.get(f"/api/v1/apply/jobs/{job_id}/cv").status_code == 400
    assert client.get("/api/v1/apply/jobs/999999/cv").status_code == 404


def test_letter_guard_rejects_numbers_and_names_your_cv_lacks() -> None:
    args = (CV, "Observability Engineer", "Globex", "Amina Otieno")
    assert letter.violations("I built Kafka consumers and Grafana dashboards.", *args) == []
    bad = letter.violations("I cut costs by 40% using Kubernetes and Ansible at Initech.", *args)
    assert "number 40" in bad and "term Kubernetes" in bad and "term Initech" in bad


def test_cover_letter_uses_a_clean_model_draft(
    client: TestClient, provider: TopicProvider, job_id: int
) -> None:
    provider.letter = (
        "I am applying for the Observability Engineer role at Globex. I work as an Automation Engineer.\n\n"
        "I exposed Prometheus metrics and built Grafana dashboards, and I built Kafka consumers that retry safely.\n\n"
        "I would welcome the chance to discuss this role with you."
    )
    response = client.post(f"/api/v1/apply/jobs/{job_id}/cover-letter")
    assert response.status_code == 200 and response.headers["x-letter-source"] == "model"
    text = _text(response.content)
    assert "Dear Hiring Team" in text and "Grafana dashboards" in text and "Yours sincerely" in text


def test_cover_letter_falls_back_to_the_template_when_the_draft_invents_things(
    client: TestClient, provider: TopicProvider, job_id: int
) -> None:
    provider.letter = (
        "I am applying for the Observability Engineer role at Globex.\n\n"
        "I saved my team 40% using Kubernetes and Prometheus in production.\n\n"
        "I would welcome the chance to discuss this role with you."
    )
    response = client.post(f"/api/v1/apply/jobs/{job_id}/cover-letter")
    assert response.headers["x-letter-source"] == "template"
    assert "number 40" in response.headers["x-letter-notes"]
    text = _text(response.content)
    assert "Kubernetes" not in text and "Exposed Prometheus metrics" in text  # your own words


def test_cover_letter_template_when_asked_or_when_ai_is_off(
    client: TestClient, db: Session, provider: TopicProvider, job_id: int
) -> None:
    provider.json_calls = 0
    plain = client.post(f"/api/v1/apply/jobs/{job_id}/cover-letter?use_model=false")
    assert plain.headers["x-letter-source"] == "template" and provider.json_calls == 0
    prefs.set_override(db, prefs.AI_ENABLED, False)
    db.commit()
    off = client.post(f"/api/v1/apply/jobs/{job_id}/cover-letter")
    assert (
        off.headers["x-letter-source"] == "template"
        and "switched off" in off.headers["x-letter-notes"]
    )


def test_interview_prep_attaches_cv_lines_by_code_and_lists_gaps(
    client: TestClient, provider: TopicProvider, job_id: int
) -> None:
    provider.draft = {"questions": [
        {"question": "How do you expose Prometheus metrics from a service?", "checks": "Hands-on monitoring."},
        {"question": "Tell me about running Terraform at scale in production?", "checks": "Infra as code."},
        {"question": "How do you expose Prometheus metrics from a service?", "checks": "Duplicate."},
        {"question": "Why?", "checks": "Too short to keep."},
    ]}  # fmt: skip
    assert client.get(f"/api/v1/apply/jobs/{job_id}/interview-prep").json()["state"] == "missing"
    body = client.post(f"/api/v1/apply/jobs/{job_id}/interview-prep").json()
    assert body["state"] == "ready" and len(body["questions"]) == 2
    first, second = body["questions"]
    assert "Prometheus" in first["evidence"]["cv_line"] and first["evidence"]["label"] != "missing"
    assert second["evidence"] is None  # nothing in the CV comes close: prepare an honest answer
    assert body["analysed"] is False and body["gaps"] == []
    again = client.post(f"/api/v1/apply/jobs/{job_id}/interview-prep").json()
    assert again["state"] == "ready" and provider.json_calls == 1  # kept, not made again


def test_interview_prep_goes_stale_and_reports_a_model_failure(
    client: TestClient, db: Session, provider: TopicProvider, job_id: int
) -> None:
    provider.draft = {
        "questions": [{"question": "How do you monitor a production platform?", "checks": "x"}]
    }
    client.post(f"/api/v1/apply/jobs/{job_id}/interview-prep")
    prefs.set_override(db, prefs.CV_TEXT, CV + "\n• Learning Rust, Example Academy\n")
    db.commit()
    assert client.get(f"/api/v1/apply/jobs/{job_id}/interview-prep").json()["state"] == "stale"
    provider.down = True
    assert client.post(f"/api/v1/apply/jobs/{job_id}/interview-prep?force=true").status_code == 503
    assert client.get(f"/api/v1/apply/jobs/{job_id}/interview-prep").json()["state"] == "failed"


def test_interview_prep_is_refused_while_ai_is_off(
    client: TestClient, db: Session, provider: TopicProvider, job_id: int
) -> None:
    prefs.set_override(db, prefs.AI_ENABLED, False)
    db.commit()
    assert client.post(f"/api/v1/apply/jobs/{job_id}/interview-prep").status_code == 400

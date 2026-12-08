from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session, sessionmaker

from job_radar.config.database import get_sessionmaker
from job_radar.modules.ai.router import get_provider
from job_radar.modules.ai.schemas import ChatMessage
from job_radar.shared import preferences as prefs
from tests.factories import make_employer, make_job
from tests.modules.ai.fakes import FakeProvider

ADVERT = "We need Java developers. At least 3 years of Java experience. Kubernetes is an advantage."
FACTS = {
    "degree": "BSc Information Technology",
    "certifications": [],
    "jobs": [
        {"employer": "E&M", "title": "Dev", "start": "2021-01", "end": "2024-12",
         "technologies": ["Java"], "domains": []},
    ],
}  # fmt: skip


@pytest.fixture
def fake(client: TestClient) -> Iterator[FakeProvider]:
    provider = FakeProvider()
    client.app.dependency_overrides[get_provider] = lambda: provider  # type: ignore[attr-defined]
    yield provider


@pytest.fixture
def job_id(db: Session, no_age_limit: None) -> int:
    employer = make_employer(db)
    job = make_job(db, employer, "1", "Java Developer", description_text=ADVERT)
    return job.id


def enable(db: Session) -> None:
    prefs.set_override(db, prefs.AI_ENABLED, True)
    db.commit()


def test_analysis_is_refused_while_ai_is_off(
    client: TestClient, fake: FakeProvider, job_id: int
) -> None:
    response = client.post(f"/api/v1/ai/jobs/{job_id}/analyse")
    assert response.status_code == 400
    assert fake.json_calls == 0


def test_missing_until_analysed_then_ready(
    client: TestClient, db: Session, fake: FakeProvider, job_id: int
) -> None:
    enable(db)
    assert client.get(f"/api/v1/ai/jobs/{job_id}").json()["state"] == "missing"
    body = client.post(f"/api/v1/ai/jobs/{job_id}/analyse").json()
    assert body["state"] == "ready"
    texts = {r["text"]: r for r in body["requirements"]}
    assert len(texts) == 4
    cobol = texts["Expert in COBOL"]
    assert cobol["skill"] is None and cobol["years"] is None  # invented, so dropped
    assert body["requirements"][0]["kind"] == "mandatory"
    assert body["summary"]["desirable"]["unverified"] == 1  # no facts yet


def test_unchanged_job_is_not_read_again(
    client: TestClient, db: Session, fake: FakeProvider, job_id: int
) -> None:
    enable(db)
    client.post(f"/api/v1/ai/jobs/{job_id}/analyse")
    client.post(f"/api/v1/ai/jobs/{job_id}/analyse")
    assert fake.json_calls == 1
    client.post(f"/api/v1/ai/jobs/{job_id}/analyse?force=true")
    assert fake.json_calls == 2


def test_cv_change_redoes_evidence_but_not_reading(
    client: TestClient, db: Session, fake: FakeProvider, job_id: int
) -> None:
    enable(db)
    prefs.set_override(db, prefs.CV_TEXT, "Built Java payment services for a bank in Nairobi.")
    db.commit()
    first = client.post(f"/api/v1/ai/jobs/{job_id}/analyse").json()
    java = next(r for r in first["requirements"] if r["skill"] == "Java")
    assert java["evidence"]["label"] == "direct"
    assert "Java" in java["evidence"]["cv_line"]
    prefs.set_override(db, prefs.CV_TEXT, "Managed a retail shop and supervised staff daily.")
    db.commit()
    assert client.get(f"/api/v1/ai/jobs/{job_id}").json()["state"] == "stale"
    second = client.post(f"/api/v1/ai/jobs/{job_id}/analyse").json()
    assert fake.json_calls == 1  # the advert was not read again
    java = next(r for r in second["requirements"] if r["skill"] == "Java")
    assert java["evidence"]["label"] == "missing"


def test_changing_the_model_makes_it_stale(
    client: TestClient, db: Session, fake: FakeProvider, job_id: int
) -> None:
    enable(db)
    client.post(f"/api/v1/ai/jobs/{job_id}/analyse")
    fake.chat_model = "another-model"
    assert client.get(f"/api/v1/ai/jobs/{job_id}").json()["state"] == "stale"


def test_eligibility_follows_my_facts_without_reanalysis(
    client: TestClient, db: Session, fake: FakeProvider, job_id: int
) -> None:
    enable(db)
    client.post(f"/api/v1/ai/jobs/{job_id}/analyse")
    assert client.put("/api/v1/ai/facts", json=FACTS).status_code == 200
    body = client.get(f"/api/v1/ai/jobs/{job_id}").json()
    by_skill = {r["skill"]: r for r in body["requirements"] if r["skill"]}
    assert by_skill["Java"]["status"] == "met"
    assert by_skill["Kubernetes"]["status"] == "not_met"
    edu = next(r for r in body["requirements"] if r["category"] == "education")
    assert edu["status"] == "met"
    assert body["facts_filled"] is True
    assert fake.json_calls == 1


def test_ollama_down_is_recorded_not_raised(client: TestClient, db: Session, job_id: int) -> None:
    enable(db)
    down = FakeProvider(down=True)
    client.app.dependency_overrides[get_provider] = lambda: down  # type: ignore[attr-defined]
    body = client.post(f"/api/v1/ai/jobs/{job_id}/analyse").json()
    assert body["state"] == "failed" and "reachable" in body["error"]
    assert client.get("/api/v1/ai/status").json()["reachable"] is False
    assert client.get("/api/v1/hunt").status_code == 200  # the rest of the app is unaffected


def test_status_reports_missing_model(client: TestClient, fake: FakeProvider) -> None:
    fake.embed_model = "not-installed"
    body = client.get("/api/v1/ai/status").json()
    assert body["reachable"] and not body["embed_model_ready"]
    assert "ollama pull not-installed" in body["message"]


def test_facts_validation_and_draft(client: TestClient, db: Session, fake: FakeProvider) -> None:
    bad = {"jobs": [{"employer": "X", "title": "Y", "start": "2020/01"}]}
    assert client.put("/api/v1/ai/facts", json=bad).status_code == 422
    enable(db)
    assert client.post("/api/v1/ai/facts/draft").status_code == 400  # no CV saved
    prefs.set_override(db, prefs.CV_TEXT, "Java developer at E&M 2021-01 to 2024-12")
    db.commit()
    fake.answer = {"degree": None, "certifications": [], "jobs": [
        {"employer": "E&M", "title": "Dev", "start": "2021-01", "end": "2024-12",
         "technologies": ["Java"], "domains": []},
        {"employer": "Bad", "title": "Dates", "start": "last year", "end": None,
         "technologies": [], "domains": []},
    ]}  # fmt: skip
    draft = client.post("/api/v1/ai/facts/draft").json()["facts"]
    assert [j["employer"] for j in draft["jobs"]] == ["E&M"]  # the bad one is left out
    assert client.get("/api/v1/ai/facts").json()["facts"] is None  # not saved


def test_chat_streams_and_is_grounded(
    client: TestClient, db: Session, fake: FakeProvider, job_id: int
) -> None:
    enable(db)
    response = client.post(
        "/api/v1/ai/chat",
        json={"messages": [{"role": "user", "content": "Tell me about the Java Developer job"}],
              "job_id": job_id},
    )  # fmt: skip
    assert response.status_code == 200 and response.text == "Hello there"
    system = fake.last_messages[0]["content"]
    assert f"#{job_id} Java Developer" in system and "never invent" in system
    assert fake.last_messages[-1]["content"].startswith("Tell me")


def test_chat_when_ollama_is_down_is_503(client: TestClient, db: Session) -> None:
    enable(db)
    down = FakeProvider(down=True)
    client.app.dependency_overrides[get_provider] = lambda: down  # type: ignore[attr-defined]
    body = {"messages": [{"role": "user", "content": "hi"}]}
    assert client.post("/api/v1/ai/chat", json=body).status_code == 503


def test_bulk_analyses_role_jobs_only(
    client: TestClient, db: Session, fake: FakeProvider, job_id: int
) -> None:
    enable(db)
    client.app.dependency_overrides[get_sessionmaker] = lambda: sessionmaker(  # type: ignore[attr-defined]
        bind=db.get_bind(), expire_on_commit=False
    )
    make_job(db, make_employer(db, "other"), "9", "Chef", description_text="Cook food")
    started = client.post("/api/v1/ai/analyse-all").json()
    assert started["total"] == 1  # the chef job is not related to your role keywords
    status = client.get("/api/v1/ai/analyse-all/status").json()
    assert status["done"] == 1 and not status["running"]
    assert client.get(f"/api/v1/ai/jobs/{job_id}").json()["state"] == "ready"


def test_stop_ends_the_batch_before_the_next_job(
    client: TestClient, db: Session, fake: FakeProvider, job_id: int
) -> None:
    from job_radar.modules.ai import service

    enable(db)
    make_job(db, make_employer(db, "second"), "2", "Java Engineer", description_text=ADVERT)
    ids = service.start_bulk(db, fake, force=False)
    assert len(ids) == 2
    service.stop_bulk()
    factory = sessionmaker(bind=db.get_bind(), expire_on_commit=False)
    service.run_bulk(ids, factory, force=False, factory=lambda _db: fake)
    assert fake.json_calls == 0 and not service.bulk_status().running


def test_role_related_matches_whole_words_only() -> None:
    from job_radar.modules.ai.service import role_related

    words = ["api", "java", "backend"]
    assert role_related("Senior Java Developer", words)
    assert role_related("API Integration Engineer", words)
    assert not role_related("Capital Markets Legal Officer", words)  # "api" inside "capital"
    assert not role_related("Commercial Contract Legal Officer", words)
    assert role_related("Anything", [])  # no keywords: nothing is filtered out


def _ask(client: TestClient, text: str, job_id: int | None = None) -> None:
    body: dict[str, object] = {"messages": [{"role": "user", "content": text}]}
    if job_id is not None:
        body["job_id"] = job_id
    assert client.post("/api/v1/ai/chat", json=body).status_code == 200


def test_chat_gets_the_real_tracker_and_the_whole_cv(
    client: TestClient, db: Session, fake: FakeProvider, job_id: int
) -> None:
    enable(db)
    other = make_job(db, make_employer(db, "second"), "2", "Support Engineer", description_text="x")
    client.put("/api/v1/hunt/decisions", json={"job_id": job_id, "decision": "applied"})
    client.put("/api/v1/hunt/decisions", json={"job_id": other.id, "decision": "saved"})
    cv = "Intro line that is long enough. " * 150 + "FINAL-LINE-OF-THE-CV"  # about 4,800 characters
    prefs.set_override(db, prefs.CV_TEXT, cv)
    db.commit()
    _ask(client, "which jobs did I apply for?")
    system = fake.last_messages[0]["content"]
    assert "YOUR TRACKER" in system
    assert f"applied: \n  #{job_id} Java Developer" in system
    assert f"saved: \n  #{other.id} Support Engineer" in system
    assert "interview: (none)" in system  # an empty stage is stated, so it cannot be invented
    assert "FINAL-LINE-OF-THE-CV" in system  # the CV is no longer cut after 2,500 characters
    assert "Never state a salary range" in system


def test_a_job_the_user_names_by_id_has_its_advert_in_context(
    client: TestClient, db: Session, fake: FakeProvider, job_id: int
) -> None:
    enable(db)
    other = make_job(
        db,
        make_employer(db, "second"),
        "2",
        "Quality Analyst",
        description_text="UNIQUE-ADVERT-TEXT",
    )
    _ask(client, f"how do I qualify for #{other.id}?")
    assert "UNIQUE-ADVERT-TEXT" in fake.last_messages[0]["content"]
    _ask(client, "how do I qualify for #99999?")  # unknown id: ignored, not an error
    assert "#99999" not in fake.last_messages[0]["content"]


def test_mentioned_job_ids_newest_first_and_users_only() -> None:
    from job_radar.modules.ai.schemas import ChatMessage
    from job_radar.modules.ai.service import mentioned_job_ids

    messages = [
        ChatMessage(role="user", content="compare #1 and #2"),
        ChatMessage(role="assistant", content="#7 is better"),
        ChatMessage(role="user", content="and #3, plus #1 again"),
    ]
    assert mentioned_job_ids(messages) == [1, 3, 2]


def test_tracker_questions_are_answered_by_code_even_after_wrong_earlier_answers(
    client: TestClient, db: Session, fake: FakeProvider, job_id: int
) -> None:
    enable(db)
    client.put("/api/v1/hunt/decisions", json={"job_id": job_id, "decision": "applied"})
    body = {
        "messages": [
            {"role": "user", "content": "jobs I applied"},
            {"role": "assistant", "content": "Applied: #9999 Head of Everything | Absa"},
            {
                "role": "user",
                "content": "return for me the jobs I have applied and those bookmarked",
            },
        ]
    }
    fake.last_messages = []
    text = client.post("/api/v1/ai/chat", json=body).text
    assert f"#{job_id} Java Developer" in text and "9999" not in text
    assert "Saved (bookmarked):\n  (none)" in text
    assert fake.last_messages == []  # the model was not asked at all


def test_judgement_questions_still_go_to_the_model(
    client: TestClient, db: Session, fake: FakeProvider, job_id: int
) -> None:
    enable(db)
    _ask(client, f"how well do I qualify for the job I applied to, #{job_id}?")
    assert fake.last_messages  # asked the model: this needs judgement, not a lookup


def test_a_running_chat_holds_back_the_bulk_analysis(
    client: TestClient, db: Session, fake: FakeProvider, job_id: int
) -> None:
    from job_radar.modules.ai import service

    enable(db)
    stream = service.chat(db, fake, [ChatMessage(role="user", content="hello there")], None)
    next(stream)  # an answer is being written
    assert service._chats_active == 1
    list(stream)
    assert service._chats_active == 0  # released when it ends


def test_deadline_questions_are_answered_by_code_with_the_real_week(
    client: TestClient, db: Session, fake: FakeProvider
) -> None:
    from datetime import timedelta

    from job_radar.shared.utils import utcnow

    enable(db)
    employer = make_employer(db, "deadlines")
    today = utcnow().replace(hour=12, minute=0, second=0, microsecond=0)
    week_end = today.date() + timedelta(days=6 - today.weekday())
    left_in_week = (week_end - today.date()).days
    soon = make_job(
        db, employer, "1", "Java Soon Job", expires_at=today + timedelta(days=left_in_week)
    )
    later = make_job(
        db, employer, "2", "Java Later Job", expires_at=today + timedelta(days=left_in_week + 3)
    )
    make_job(db, employer, "3", "No Deadline Job")
    db.commit()
    fake.last_messages = []

    this_week = client.post(
        "/api/v1/ai/chat",
        json={"messages": [{"role": "user", "content": "Which jobs close this week?"}]},
    ).text
    assert f"#{soon.id} Java Soon Job" in this_week and "Java Later Job" not in this_week
    assert "No Deadline Job" not in this_week and not fake.last_messages  # the model was not asked

    ten_days = client.post(
        "/api/v1/ai/chat",
        json={"messages": [{"role": "user", "content": "jobs closing in 10 days"}]},
    ).text
    assert f"#{soon.id}" in ten_days and f"#{later.id}" in ten_days

    judgement = client.post(
        "/api/v1/ai/chat",
        json={
            "messages": [
                {"role": "user", "content": "should I apply to the job closing this week?"}
            ]
        },
    ).text
    assert "Read straight from the job list" not in judgement  # advice still goes to the model


def test_chat_context_carries_experience_worked_out_by_code(
    client: TestClient, db: Session, fake: FakeProvider, job_id: int
) -> None:
    enable(db)
    prefs.set_override(
        db,
        prefs.CV_TEXT,
        "Automation Engineer | Acme\nJan 2024 \u2013 Present\nBuilt things well enough.\n",
    )
    db.commit()
    _ask(client, "how many years of experience do I have?")
    system = fake.last_messages[0]["content"]
    assert (
        "YOUR EXPERIENCE" in system and "Automation Engineer | Acme: 2024-01 to present" in system
    )
    assert "Never do date or experience arithmetic yourself" in system


def test_deadline_questions_can_be_narrowed_by_an_employer_or_word(
    client: TestClient, db: Session, fake: FakeProvider
) -> None:
    from datetime import timedelta

    from job_radar.shared.utils import utcnow

    enable(db)
    soon = utcnow().replace(hour=12, minute=0, second=0, microsecond=0) + timedelta(days=1)
    a = make_job(db, make_employer(db, "equity"), "1", "Java Analyst", expires_at=soon)
    b = make_job(db, make_employer(db, "kcb"), "2", "Java Clerk", expires_at=soon)
    db.commit()
    fake.last_messages = []
    body = {
        "messages": [{"role": "user", "content": "Which Equity jobs close in the next 3 days?"}]
    }
    text = client.post("/api/v1/ai/chat", json=body).text
    assert (
        f"#{a.id} Java Analyst" in text and f"#{b.id}" not in text and "mentioning equity" in text
    )
    body = {"messages": [{"role": "user", "content": "Which Zzyx jobs close in the next 3 days?"}]}
    both = client.post("/api/v1/ai/chat", json=body).text
    assert f"#{a.id}" in both and f"#{b.id}" in both  # an unknown word does not hide everything
    assert not fake.last_messages


def test_deadline_lists_put_your_role_first_and_list_the_rest_after_it(
    client: TestClient, db: Session, fake: FakeProvider
) -> None:
    from datetime import timedelta

    from job_radar.shared.utils import utcnow

    enable(db)
    soon = utcnow().replace(hour=12, minute=0, second=0, microsecond=0) + timedelta(days=1)
    employer = make_employer(db, "mixed")
    mine = make_job(db, employer, "1", "Java Backend Developer", expires_at=soon)
    other = make_job(db, employer, "2", "Delivery Driver", expires_at=soon)
    db.commit()

    def ask(text: str) -> str:
        body = {"messages": [{"role": "user", "content": text}]}
        answer: str = client.post("/api/v1/ai/chat", json=body).text
        return answer

    default = ask("Which jobs close in the next 3 days?")
    assert f"#{mine.id}" in default and f"#{other.id}" in default  # nothing is hidden
    assert default.index(f"#{mine.id}") < default.index(f"#{other.id}")  # your role first
    assert "not matching your role keywords (1):" in default
    everything = ask("Which jobs close in the next 3 days? Show all jobs.")
    assert f"#{mine.id}" in everything and f"#{other.id}" in everything
    assert "not matching your role keywords" not in everything  # one merged list
    named = ask("Which Mixed jobs close in the next 3 days?")  # naming an employer shows them all
    assert f"#{other.id}" in named

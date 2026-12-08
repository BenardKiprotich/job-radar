"""Chat retrieval over advert text: chunking, ranking, provenance, caching and fallbacks."""

from collections.abc import Sequence

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from job_radar.modules.ai import evidence
from job_radar.modules.ai.evidence import ChunkSource, advert_chunks, retrieve
from job_radar.modules.ai.provider import AiUnavailableError
from job_radar.modules.ai.router import get_provider
from job_radar.shared import preferences as prefs
from tests.factories import make_employer, make_job
from tests.modules.ai.fakes import FakeProvider

KAFKA = "Design Kafka event pipelines for payment events and keep consumers idempotent and fast."
PLAIN = "Provide friendly front desk support to visitors and answer the telephone politely."
PAY = "Integrate payment gateways and mobile money APIs for the bank's customers and merchants."


class TopicProvider(FakeProvider):
    """Vectors by topic, so ranking is predictable. Records every text it embeds."""

    def __init__(self) -> None:
        super().__init__()
        self.embedded: list[str] = []

    def embed(self, texts: Sequence[str]) -> list[list[float]]:
        if self.down:
            raise AiUnavailableError("Ollama is not reachable")
        self.embedded += list(texts)
        out = []
        for t in texts:
            low = t.lower()
            out.append([1.0 if "kafka" in low else 0.0, 1.0 if "payment" in low else 0.0, 0.1])
        return out


@pytest.fixture
def topic(client: TestClient) -> TopicProvider:
    provider = TopicProvider()
    client.app.dependency_overrides[get_provider] = lambda: provider  # type: ignore[attr-defined]
    return provider


def _enable(db: Session) -> None:
    prefs.set_override(db, prefs.AI_ENABLED, True)
    db.commit()


def test_advert_chunks_merge_short_lines_drop_tiny_ones_and_cap() -> None:
    text = (
        "Duties\n\n- Build payment services for the bank\n- Review code with the team daily\nHi\n"
    )
    chunks = advert_chunks(text)
    assert chunks == [
        "Duties Build payment services for the bank Review code with the team daily Hi"
    ]
    assert advert_chunks("Hi\n\nOk") == []  # nothing long enough to be worth embedding
    long = "\n".join(
        f"Responsibility number {i} that is long enough to stand alone." * 4 for i in range(80)
    )
    assert len(advert_chunks(long)) == evidence.MAX_CHUNKS_PER_JOB
    assert advert_chunks("") == []


def test_retrieve_ranks_by_meaning_and_keeps_provenance(db: Session) -> None:
    provider = TopicProvider()
    sources = [
        ChunkSource(1, "Front Desk", "Acme", PLAIN),
        ChunkSource(2, "Streaming Engineer", "Globex", f"{PLAIN}\n{KAFKA}"),
        ChunkSource(3, "Payments Dev", "Initech", PAY),
    ]
    found = retrieve(db, provider, "kafka events", sources, top_k=5, per_job=3, min_similarity=0.3)
    assert [(c.job_id, c.title, c.employer) for c in found] == [(2, "Streaming Engineer", "Globex")]
    assert "Kafka" in found[0].text and found[0].similarity > 0.6


def test_retrieve_empty_results_and_limits(db: Session) -> None:
    provider = TopicProvider()
    sources = [ChunkSource(1, "Front Desk", "Acme", PLAIN)]
    assert retrieve(db, provider, "kafka", sources, top_k=5, per_job=3, min_similarity=0.3) == []
    assert retrieve(db, provider, "kafka", [], top_k=5, per_job=3, min_similarity=0.3) == []
    assert retrieve(db, provider, "  ", sources, top_k=5, per_job=3, min_similarity=0.3) == []
    many = [ChunkSource(i, f"Job {i}", "Acme", PAY) for i in range(1, 6)]
    capped = retrieve(db, provider, "payment", many, top_k=3, per_job=1, min_similarity=0.3)
    assert len(capped) == 3 and len({c.job_id for c in capped}) == 3


def test_unchanged_adverts_are_embedded_once(db: Session) -> None:
    provider = TopicProvider()
    sources = [ChunkSource(1, "Payments Dev", "Initech", PAY)]
    retrieve(db, provider, "payment", sources, top_k=5, per_job=3, min_similarity=0.3)
    first = len(provider.embedded)  # one chunk + the question
    retrieve(db, provider, "payment apis", sources, top_k=5, per_job=3, min_similarity=0.3)
    assert len(provider.embedded) == first + 1  # only the new question was embedded
    assert sum(PAY in t for t in provider.embedded) == 1


def test_retrieve_fails_cleanly_when_the_embedding_model_is_down(db: Session) -> None:
    provider = TopicProvider()
    provider.down = True
    with pytest.raises(AiUnavailableError):
        retrieve(
            db,
            provider,
            "kafka",
            [ChunkSource(1, "A", "B", KAFKA)],
            top_k=5,
            per_job=3,
            min_similarity=0.3,
        )


def _chat(client: TestClient, text: str, job_id: int | None = None) -> str:
    body: dict[str, object] = {"messages": [{"role": "user", "content": text}]}
    if job_id is not None:
        body["job_id"] = job_id
    response = client.post("/api/v1/ai/chat", json=body)
    assert response.status_code == 200
    body_text: str = response.text
    return body_text


def test_which_jobs_mention_a_word_is_answered_by_code_from_the_database(
    client: TestClient, db: Session, topic: TopicProvider, no_age_limit: None
) -> None:
    _enable(db)
    employer = make_employer(db)
    streaming = make_job(db, employer, "1", "Streaming Engineer", description_text=KAFKA)
    make_job(db, employer, "2", "Receptionist", description_text=PLAIN)
    db.commit()
    topic.last_messages = []
    text = _chat(client, "Which open jobs mention Kafka?")
    assert f"#{streaming.id} Streaming Engineer | Acme | no deadline listed" in text
    assert "Receptionist" not in text and "1 open jobs mention kafka" in text
    assert not topic.last_messages and topic.embedded == []  # no model was called


def test_keyword_search_matches_whole_words_and_employer_names(
    client: TestClient, db: Session, topic: TopicProvider, no_age_limit: None
) -> None:
    _enable(db)
    postbank = make_employer(db, "postbank")
    make_job(
        db, postbank, "1", "Officer", description_text="Handle incapable devices and scpa units."
    )
    db.commit()
    assert "mention" not in _chat(client, "Which open jobs mention CPA?")  # inside other words only
    assert "#" in _chat(
        client, "Which open jobs are at Postbank?"
    )  # the employer name is searchable


def test_several_words_prefer_jobs_with_all_of_them_and_say_what_was_left_out(
    client: TestClient, db: Session, topic: TopicProvider, no_age_limit: None
) -> None:
    _enable(db)
    employer = make_employer(db)
    both = make_job(
        db, employer, "1", "Platform Engineer", description_text="Kafka and payment systems."
    )
    one = make_job(
        db, employer, "2", "Support Agent", description_text="Handle payment queries politely."
    )
    make_job(db, employer, "3", "Cleaner", description_text=PLAIN)
    db.commit()
    text = _chat(client, "Which open jobs mention kafka, payment or cobol?")
    assert f"#{both.id}" in text and f"#{one.id}" not in text
    assert "mention all of kafka, payment, cobol" in text and "matches: kafka, payment" in text
    assert "1 more jobs mention only some of these words." in text
    assert "No open advert contains: cobol." in text
    # with no job holding all the words, the jobs holding some are listed, best first
    some = _chat(client, "Which open jobs mention kafka or telephone?")
    assert "mention kafka, telephone" in some and f"#{both.id}" in some


def test_long_lists_are_capped_with_a_count(
    client: TestClient, db: Session, topic: TopicProvider, no_age_limit: None
) -> None:
    _enable(db)
    employer = make_employer(db)
    for i in range(30):
        make_job(
            db, employer, str(i), f"Payments Dev {i}", description_text="Payment gateway work."
        )
    for i in range(70):  # a word in most adverts is ignored, so most jobs must not contain it
        make_job(db, employer, f"x{i}", f"Cleaner {i}", description_text=PLAIN)
    db.commit()
    text = _chat(client, "Which jobs mention payment?")
    assert "30 open jobs mention payment" in text and "...and 5 more" in text


def test_judgement_job_less_and_focus_questions_still_go_to_the_model(
    client: TestClient, db: Session, topic: TopicProvider, no_age_limit: None
) -> None:
    _enable(db)
    job = make_job(db, make_employer(db), "1", "Streaming Engineer", description_text=KAFKA)
    db.commit()
    for question, focus in [
        ("Should I apply to jobs that mention Kafka?", None),  # advice
        ("What is Kafka?", None),  # not about jobs
        ("Which jobs mention Kafka?", job.id),  # about one job
    ]:
        topic.last_messages = []
        assert _chat(client, question, focus) == "Hello there"
        assert topic.last_messages, question


def test_a_word_no_advert_contains_is_left_to_the_model_with_the_search_result(
    client: TestClient, db: Session, topic: TopicProvider, no_age_limit: None
) -> None:
    _enable(db)
    make_job(db, make_employer(db), "1", "Receptionist", description_text=PLAIN)
    db.commit()
    assert _chat(client, "Do any open jobs require COBOL?") == "Hello there"
    system = topic.last_messages[0]["content"]
    assert '"cobol": no open job advert contains it' in system
    assert "EVIDENCE (advert" not in system  # there is no global semantic retrieval any more


def test_focus_job_shows_relevant_parts_and_the_closest_cv_line(
    client: TestClient, db: Session, topic: TopicProvider, no_age_limit: None
) -> None:
    _enable(db)
    prefs.set_override(db, prefs.CV_TEXT, "Built Kafka payment pipelines for a bank in Nairobi.")
    db.commit()
    filler = "\n".join(
        f"General duty number {i} for the department and the wider team." for i in range(40)
    )
    job = make_job(
        db, make_employer(db), "1", "Java Developer", description_text=f"{filler}\n{KAFKA}"
    )
    db.commit()
    client.post(f"/api/v1/ai/jobs/{job.id}/analyse")
    body = {
        "job_id": job.id,
        "messages": [{"role": "user", "content": "What does this say about Kafka?"}],
    }
    assert client.post("/api/v1/ai/chat", json=body).status_code == 200
    system = topic.last_messages[0]["content"]
    assert (
        "RELEVANT PARTS OF THE ADVERT:\n" in system and "idempotent" in system
    )  # past the 900-char head
    assert "closest CV line" in system and "Kafka payment pipelines" in system


def test_chat_falls_back_to_the_old_context_when_embeddings_are_down(
    client: TestClient, db: Session, topic: TopicProvider, no_age_limit: None
) -> None:
    _enable(db)
    job = make_job(db, make_employer(db), "1", "Streaming Engineer", description_text=KAFKA)
    db.commit()
    topic.down = False
    original = topic.embed

    def broken(texts: Sequence[str]) -> list[list[float]]:
        raise AiUnavailableError("embedding model is not installed")

    topic.embed = broken  # type: ignore[method-assign]
    body = {
        "job_id": job.id,
        "messages": [{"role": "user", "content": "What does Kafka work involve?"}],
    }
    response = client.post("/api/v1/ai/chat", json=body)
    topic.embed = original  # type: ignore[method-assign]
    assert response.status_code == 200 and response.text == "Hello there"
    system = topic.last_messages[0]["content"]
    assert KAFKA in system and "RELEVANT PARTS OF THE ADVERT:\n" not in system


def test_deterministic_answers_never_reach_retrieval(
    client: TestClient, db: Session, topic: TopicProvider, no_age_limit: None
) -> None:
    _enable(db)
    make_job(db, make_employer(db), "1", "Streaming Engineer", description_text=KAFKA)
    db.commit()
    body = {"messages": [{"role": "user", "content": "How many jobs have I applied for?"}]}
    text = client.post("/api/v1/ai/chat", json=body).text
    assert "Applied:" in text and topic.embedded == []


def test_a_qualification_in_an_advert_is_a_search_but_do_i_qualify_is_advice(
    client: TestClient, db: Session, topic: TopicProvider, no_age_limit: None
) -> None:
    _enable(db)
    employer = make_employer(db)
    job = make_job(db, employer, "1", "Accountant", description_text="CPA qualification required.")
    for i in range(12):
        make_job(db, employer, f"p{i}", f"Cleaner {i}", description_text=PLAIN)
    db.commit()
    topic.last_messages = []
    assert f"#{job.id} Accountant" in _chat(client, "Which jobs require a CPA qualification?")
    assert not topic.last_messages
    assert _chat(client, "Do I qualify for jobs that require CPA?") == "Hello there"
    assert topic.last_messages

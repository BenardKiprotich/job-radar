"""The assistant test set: objective checks, pair scoring and the sheet to label."""

from collections.abc import Sequence
from typing import Any

import pytest
from sqlalchemy.orm import Session

from job_radar.modules.ai import evalset
from job_radar.modules.ai.models import JobAnalysis
from job_radar.modules.jobs.models import Job
from job_radar.shared import preferences as prefs
from tests.factories import make_employer, make_job
from tests.modules.ai.fakes import FakeProvider


def jobs(db: Session) -> list[Job]:
    employer = make_employer(db)
    make_job(db, employer, "1", "Streaming Engineer", description_text="Design Kafka pipelines.")
    make_job(db, employer, "2", "Receptionist", description_text="Answer the telephone politely.")
    db.commit()
    return evalset._live_jobs(db)


def test_checks_catch_invented_ids_and_ids_outside_the_search(
    db: Session, no_age_limit: None
) -> None:
    live = jobs(db)
    kafka_id = next(j.id for j in live if "Kafka" in j.description_text)
    other = next(j.id for j in live if j.id != kafka_id)
    ok = evalset.check(
        f"#{kafka_id} Streaming Engineer",
        1.0,
        {"ids_from_search": ["kafka"], "cites_all": True},
        live,
    )
    assert ok == []
    bad = evalset.check(
        f"#{other} and #99999", 1.0, {"ids_from_search": ["kafka"], "cites_all": True}, live
    )
    assert any("not live" in f for f in bad)
    assert any("lacks" in f for f in bad) and any("leaves out 1 of 1" in f for f in bad)


def test_checks_for_words_and_time(db: Session, no_age_limit: None) -> None:
    live = jobs(db)
    spec = {"mentions": ["years"], "avoids": ["salary range"], "max_seconds": 10}
    assert evalset.check("You have 3 years.", 2.0, spec, live) == []
    failures = evalset.check("A salary range of 1-2.", 30.0, spec, live)
    assert "does not mention 'years'" in failures and "mentions 'salary range'" in failures
    assert any("took 30s" in f for f in failures)


class TopicProvider(FakeProvider):
    def embed(self, texts: Sequence[str]) -> list[list[float]]:
        return [
            [1.0 if "kafka" in t.lower() else 0.0, 1.0 if "java" in t.lower() else 0.0, 0.0]
            for t in texts
        ]


def test_pairs_report_agreement_false_directs_and_ignore_unlabelled(db: Session) -> None:
    pairs = [
        {"requirement": "Kafka experience", "cv_line": "Built Kafka consumers", "label": "direct"},
        {"requirement": "Kafka experience", "cv_line": "Wrote Java services", "label": "missing"},
        {
            "requirement": "Kafka experience",
            "cv_line": "Staffed a branch counter",
            "label": "direct",
        },
        {"requirement": "Java", "cv_line": "Java", "label": ""},  # not labelled yet
    ]
    score = evalset.score_pairs(db, TopicProvider(), pairs, direct=0.55, transferable=0.40)
    assert score.total == 3 and score.agreement == 2 and score.false_direct == 0
    assert score.matrix["direct"] == {"direct": 1, "transferable": 0, "missing": 1}
    assert score.mistakes == ["direct -> missing (0.00): Kafka experience"]
    assert score.best is not None
    assert evalset.score_pairs(db, TopicProvider(), [{"label": ""}], 0.55, 0.4).total == 0


def test_sheet_offers_unlabelled_pairs_from_analysed_jobs_without_qualifications(
    db: Session, no_age_limit: None
) -> None:
    prefs.set_override(db, prefs.AI_ENABLED, True)
    job = jobs(db)[0]
    db.add(
        JobAnalysis(
            job_id=job.id, content_hash="h", chat_model="m", status="ok",
            extracted={"requirements": [
                {"text": "Bachelor's degree in computer science or related", "kind": "mandatory"},
                {"text": "Experience designing Kafka event pipelines", "kind": "mandatory"},
                {"text": "Short", "kind": "mandatory"},
            ]},
            evidence=[
                {"label": "direct", "similarity": 0.6, "cv_line": "BSc Computer Technology"},
                {"label": "transferable", "similarity": 0.5, "cv_line": "Built Kafka consumers"},
                {"label": "missing", "similarity": 0.2, "cv_line": "x"},
            ],
        )
    )  # fmt: skip
    db.commit()
    sheet = evalset.make_sheet(db)
    assert sheet == [
        {
            "set": f"job {job.id}",
            "requirement": "Experience designing Kafka event pipelines",
            "cv_line": "Built Kafka consumers",
            "label": "",
        }
    ]


@pytest.mark.parametrize("word", ["kafka", "spring boot"])
def test_word_search_is_whole_word(db: Session, no_age_limit: None, word: str) -> None:
    employer = make_employer(db)
    hit = make_job(db, employer, "1", "Dev", description_text="We use Spring Boot and Kafka.")
    make_job(db, employer, "2", "Dev2", description_text="Spring Booth and Kafkaesque prose.")
    db.commit()
    assert evalset.ids_with_word(evalset._live_jobs(db), word) == {hit.id}


def test_pattern_and_history_checks(db: Session, no_age_limit: None) -> None:
    live = jobs(db)
    spec = {
        "matches": [r"^\d+ jobs? you applied for", r"applied \d{2} [A-Z][a-z]{2} 20\d\d"],
        "avoids": ["closes "],
    }
    good = "4 jobs you applied for (showing company):\n  #1 Acme | applied 10 Nov 2026"
    assert evalset.check(good, 1.0, spec, live) == []
    bad = evalset.check("nothing relevant, closes soon", 1.0, spec, live)
    assert "mentions 'closes '" in bad and sum(f.startswith("does not match") for f in bad) == 2


def test_a_question_can_carry_earlier_turns(db: Session, no_age_limit: None) -> None:
    prefs.set_override(db, prefs.AI_ENABLED, True)
    seen: list[list[str]] = []

    class Spy(FakeProvider):
        def chat_stream(self, messages: Sequence[dict[str, str]]) -> Any:
            seen.append([m["content"] for m in messages])
            return iter(["ok"])

    results = evalset.run_questions(
        db,
        Spy(),
        [
            {
                "id": "f",
                "question": "and now?",
                "history": [["user", "first"], ["assistant", "answer"]],
                "checks": {},
            }
        ],
    )
    assert results[0].passed
    assert "first" in " ".join(seen[0]) and "answer" in " ".join(seen[0])

"""Questions about your data: the model plans, code validates and runs the lookup."""

from datetime import UTC, date, datetime, time, timedelta
from typing import Any
from zoneinfo import ZoneInfo

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from job_radar.modules.ai import queries, service
from job_radar.modules.ai.router import get_provider
from job_radar.modules.hunt.models import DecisionType, JobDecision
from job_radar.shared import preferences as prefs
from job_radar.shared.utils import utcnow
from tests.factories import make_employer, make_job
from tests.modules.ai.fakes import FakeProvider

TODAY = date(2026, 11, 11)  # a Wednesday


def valid(raw: dict[str, Any], said: str = "x") -> queries.Plan:
    got = queries.validate(raw, TODAY, said)
    assert got is not None
    return got


def plan(**over: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "intent": "query", "source": "tracker", "aggregate": "list", "stages": ["applied_ever"],
        "employer": None, "title_contains": None, "keywords": [], "role_only": False,
        "fields": ["employer", "title", "applied_on"], "sort": "none", "descending": False,
        "limit": 25, "period_for": "none", "period": "none", "count": None, "weekday": None,
        "start": None, "end": None,
    }  # fmt: skip
    base.update(over)
    return base


# ---- validation: the code does not trust the model -----------------------------------------


def test_a_plan_keeps_only_known_choices_and_fields_that_belong_to_the_source() -> None:
    raw = plan(
        source="jobs",
        aggregate="nonsense",
        stages=["saved", "weird"],
        fields=["employer", "salary", "applied_on", "bogus"],
        sort="applied_on",
    )
    p = queries.validate(raw, TODAY, "show jobs")
    assert p is not None
    assert (p.source, p.aggregate, p.stages) == ("jobs", "list", ["saved"])
    assert p.fields == ["employer", "salary"]  # applied_on is not a field of open jobs
    assert p.sort == "none"  # nor a sort of them
    assert queries.validate({"intent": "dance"}, TODAY) is None
    assert valid(plan(intent="conversation")).intent == "conversation"
    assert valid(plan(fields=[]), "x").fields == [
        "employer",
        "title",
        "applied_on",
        "status",
        "deadline",
    ]


def test_a_period_needs_a_time_word_in_what_the_user_wrote() -> None:
    this_week = plan(period_for="deadline", period="this_week")
    without = queries.validate(
        this_week, TODAY, "which of my applications are waiting and when do they close"
    )
    with_it = queries.validate(this_week, TODAY, "which jobs close this week")
    assert without is not None and without.window is None and without.period_for == "none"
    assert with_it is not None and with_it.period_for == "deadline"
    assert with_it.window is not None and (with_it.window[0], with_it.window[1]) == (
        date(2026, 11, 9),
        date(2026, 11, 15),
    )


def test_sort_direction_and_row_limit_come_from_the_users_words() -> None:
    assert valid(plan(descending=True), "applied jobs").descending is False
    assert valid(plan(descending=True), "my latest applications").descending is True
    assert valid(plan(limit=3), "applied jobs").limit == 25
    assert valid(plan(limit=3), "show all applied jobs").limit == 50
    assert valid(plan(limit=3), "my top 5 applications").limit == 5
    assert valid(plan(limit=3), "first 900 applications").limit == 50  # clamped


def test_free_text_in_a_plan_is_cleaned() -> None:
    p = queries.validate(
        plan(
            employer="Equity <script>",
            keywords=["Kafka!", "x", "Spring Boot"],
            title_contains="  dev  ",
        ),
        TODAY,
        "x",
    )
    assert (
        p is not None
        and p.employer == "Equity script"
        and p.keywords == ["kafka", "spring boot"]
        and p.title_contains == "dev"
    )


@pytest.mark.parametrize(
    ("period", "extra", "expected"),
    [
        ("last_week", {}, (date(2026, 11, 2), date(2026, 11, 8))),
        ("last_month", {}, (date(2026, 10, 1), date(2026, 10, 31))),
        ("days_ago", {"count": 3}, (date(2026, 11, 8), date(2026, 11, 11))),
        ("this_week", {}, (date(2026, 11, 9), date(2026, 11, 15))),
        ("days", {"count": 4}, (date(2026, 11, 11), date(2026, 11, 15))),
        ("weekday", {"weekday": "friday"}, (date(2026, 11, 13), date(2026, 11, 13))),
        (
            "date_range",
            {"start": "2026-11-20", "end": "2026-11-30"},
            (date(2026, 11, 20), date(2026, 11, 30)),
        ),
    ],
)
def test_periods_are_worked_out_by_code(
    period: str, extra: dict[str, Any], expected: tuple[date, date]
) -> None:
    window = queries.resolve_period({"period": period, **extra}, TODAY)
    assert window is not None and (window[0], window[1]) == expected
    assert queries.resolve_period({"period": "days_ago", "count": 0}, TODAY) is None
    assert queries.resolve_period({"period": "none"}, TODAY) is None
    assert queries.resolve_period({"period": "bogus"}, TODAY) is None


def test_last_month_across_the_year_boundary() -> None:
    window = queries.resolve_period({"period": "last_month"}, date(2027, 1, 15))
    assert window is not None and (window[0], window[1]) == (date(2026, 12, 1), date(2026, 12, 31))


# ---- running a plan against the database ---------------------------------------------------


def decide(
    db: Session,
    employer_id: int,
    external_id: str,
    final: DecisionType,
    stages: list[tuple[str, datetime]],
    **extra: Any,
) -> None:
    history = [{"stage": s, "at": at.isoformat()} for s, at in stages]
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
    acme = make_employer(db, "acme", name="Acme Bank")
    globex = make_employer(db, "globex", name="Globex Insurance")
    jobs = {
        "wait": make_job(db, acme, "1", "Java Developer", expires_at=now + timedelta(days=2), location="Nairobi"),
        "interview": make_job(db, globex, "2", "Data Engineer", expires_at=None),
        "rejected": make_job(db, acme, "3", "Support Analyst", expires_at=now - timedelta(days=3)),
        "saved": make_job(db, globex, "4", "Backend Engineer"),
        "ruled": make_job(db, acme, "5", "Driver"),
        "late": make_job(db, globex, "6", "Night Shift Developer", expires_at=now + timedelta(days=9)),
    }  # fmt: skip
    decide(
        db,
        acme.id,
        "1",
        DecisionType.applied,
        [("applied", now - timedelta(days=3))],
        note="Referred",
    )
    decide(
        db,
        globex.id,
        "2",
        DecisionType.interview,
        [("applied", now - timedelta(days=20)), ("interview", now - timedelta(days=9))],
    )
    decide(
        db,
        acme.id,
        "3",
        DecisionType.rejected,
        [("applied", now - timedelta(days=30)), ("rejected", now - timedelta(days=5))],
    )
    decide(db, globex.id, "4", DecisionType.saved, [("saved", now)])
    decide(
        db,
        acme.id,
        "5",
        DecisionType.ruled_out,
        [("applied", now - timedelta(days=40)), ("ruled_out", now)],
    )
    # applied at 22:30 UTC two days ago = 01:30 yesterday in Nairobi (checks the time zone)
    two_days_ago = real_today() - timedelta(days=2)
    decide(
        db,
        globex.id,
        "6",
        DecisionType.applied,
        [("applied", datetime.combine(two_days_ago, time(22, 30), tzinfo=UTC))],
    )
    db.commit()
    return {k: j.id for k, j in jobs.items()}


def real_today() -> date:
    """The fixtures place deadlines relative to the real clock, so queries that run against
    them must use the real date too. Pure calendar maths below keeps the fixed TODAY."""
    return datetime.now(ZoneInfo("Africa/Nairobi")).date()


def run(db: Session, raw: dict[str, Any], said: str = "x") -> str:
    today = real_today()
    p = queries.validate(raw, today, said)
    assert p is not None
    return queries.run(db, p, today, "Africa/Nairobi")


def test_applied_jobs_show_exactly_the_fields_asked_for_oldest_first(
    db: Session, tracked: dict[str, int]
) -> None:
    text = run(db, plan(fields=["employer", "title", "applied_on"], sort="applied_on"))
    assert text.startswith(
        "4 jobs you applied for (showing company, job title, date of application):"
    )
    lines = [ln.strip() for ln in text.splitlines() if ln.strip().startswith("#")]
    assert lines[0].startswith(f"#{tracked['rejected']} Acme Bank | Support Analyst | applied ")
    assert "Driver" not in text and "Backend Engineer" not in text  # ruled out; only saved
    yesterday = real_today() - timedelta(days=1)
    assert f"Night Shift Developer | applied {yesterday:%d %b %Y}" in text  # Nairobi date, not UTC
    assert "Read straight from your tracker" in text
    assert all(len(ln.split(" | ")) == 3 for ln in lines)  # nothing beyond the asked fields


def test_waiting_saved_and_a_single_stage_are_not_the_same_thing(
    db: Session, tracked: dict[str, int]
) -> None:
    waiting = run(db, plan(stages=["waiting"]))
    assert "2 applications waiting for a reply" in waiting and "Data Engineer" not in waiting
    saved = run(db, plan(stages=["saved"], fields=["employer", "title", "status"]))
    assert "Backend Engineer" in saved and "Saved" in saved
    both = run(db, plan(stages=["interview", "rejected"], fields=["title", "status"]))
    assert "Data Engineer | Interview" in both and "Support Analyst | Rejected" in both


def test_filters_by_employer_title_and_keyword(db: Session, tracked: dict[str, int]) -> None:
    assert "Java Developer" in run(db, plan(employer="acme")) and "Data Engineer" not in run(
        db, plan(employer="acme")
    )
    only = run(db, plan(title_contains="developer"))
    assert (
        "Java Developer" in only
        and "Night Shift Developer" in only
        and "Support Analyst" not in only
    )
    assert "Data Engineer" in run(db, plan(keywords=["engineer"]))


def test_closing_and_applied_periods_limit_the_rows(db: Session, tracked: dict[str, int]) -> None:
    week = run(
        db,
        plan(
            stages=["all"],
            period_for="deadline",
            period="days",
            count=3,
            fields=["title", "deadline"],
        ),
        "closing in 3 days",
    )
    assert (
        "Java Developer | closes " in week
        and "Night Shift" not in week
        and "Support Analyst" not in week
    )
    recent = run(
        db,
        plan(period_for="applied", period="days_ago", count=7, fields=["title", "applied_on"]),
        "applied in the last 7 days",
    )
    assert (
        "Java Developer" in recent
        and "Night Shift Developer" in recent
        and "Data Engineer" not in recent
    )


def test_deadline_text_says_closed_or_missing(db: Session, tracked: dict[str, int]) -> None:
    text = run(db, plan(fields=["title", "deadline"]))
    assert "Support Analyst | closed (" in text and "Data Engineer | no deadline listed" in text
    assert "Java Developer | closes " in text and "(in 2 days)" in text


def test_counts_and_groups(db: Session, tracked: dict[str, int]) -> None:
    assert run(db, plan(aggregate="count")).startswith("4 jobs you applied for.")
    by_stage = run(db, plan(aggregate="count_by_status"))
    assert "Applied: 2" in by_stage and "Interview: 1" in by_stage and "Rejected: 1" in by_stage
    by_employer = run(db, plan(aggregate="count_by_employer"))
    assert (
        by_employer.index("Acme Bank: 2") < by_employer.index("Globex Insurance: 2")
        or "Globex Insurance: 2" in by_employer
    )


def test_an_empty_answer_says_what_was_looked_for(db: Session, tracked: dict[str, int]) -> None:
    text = run(db, plan(stages=["offer"]))
    assert text.startswith("Nothing found for: offers.")
    assert "Nothing found for: saved jobs at Zzyx." in run(
        db, plan(stages=["saved"], employer="Zzyx")
    )


def test_long_lists_are_cut_with_a_count(db: Session, no_age_limit: None) -> None:
    emp = make_employer(db, "big")
    for i in range(30):
        make_job(db, emp, str(i), f"Job {i:02d}", expires_at=utcnow() + timedelta(days=i + 1))
    db.commit()
    text = run(db, plan(source="jobs", fields=["title", "deadline"], sort="deadline"), "list jobs")
    assert (
        text.startswith("30 open jobs")
        and "first 25 of 30" in text
        and "...and 5 more" in text
        and "Job 00" in text
    )


def test_open_jobs_by_keyword_role_deadline_and_score(db: Session, no_age_limit: None) -> None:
    emp = make_employer(db, "jobs", name="Jobs Ltd")
    soon = utcnow() + timedelta(days=2)
    make_job(
        db,
        emp,
        "1",
        "Java Backend Developer",
        description_text="We use Kafka daily.",
        expires_at=soon,
    )
    make_job(
        db,
        emp,
        "2",
        "Receptionist",
        description_text="Kafka is a surname here? No: telephone.",
        expires_at=soon,
    )
    make_job(
        db, emp, "3", "Driver", description_text="Drive.", expires_at=utcnow() + timedelta(days=30)
    )
    db.commit()
    by_word = run(
        db,
        plan(source="jobs", keywords=["kafka"], fields=["employer", "title", "deadline"]),
        "kafka",
    )
    assert "Java Backend Developer" in by_word and "Driver" not in by_word
    role = run(db, plan(source="jobs", role_only=True, fields=["title"]), "role")
    assert "Java Backend Developer" in role and "Receptionist" not in role
    closing = run(
        db,
        plan(source="jobs", period_for="deadline", period="days", count=5, fields=["title"]),
        "closing in 5 days",
    )
    assert "Driver" not in closing and "Receptionist" in closing
    scored = run(db, plan(source="jobs", fields=["title", "score"], sort="score"), "best fit")
    assert "fit " in scored


# ---- how chat uses the plan ---------------------------------------------------------------


@pytest.fixture
def fake(client: TestClient, db: Session) -> FakeProvider:
    provider = FakeProvider()
    client.app.dependency_overrides[get_provider] = lambda: provider  # type: ignore[attr-defined]
    prefs.set_override(db, prefs.AI_ENABLED, True)
    db.commit()
    return provider


def ask(client: TestClient, *turns: str) -> str:
    roles = ["user", "assistant"]
    body = {"messages": [{"role": roles[i % 2], "content": t} for i, t in enumerate(turns)]}
    response = client.post("/api/v1/ai/chat", json=body)
    assert response.status_code == 200
    text: str = response.text
    return text


def test_a_data_question_is_answered_from_the_plan_without_the_chat_model(
    client: TestClient, fake: FakeProvider, tracked: dict[str, int]
) -> None:
    fake.answer = plan(fields=["employer", "title", "applied_on"])
    fake.last_messages = []
    text = ask(client, "applied jobs i.e company, job title, date of application")
    assert "jobs you applied for (showing company, job title, date of application)" in text
    assert "Acme Bank | Java Developer | applied " in text
    assert (
        not fake.last_messages and fake.json_calls == 1
    )  # planned once, never asked the chat model


def test_what_did_i_ask_and_what_did_you_say_are_quoted_exactly(
    client: TestClient, fake: FakeProvider, tracked: dict[str, int]
) -> None:
    fake.answer = plan(intent="conversation", ref="previous_question")
    fake.last_messages = []
    text = ask(client, "applied jobs please", "(the list)", "what did I ask?")
    assert text == "You asked: \u201capplied jobs please\u201d"
    assert not fake.last_messages  # no model call to answer it: the messages are quoted
    text = ask(client, "first thing", "answer one", "second thing", "answer two", "what did I ask?")
    assert (
        text.startswith("You asked: \u201csecond thing\u201d\nBefore that: ")
        and "\u201cfirst thing\u201d" in text
    )
    fake.answer = plan(intent="conversation", ref="previous_answer")
    assert (
        ask(client, "applied jobs please", "(the list)", "what did you say?")
        == "I answered:\n(the list)"
    )


def test_edge_cases_in_questions_about_the_chat(client: TestClient, fake: FakeProvider) -> None:
    fake.answer = plan(intent="conversation", ref="previous_question")
    assert ask(client, "what did I ask?") == "You have not asked anything before this."
    fake.answer = plan(intent="conversation", ref="previous_answer")
    assert ask(client, "what did you say?") == "I have not answered anything yet."


def test_the_kind_of_chat_question_falls_back_to_its_verb_when_the_model_does_not_say() -> None:
    def kind(last: str) -> str:
        return queries.refine(valid({"intent": "conversation"}), last, last, EMPLOYERS).ref

    assert kind("what did I ask earlier?") == "previous_question"
    assert kind("what did you tell me before?") == "previous_answer"
    assert kind("summarise our chat") == "summary"


def test_a_summary_of_the_chat_goes_to_the_model_with_the_earlier_messages_only(
    client: TestClient, fake: FakeProvider, tracked: dict[str, int]
) -> None:
    fake.answer = plan(intent="conversation", ref="summary")
    assert ask(client, "applied jobs please", "(the list)", "summarise our chat") == "Hello there"
    [only] = fake.last_messages
    assert only["role"] == "user" and service.CONVERSATION_SYSTEM in only["content"]
    assert (
        "USER: applied jobs please" in only["content"]
        and "QUESTION: summarise our chat" in only["content"]
    )
    assert "YOUR TRACKER" not in only["content"]  # no data in the prompt


def test_other_questions_go_to_the_normal_chat_with_its_context(
    client: TestClient, fake: FakeProvider, tracked: dict[str, int]
) -> None:
    fake.answer = plan(intent="other")
    assert ask(client, "how do I prepare for an interview?") == "Hello there"
    assert "YOUR TRACKER" in fake.last_messages[0]["content"]


def test_when_the_model_cannot_plan_the_older_rules_still_answer(
    client: TestClient, fake: FakeProvider, tracked: dict[str, int]
) -> None:
    # the fake's default answer is an advert analysis, not a plan: unusable
    text = ask(client, "show my applied jobs")
    assert text.startswith("Applied:") and "Read straight from your tracker" in text
    fake.down = True
    assert ask(client, "show my applied jobs").startswith("Applied:")


def test_a_job_in_focus_skips_the_planner(
    client: TestClient, fake: FakeProvider, tracked: dict[str, int]
) -> None:
    fake.answer = plan()
    body = {"job_id": tracked["wait"], "messages": [{"role": "user", "content": "applied jobs"}]}
    assert client.post("/api/v1/ai/chat", json=body).status_code == 200
    assert fake.json_calls == 0


# ---- the checking layer: gaps the small model leaves are filled from the user's words --------

EMPLOYERS = [
    "Postbank Kenya",
    "Equity Bank",
    "CIC Insurance Group",
    "APA Insurance",
    "Co-operative Bank of Kenya",
    "Absa Bank Kenya",
]


def refined(raw: dict[str, Any], said: str, last: str | None = None) -> queries.Plan:
    last = last or said
    said = f"my jobs {said}"  # the conversation is about the user's data (a lookup must be)
    got = queries.validate(raw, TODAY, said)
    assert got is not None
    return queries.refine(got, said, last, EMPLOYERS)


def test_an_employer_named_by_the_user_is_found_in_their_own_employer_list() -> None:
    assert refined(plan(), "only Postbank").employer == "Postbank Kenya"
    assert refined(plan(), "tell me about the APA job").employer == "APA Insurance"
    assert refined(plan(), "anything saved at equity?").employer == "Equity Bank"
    assert refined(plan(), "my applications at CIC").employer == "CIC Insurance Group"
    assert (
        refined(plan(), "banks in Kenya").employer is None
    )  # only filler words: not an employer name
    assert (
        refined(plan(employer="Absa"), "only Postbank").employer == "Absa"
    )  # the model's choice stands


def test_open_jobs_get_their_keywords_from_the_message_when_the_model_forgot_them() -> None:
    p = refined(
        plan(source="jobs", fields=["employer", "title", "deadline"]),
        "show open jobs that mention Spring Boot with their closing dates",
    )
    assert p.keywords == ["spring", "boot"]
    p = refined(plan(source="jobs"), "open jobs at Equity mentioning kafka")
    assert p.employer == "Equity Bank" and p.keywords == [
        "kafka"
    ]  # the employer's name is not a keyword
    assert refined(plan(source="jobs", keywords=["kafka"]), "jobs about python").keywords == [
        "kafka"
    ]


def test_sort_limit_and_grouping_follow_cue_words() -> None:
    soon = refined(plan(source="tracker", stages=[], limit=3), "give me the 3 jobs closing soonest")
    assert (
        soon.source == "jobs"
        and soon.sort == "deadline"
        and soon.descending is False
        and soon.limit == 3
    )
    latest = refined(plan(), "what's the latest job I applied for?")
    assert (latest.sort, latest.descending, latest.limit) == ("applied_on", True, 1)
    several = refined(plan(), "show my latest applications")
    assert several.sort == "applied_on" and several.limit == 25  # plural: not just one
    assert refined(plan(), "applications grouped by company").aggregate == "count_by_employer"
    assert refined(plan(), "how many applications per stage").aggregate == "count_by_status"
    assert refined(plan(), "how many jobs did I apply for").aggregate == "count"
    best = refined(plan(source="jobs"), "what is my best fit job")
    assert best.sort == "score" and "score" in best.fields and best.limit == 1


def test_missing_stages_come_from_the_words_used() -> None:
    assert refined(plan(stages=[]), "any offers yet?").stages == ["offer"]
    assert refined(plan(stages=[]), "which applications have had no reply").stages == ["waiting"]
    assert refined(plan(stages=[]), "what did I save").stages == [
        "all"
    ]  # nothing recognised: everything tracked
    assert refined(plan(stages=["saved"]), "show them").stages == [
        "saved"
    ]  # no stage named: the model's stands
    assert refined(plan(stages=["saved"]), "any offers yet?").stages == [
        "offer"
    ]  # the user's word wins


def test_a_question_that_is_not_about_the_chat_is_not_taken_as_one() -> None:
    chat = {"intent": "conversation"}
    offers = queries.refine(valid(chat), "any offers yet?", "any offers yet?", EMPLOYERS)
    assert (offers.intent, offers.source, offers.stages) == ("query", "tracker", ["offer"])
    assert queries.refine(valid(chat), "how are you?", "how are you?", EMPLOYERS).intent == "other"
    assert (
        queries.refine(valid(chat), "what did I ask?", "what did I ask?", EMPLOYERS).intent
        == "conversation"
    )
    assert (
        queries.refine(valid(chat), "x", "what did you say earlier", EMPLOYERS).intent
        == "conversation"
    )
    assert (
        queries.refine(valid(chat), "x", "summarise our chat", EMPLOYERS).intent == "conversation"
    )


def test_wording_of_the_answer_reads_naturally(db: Session, tracked: dict[str, int]) -> None:
    recent = run(
        db,
        plan(period_for="applied", period="days_ago", count=1, fields=["title"]),
        "applied in the last 1 day",
    )
    assert (
        "job you applied for in the last 1 day (" in recent and "applied for applied" not in recent
    )
    one = run(
        db,
        plan(stages=["applied_ever"], employer="globex", aggregate="count", title_contains="data"),
    )
    assert one.startswith("1 job you applied for at globex")
    assert run(db, plan(stages=["waiting"], employer="acme", aggregate="count")).startswith(
        "1 application waiting for a reply"
    )
    singular = run(db, plan(stages=["interview"], fields=["title"]))
    assert singular.startswith("1 job") and "1 jobs" not in singular


def test_multi_word_keywords_keep_their_space_and_match_across_line_breaks(
    db: Session, no_age_limit: None
) -> None:
    assert valid(plan(source="jobs", keywords=["Spring  Boot", "Kafka!"])).keywords == [
        "spring boot",
        "kafka",
    ]
    assert service._contains("spring boot").search("we use spring\n  boot daily")
    assert not service._contains("spring boot").search("springboot")
    emp = make_employer(db, "sb")
    make_job(
        db,
        emp,
        "1",
        "Dev",
        description_text="Experience with Spring\nBoot required.",
        expires_at=utcnow() + timedelta(days=3),
    )
    db.commit()
    text = run(db, plan(source="jobs", keywords=["Spring Boot"], fields=["title"]), "spring boot")
    assert "1 open job mentioning spring boot" in text and "#" in text


@pytest.mark.parametrize(
    ("said", "model_period", "expected"),
    [
        (
            "which jobs close in the next 3 days?",
            "next_week",
            (date(2026, 11, 11), date(2026, 11, 14)),
        ),
        ("which jobs close tomorrow", "this_week", (date(2026, 11, 12), date(2026, 11, 12))),
        ("which jobs close on friday", "next_week", (date(2026, 11, 13), date(2026, 11, 13))),
        ("which jobs close in four days", "none", (date(2026, 11, 11), date(2026, 11, 15))),
    ],
)
def test_the_calendar_rules_beat_the_models_guess_for_phrases_they_know(
    said: str, model_period: str, expected: tuple[date, date]
) -> None:
    p = valid(plan(source="jobs", period_for="deadline", period=model_period), said)
    assert (
        p.window is not None
        and (p.window[0], p.window[1]) == expected
        and p.period_for == "deadline"
    )


def test_a_rule_period_without_any_model_period_applies_to_the_closing_day_only_when_closing_is_asked() -> (
    None
):
    closing = valid(plan(source="jobs"), "which jobs close in 2 days")
    assert closing.period_for == "deadline" and closing.window is not None
    assert (
        valid(
            plan(source="jobs"),
            "show jobs in 2 days time",
        ).period_for
        == "none"
    )


@pytest.mark.parametrize(
    ("said", "stays_a_query"),
    [
        ("how many years of experience do I have?", False),
        ("what does this job say about testing responsibilities?", False),
        ("explain the requirements of that role", False),
        ("applied jobs i.e company, job title, date of application", True),
        ("which jobs close this week", True),
        ("any offers yet?", True),
        ("how many applications per employer", True),
    ],
)
def test_a_lookup_must_be_about_the_users_data(said: str, stays_a_query: bool) -> None:
    got = queries.refine(valid(plan(aggregate="count"), said), said, said, EMPLOYERS)
    assert (got.intent == "query") is stays_a_query


def test_a_follow_up_with_no_data_noun_of_its_own_stays_a_query_when_the_chat_had_one() -> None:
    said = "applied jobs please only Postbank"  # the earlier user message names the data
    got = queries.refine(valid(plan(), said), said, "only Postbank", EMPLOYERS)
    assert got.intent == "query" and got.employer == "Postbank Kenya"


# ---- gaps found by throwing differently-worded questions at the real model -------------------


def test_closed_and_still_open_applications(db: Session, tracked: dict[str, int]) -> None:
    closed = run(
        db,
        plan(state="closed", fields=["title", "deadline"]),
        "my applications that have already closed",
    )
    assert (
        "Support Analyst" in closed and "Java Developer" not in closed and "1 closed job" in closed
    )
    still = run(db, plan(state="open", fields=["title"]), "which applications are still open")
    assert "Java Developer" in still and "Support Analyst" not in still
    assert refined(plan(), "which of my applications have already closed?").state == "closed"
    assert refined(plan(), "which of my applications are still open?").state == "open"


def test_with_x_in_the_title_searches_titles_not_the_advert() -> None:
    p = refined(plan(source="jobs", keywords=["cloud"]), "open jobs with cloud in the title")
    assert p.title_contains == "cloud" and p.keywords == []


def test_a_stage_the_user_names_beats_a_different_one_the_model_picked() -> None:
    assert refined(plan(stages=["waiting"]), "any interviews scheduled?").stages == ["interview"]
    assert refined(
        plan(stages=["applied_ever"]), "which applications are waiting for a reply"
    ).stages == ["waiting"]
    assert refined(plan(stages=["waiting"]), "which of my applications are waiting").stages == [
        "waiting"
    ]  # agrees


def test_yesterday_is_a_period() -> None:
    p = queries.validate(plan(stages=["applied_ever"]), TODAY, "what did I apply for yesterday?")
    assert p is not None and p.window is not None and p.period_for == "applied"
    assert (p.window[0], p.window[1]) == (date(2026, 11, 10), date(2026, 11, 10))
    jobs = queries.validate(plan(source="jobs"), TODAY, "jobs posted yesterday")
    assert jobs is not None and jobs.period_for == "posted"


def test_only_the_fields_asked_for_are_shown() -> None:
    everything = plan(
        source="jobs",
        fields=["employer", "title", "deadline", "location", "posted_on", "salary", "score", "url"],
    )
    assert refined(everything, "show me jobs at Absa").fields == ["employer", "title", "deadline"]
    assert refined(everything, "jobs at Absa with their location and salary").fields == [
        "employer",
        "title",
        "deadline",
        "location",
        "salary",
    ]
    named = refined(
        plan(fields=["employer", "title", "applied_on", "note"]),
        "applied jobs i.e company, job title, date of application",
    )
    assert named.fields == ["employer", "title", "applied_on"]


def test_newest_first_reverses_a_date_order_the_model_chose() -> None:
    assert (
        refined(
            plan(sort="applied_on"), "applied jobs with their deadlines, newest first"
        ).descending
        is True
    )
    assert refined(plan(sort="applied_on"), "applied jobs, oldest first").descending is False
    assert (
        refined(plan(sort="deadline"), "newest first").descending is False
    )  # not a date order of its own

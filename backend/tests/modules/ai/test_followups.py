"""Date windows, the Nairobi 'today', and short follow-ups that continue the previous question."""

from datetime import UTC, date, datetime, timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from job_radar.modules.ai import service
from job_radar.modules.ai.router import get_provider
from job_radar.modules.ai.schemas import ChatMessage
from job_radar.shared import preferences as prefs
from job_radar.shared.utils import local_today, utcnow
from tests.factories import make_employer, make_job
from tests.modules.ai.fakes import FakeProvider

QUESTION = "Which jobs close in the next 3 days?"


@pytest.mark.parametrize(
    ("today", "asked", "start", "end", "label", "calendar"),
    [
        # a calendar week is Monday to Sunday, whichever day it is today
        (date(2026, 11, 7), "this week", date(2026, 11, 2), date(2026, 11, 8), "this week", True),  # Sat
        (date(2026, 11, 8), "this week", date(2026, 11, 2), date(2026, 11, 8), "this week", True),  # Sun
        (date(2026, 11, 9), "this week", date(2026, 11, 9), date(2026, 11, 15), "this week", True),  # Mon
        (date(2026, 11, 7), "next week", date(2026, 11, 9), date(2026, 11, 15), "next week", True),
        (date(2026, 11, 8), "next week", date(2026, 11, 9), date(2026, 11, 15), "next week", True),
        # across the year boundary: Thursday 31 Dec 2026
        (date(2026, 12, 31), "this week", date(2026, 12, 28), date(2027, 1, 3), "this week", True),
        (date(2026, 12, 31), "next week", date(2027, 1, 4), date(2027, 1, 10), "next week", True),
        (date(2026, 12, 31), "this month", date(2026, 12, 31), date(2026, 12, 31), "this month", False),
        (date(2026, 12, 31), "tomorrow", date(2027, 1, 1), date(2027, 1, 1), "tomorrow", False),
        (date(2026, 12, 30), "in 5 days", date(2026, 12, 30), date(2027, 1, 4), "in the next 5 days", False),
        (date(2026, 11, 7), "", date(2026, 11, 7), date(2026, 11, 14), "in the next 7 days", False),
    ],
)  # fmt: skip
def test_windows(
    today: date, asked: str, start: date, end: date, label: str, calendar: bool
) -> None:
    window = service._deadline_window(f"which jobs close {asked}", today)
    assert (window.start, window.end, window.label, window.calendar) == (
        start,
        end,
        label,
        calendar,
    )


def test_today_is_decided_in_nairobi_not_in_utc() -> None:
    late = datetime(2026, 11, 7, 23, 30, tzinfo=UTC)  # 02:30 on the 8th in Nairobi
    assert local_today("Africa/Nairobi", late) == date(2026, 11, 8)
    assert local_today("UTC", late) == date(2026, 11, 7)
    assert local_today("Africa/Nairobi", datetime(2026, 12, 31, 22, 0, tzinfo=UTC)) == date(
        2027, 1, 1
    )
    assert local_today("Africa/Nairobi", datetime(2026, 11, 7, 20, 59, tzinfo=UTC)) == date(
        2026, 11, 7
    )


@pytest.fixture
def fake(client: TestClient) -> FakeProvider:
    provider = FakeProvider()
    client.app.dependency_overrides[get_provider] = lambda: provider  # type: ignore[attr-defined]
    return provider


def setup_jobs(db: Session) -> tuple[int, int]:
    prefs.set_override(db, prefs.AI_ENABLED, True)
    soon = utcnow().replace(hour=12, minute=0, second=0, microsecond=0) + timedelta(days=1)
    employer = make_employer(db, "mixed")
    mine = make_job(db, employer, "1", "Java Backend Developer", expires_at=soon)
    other = make_job(db, employer, "2", "Delivery Driver", expires_at=soon)
    db.commit()
    return mine.id, other.id


def chat(client: TestClient, *turns: str) -> str:
    """Send a conversation: the turns alternate user, assistant, user, ..."""
    roles = ["user", "assistant"]
    messages = [{"role": roles[i % 2], "content": t} for i, t in enumerate(turns)]
    response = client.post("/api/v1/ai/chat", json={"messages": messages})
    assert response.status_code == 200
    text: str = response.text
    return text


@pytest.mark.parametrize("follow_up", ["wich", "whcih", "which ones?", "which jobs?", "again"])
def test_a_typo_or_short_follow_up_keeps_the_deadline_question(
    client: TestClient, db: Session, fake: FakeProvider, follow_up: str
) -> None:
    mine, _ = setup_jobs(db)
    fake.last_messages = []
    answer = chat(client, QUESTION, "(an earlier answer)", follow_up)
    assert answer.startswith("Today is") and f"#{mine}" in answer
    assert not fake.last_messages  # code answered, not the model


@pytest.mark.parametrize(
    "follow_up",
    ["all jobs", "show all", "include the others", "what about all jobs?", "show everything"],
)
def test_show_all_follow_ups_include_every_job_in_one_list(
    client: TestClient, db: Session, fake: FakeProvider, follow_up: str
) -> None:
    mine, other = setup_jobs(db)
    answer = chat(client, QUESTION, "(an earlier answer)", follow_up)
    assert f"#{mine}" in answer and f"#{other}" in answer
    assert "not matching your role keywords" not in answer


def test_role_jobs_come_first_and_the_others_follow_after_them(
    client: TestClient, db: Session, fake: FakeProvider
) -> None:
    mine, other = setup_jobs(db)
    answer = chat(client, QUESTION)
    assert (
        answer.index(f"#{mine}")
        < answer.index("not matching your role keywords")
        < answer.index(f"#{other}")
    )


def test_a_new_short_question_with_its_own_subject_is_not_a_follow_up(
    client: TestClient, db: Session, fake: FakeProvider
) -> None:
    setup_jobs(db)
    answer = chat(client, QUESTION, "(an earlier answer)", "Kafka?")
    assert not answer.startswith("Today is")
    assert answer == "Hello there"  # the model, with the keyword search as context


def test_a_typo_is_never_offered_to_the_model_as_a_keyword(
    client: TestClient, db: Session, fake: FakeProvider
) -> None:
    setup_jobs(db)
    assert chat(client, "wich") == "Hello there"
    system = fake.last_messages[0]["content"]
    assert '"wich"' not in system and "no open job advert contains it" not in system


def test_follow_up_rules() -> None:
    def msgs(*texts: str) -> list[ChatMessage]:
        return [ChatMessage(role="user", content=t) for t in texts]

    assert service.effective_question(msgs("jobs closing this week", "all jobs")) == (
        "jobs closing this week all jobs"
    )
    # a chain of follow-ups continues the original question, not the previous follow-up
    assert service.effective_question(msgs("jobs closing this week", "wich", "show all")) == (
        "jobs closing this week show all"
    )
    assert service.effective_question(msgs("jobs closing this week", "Kafka?")) == "Kafka?"
    assert service.effective_question(msgs("wich")) == "wich"  # nothing to continue
    assert (
        service.effective_question(msgs("Compare #3437 with me", "ok"))
        == "Compare #3437 with me ok"
    )
    assert not service._is_follow_up("Do I fit #3437?")  # names a job
    assert not service._is_follow_up("jobs at equity")  # a subject of its own


@pytest.mark.parametrize(
    ("text", "label"),
    [
        ("which job closes in 1 day? in 5 days?", "in the next 5 days"),  # the follow-up wins
        ("which jobs close this week? next week", "next week"),
        ("which jobs close next week? today", "today"),
        ("which jobs close today? this week", "this week"),
        ("which jobs close in 2 days? tomorrow", "tomorrow"),
        ("which job closes in 1 day?", "in the next 1 day"),  # singular
        ("which jobs close in 1 day? in 3 days", "in the next 3 days"),
    ],
)
def test_the_newest_period_in_a_follow_up_wins(text: str, label: str) -> None:
    assert service._deadline_window(text, date(2026, 11, 7)).label == label


def test_a_follow_up_with_its_own_period_changes_the_period(
    client: TestClient, db: Session, fake: FakeProvider
) -> None:
    setup_jobs(db)
    answer = chat(client, "Which job closes in 1 day?", "(earlier answer)", "in 5 days?")
    assert "Jobs closing in the next 5 days" in answer


@pytest.mark.parametrize(
    ("text", "label", "days"),
    [
        ("which jobs closes in four days?", "in the next 4 days", 4),
        ("which jobs close within Ten days", "in the next 10 days", 10),
        ("which jobs close in two weeks?", "in the next 2 weeks", 14),
        ("jobs closing in 1 week", "in the next 1 week", 7),
        ("which jobs close in 3 weeks? in four days", "in the next 4 days", 4),
    ],
)
def test_numbers_can_be_written_as_words_and_in_weeks(text: str, label: str, days: int) -> None:
    today = date(2026, 11, 7)
    window = service._deadline_window(text, today)
    assert window.label == label and window.end == today + timedelta(days=days)


def test_a_number_word_is_never_searched_for_in_the_adverts(
    client: TestClient, db: Session, fake: FakeProvider
) -> None:
    mine, _ = setup_jobs(db)
    answer = chat(client, "which jobs closes in four days?")
    assert "Jobs closing in the next 4 days" in answer and "mentioning" not in answer
    assert f"#{mine}" in answer
    assert service._search_terms("in four days") == []


@pytest.mark.parametrize(
    ("today", "text", "label", "start", "end"),
    [
        (date(2026, 11, 7), "which jobs closes in Tuesday?", "on Tuesday", date(2026, 11, 10), date(2026, 11, 10)),
        (date(2026, 11, 7), "jobs closing this Tuesday", "on Tuesday", date(2026, 11, 10), date(2026, 11, 10)),
        (date(2026, 11, 9), "jobs closing Tuesday", "on Tuesday", date(2026, 11, 10), date(2026, 11, 10)),  # Mon
        (date(2026, 11, 9), "jobs closing next Tuesday", "on Tuesday", date(2026, 11, 17), date(2026, 11, 17)),
        (date(2026, 11, 7), "jobs closing on Saturday", "on Saturday", date(2026, 11, 7), date(2026, 11, 7)),
        (date(2026, 11, 4), "which jobs close by Friday?", "by Friday", date(2026, 11, 4), date(2026, 11, 6)),
        (date(2026, 11, 4), "jobs closing before next Monday", "by Monday", date(2026, 11, 4), date(2026, 11, 9)),
        (date(2026, 12, 31), "jobs closing Tuesday", "on Tuesday", date(2027, 1, 5), date(2027, 1, 5)),
        (date(2026, 12, 31), "jobs closing by Monday", "by Monday", date(2026, 12, 31), date(2027, 1, 4)),
    ],
)  # fmt: skip
def test_weekday_names(today: date, text: str, label: str, start: date, end: date) -> None:
    window = service._recognised_window(text, today)
    assert window is not None and (window.label, window.start, window.end) == (label, start, end)
    assert service._search_terms(text) == []  # a weekday is never searched for in the adverts


TODAY = date(2026, 11, 7)  # a Saturday


@pytest.mark.parametrize(
    ("plan", "start", "end"),
    [
        ({"period": "days", "count": 3}, TODAY, date(2026, 11, 10)),
        ({"period": "weeks", "count": 2}, TODAY, date(2026, 11, 21)),
        ({"period": "tomorrow"}, date(2026, 11, 8), date(2026, 11, 8)),
        ({"period": "this_week"}, date(2026, 11, 2), date(2026, 11, 8)),
        ({"period": "next_week"}, date(2026, 11, 9), date(2026, 11, 15)),
        ({"period": "next_month"}, date(2026, 12, 1), date(2026, 12, 31)),
        ({"period": "weekday", "weekday": "Wednesday"}, date(2026, 11, 11), date(2026, 11, 11)),
        ({"period": "date_range", "start": "2026-11-20", "end": "2026-11-30"}, date(2026, 11, 20), date(2026, 11, 30)),
    ],
)  # fmt: skip
def test_a_plan_from_the_model_becomes_checked_dates(
    plan: dict[str, Any], start: date, end: date
) -> None:
    window = service.window_from_plan(plan, TODAY)
    assert window is not None and (window.start, window.end) == (start, end) and window.by_model


@pytest.mark.parametrize(
    "plan",
    [
        {"period": "unknown"},
        {"period": "days", "count": 0},
        {"period": "days", "count": 500},
        {"period": "weeks", "count": 60},
        {"period": "weekday", "weekday": "someday"},
        {"period": "date_range", "start": "2026-11-30", "end": "2026-11-20"},  # backwards
        {"period": "date_range", "start": "2026-01-01", "end": "2026-02-01"},  # all in the past
        {"period": "date_range", "start": "tomorrow", "end": "friday"},  # not dates
        {"period": "date_range", "start": "2026-01-01", "end": "2028-01-01"},  # absurdly long
        {"nonsense": True},
    ],
)
def test_a_plan_the_code_cannot_check_is_refused(plan: dict[str, Any]) -> None:
    assert service.window_from_plan(plan, TODAY) is None


def test_the_model_reads_wording_the_rules_do_not_know_and_the_header_says_so(
    client: TestClient, db: Session, fake: FakeProvider
) -> None:
    setup_jobs(db)
    fake.answer = {"period": "days", "count": 3, "weekday": None, "start": None, "end": None}
    answer = chat(client, "which jobs close in a couple of days?")
    assert "Jobs closing in the next 3 days" in answer
    assert "period read by the local model, check the dates" in answer
    assert fake.json_calls == 2  # the question planner (unusable here), then the period reader


def test_recognised_wording_never_calls_the_model(
    client: TestClient, db: Session, fake: FakeProvider
) -> None:
    setup_jobs(db)
    for text in (
        "which jobs close Tuesday?",
        "which jobs close in four days?",
        "jobs closing next week",
    ):
        assert chat(client, text).startswith("Today is")
    assert fake.json_calls == 3  # one question-planner call each, never the period reader


def test_when_the_model_cannot_help_the_next_seven_days_are_shown(
    client: TestClient, db: Session, fake: FakeProvider
) -> None:
    setup_jobs(db)
    garbage = chat(
        client, "which jobs close around then?"
    )  # the fake answers with an advert, not a plan
    assert "Jobs closing in the next 7 days" in garbage and "local model" not in garbage
    fake.down = True
    down = chat(client, "which jobs close around then?")
    assert "Jobs closing in the next 7 days" in down


def test_a_single_day_header_shows_the_date_once(
    client: TestClient, db: Session, fake: FakeProvider
) -> None:
    setup_jobs(db)
    answer = chat(client, "which jobs close tomorrow?")
    first = answer.splitlines()[0]
    assert (
        first.count("(") == 1 and " to " not in first
    )  # "(Sun 08 Nov)", not "(Sun 08 Nov to Sun 08 Nov)"

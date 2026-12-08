from datetime import UTC, datetime

import pytest

from job_radar.modules.sources.base import find_date, find_expiry, is_expired


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Job Ad expires on August 17th, 2026 Are you a well-rounded", (2026, 8, 17)),
        ("Closes: October 15, 2026 About Us", (2026, 10, 15)),
        ("Closing Date: November 30, 2026", (2026, 11, 30)),
        ("Deadline 15/10/2026", (2026, 10, 15)),  # day first
        ("applications close on 3rd Nov 2026.", (2026, 11, 3)),
        ("Expiry date: 2026-12-01", (2026, 12, 1)),
        ("17 August 2026 is the last day to apply before the deadline", None),
        ("We were founded 2019-03-01 and our expiry policy is strict", None),
        ("close Search Close Search search Kenya Uganda", None),
    ],
)
def test_find_expiry(text: str, expected: tuple[int, int, int] | None) -> None:
    found = find_expiry(text)
    if expected is None:
        assert found is None
    else:
        assert found is not None
        assert (found.year, found.month, found.day) == expected


def test_find_date_posted_on() -> None:
    assert find_date("Posted on 05/10/2026") == datetime(2026, 10, 5, tzinfo=UTC)
    assert find_date("Posted 3 weeks ago") is None


def test_expiry_day_is_still_live() -> None:
    deadline = datetime(2026, 10, 12, tzinfo=UTC)
    assert not is_expired(deadline, datetime(2026, 10, 12, 23, 59, tzinfo=UTC))
    assert is_expired(deadline, datetime(2026, 10, 13, 0, 1, tzinfo=UTC))
    assert not is_expired(None, datetime(2026, 10, 13, tzinfo=UTC))


def test_advert_deadline_from_a_forward_your_cv_sentence_with_a_spaced_ordinal() -> None:
    from job_radar.modules.sources.base import find_advert_deadline

    text = (
        "Interested candidates should forward their CV to hr@madison.example not later than "
        "25 th September, 2026 stating the role as the subject."
    )
    found = find_advert_deadline(text)

    assert found is not None and found.date().isoformat() == "2026-09-25"

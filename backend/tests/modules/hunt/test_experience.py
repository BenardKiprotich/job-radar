import pytest

from job_radar.modules.hunt.cv import cv_skills, match
from job_radar.modules.hunt.experience import experience_years, seniority
from job_radar.modules.hunt.mutes import Mutes
from job_radar.modules.hunt.profile import load_profile


@pytest.mark.parametrize(
    ("text", "years"),
    [
        ("At least 5 years' experience in banking.", 5),
        ("3-5 years relevant experience required", 3),
        ("Minimum of 7+ years of progressive experience", 7),
        ("5+ years in banking; 3 years of Java experience", 5),
        ("The bank was founded 40 years ago.", None),
        ("We have 12 years of history and grow fast.", None),
        ("Experience: 2 years", 2),
        ("", None),
    ],
)
def test_experience_years(text: str, years: int | None) -> None:
    assert experience_years(text) == years


@pytest.mark.parametrize(
    ("title", "years", "level"),
    [
        ("Senior Java Developer", None, "senior"),
        ("Graduate Trainee", None, "entry"),
        ("Assistant Manager", None, "senior"),
        ("Java Developer", None, "not stated"),
        ("Senior Java Developer", 2, "entry"),  # stated years win over the title
        ("Java Developer", 4, "mid"),
        ("Java Developer", 8, "senior"),
        ("Junior Manager", None, "not stated"),  # both words: do not guess
    ],
)
def test_seniority(title: str, years: int | None, level: str) -> None:
    assert seniority(title, years) == level


def test_cv_match_weighs_required_skills_double() -> None:
    profile = load_profile()
    catalog = {**profile.priority_tech, **profile.other_tech}
    have = cv_skills("Java developer; Spring Boot and PostgreSQL; Docker.", catalog)
    assert {"Java", "Spring Boot", "PostgreSQL", "Docker"} <= have

    score, matched, missing = match(
        [("Java", "required"), ("Kafka", "required"), ("Docker", "advantage")], have
    )
    assert matched == ["Java", "Docker"]
    assert missing == ["Kafka"]
    assert score == round(100 * (1 + 0.5) / (1 + 1 + 0.5))  # 60
    assert match([], have) == (None, [], [])


def test_mutes_match_whole_words_and_employers() -> None:
    mutes = Mutes(frozenset({7}), ("sales",))
    assert mutes.reason(7, "Java Developer") == "Muted employer"
    assert mutes.reason(1, "Sales Executive") is not None
    assert mutes.reason(1, "Wholesale Manager") is None  # whole words only
    assert Mutes().reason(1, "Anything") is None


def test_a_single_skill_gives_no_score() -> None:
    score, matched, missing = match([("Excel", "required")], frozenset({"Excel"}))
    assert (score, matched, missing) == (None, ["Excel"], [])

from datetime import UTC, datetime, timedelta

import pytest

from job_radar.modules.hunt.analyzer import JobFacts, analyze, role_group_of_title
from job_radar.modules.hunt.profile import load_profile

NOW = datetime(2026, 10, 12, 9, tzinfo=UTC)
PROFILE = load_profile()


def facts(title: str, **kw: object) -> JobFacts:
    base: dict[str, object] = {
        "title": title,
        "location": "Nairobi, Kenya",
        "is_remote": False,
        "is_kenya": True,
        "employment_type": None,
        "description": "",
        "salary_text": None,
        "posted_at": NOW - timedelta(days=5),
        "expires_at": NOW.replace(hour=0) + timedelta(days=20),
        "last_seen_at": NOW - timedelta(hours=6),
    }
    base.update(kw)
    return JobFacts(**base)  # type: ignore[arg-type]


@pytest.mark.parametrize(
    ("title", "category"),
    [
        ("Senior Java Developer", 1),
        ("Backend Engineer", 1),
        ("Spring Boot Developer", 1),
        ("RPA Developer", 2),
        ("Power Automate Developer", 2),
        ("Intelligent Automation Engineer", 2),
        ("Systems Integration Engineer", 3),
        ("Middleware Engineer", 3),
        ("Workflow Automation Engineer", 4),
        ("Internal Tools Engineer", 4),
        ("Payments Software Engineer", 5),
        ("Reconciliation Systems Developer", 5),
        ("Software Engineer", 6),
        ("Application Developer", 6),
        ("Branch Teller", None),
        ("Actuarial Analyst", None),
    ],
)
def test_role_groups_from_title(title: str, category: int | None) -> None:
    assert analyze(facts(title), PROFILE, NOW).category_id == category


def test_java_is_not_javascript() -> None:
    result = analyze(facts("JavaScript Developer"), PROFILE, NOW)
    assert result.category_id == 6  # a developer, but not the Java group
    assert "Java" not in result.stack


def test_requirements_can_qualify_a_vague_title() -> None:
    description = "You will build REST APIs with Java and Spring Boot on PostgreSQL."
    result = analyze(facts("Technical Specialist", description=description), PROFILE, NOW)
    assert result.category_id == 6
    assert {"Java", "Spring Boot", "REST APIs", "PostgreSQL"} <= set(result.stack)
    assert any(r.startswith("Requirements mention") for r in result.reasons)


def test_priority_tech_raises_score_and_is_listed_first() -> None:
    plain = analyze(facts("Software Engineer"), PROFILE, NOW)
    rich = analyze(
        facts("Software Engineer", description="Java, Spring Boot, PostgreSQL, Docker, Kafka"),
        PROFILE,
        NOW,
    )
    assert rich.score > plain.score
    assert rich.stack[:3] == ["Java", "Spring Boot", "PostgreSQL"]
    assert set(rich.stack[-2:]) == {"Docker", "Kafka"}  # non-priority tech listed after


def test_nairobi_outranks_other_kenya() -> None:
    nairobi = analyze(facts("Java Developer", location="Westlands, Nairobi"), PROFILE, NOW)
    mombasa = analyze(facts("Java Developer", location="Mombasa"), PROFILE, NOW)
    assert (nairobi.location_tier, mombasa.location_tier) == ("Nairobi", "Kenya")
    assert nairobi.score > mombasa.score


@pytest.mark.parametrize(
    ("kwargs", "reason"),
    [
        ({"is_kenya": False, "location": "Kigali, Rwanda"}, "Outside Kenya"),
        ({"employment_type": "Fixed Term Contract"}, "Contract / short-term / internship"),
        (
            {"description": "This is a 12 months contract position."},
            "Contract / short-term / internship",
        ),
        ({"is_remote": True, "is_kenya": False, "location": "Remote"}, "Outside Kenya"),
    ],
)
def test_exclusions(kwargs: dict[str, object], reason: str) -> None:
    result = analyze(facts("Java Developer", **kwargs), PROFILE, NOW)
    assert result.filtered_reason == reason


def test_remote_job_based_in_kenya_is_kept_and_flagged() -> None:
    result = analyze(
        facts("Senior Backend Engineer", is_remote=True, location="Nairobi, Kenya"), PROFILE, NOW
    )
    assert result.arrangement == "remote"
    assert result.filtered_reason is None
    assert "remote (Kenya-based)" in result.flags


def test_new_role_groups_cover_ai_data_cloud_and_leadership_titles() -> None:
    expected = {
        "AI Application Engineer": 7,
        "Senior Machine Learning Engineer": 7,
        "Data Engineer": 8,
        "Senior DevOps Engineer": 9,
        "QA Automation Lead": 10,
        "SDET": 10,
        "Application Security Engineer": 11,
        "Full Stack Developer": 12,
        "Principal Software Engineer": 13,
        "Senior Java Developer": 1,
    }
    for title, group in expected.items():
        assert role_group_of_title(PROFILE, title) == group, title
    assert role_group_of_title(PROFILE, "AI Risk & Compliance Specialist") is None
    assert role_group_of_title(PROFILE, "Teller") is None


def test_frontend_titles_are_filtered_unless_backend_is_in_the_title() -> None:
    assert analyze(facts("React Frontend Developer"), PROFILE, NOW).filtered_reason == (
        "Frontend / React focused"
    )
    assert analyze(facts("Backend Engineer (React a plus)"), PROFILE, NOW).filtered_reason is None


def test_unknowns_are_flagged_not_invented() -> None:
    result = analyze(facts("Java Developer"), PROFILE, NOW)
    assert result.salary is None
    assert result.arrangement == "not stated"
    assert result.employment_class == "not stated"
    assert {"work arrangement not stated", "employment type not stated"} <= set(result.flags)
    assert result.filtered_reason is None  # unknown is kept, not excluded


def test_stated_values_are_read() -> None:
    result = analyze(
        facts(
            "Java Developer",
            employment_type="Full Time",
            description="Hybrid role. Salary: KES 250,000 - 350,000 gross per month. Spring Boot.",
        ),
        PROFILE,
        NOW,
    )
    assert result.arrangement == "hybrid"
    assert result.employment_class == "permanent / full-time"
    assert result.salary == "KES 250,000 - 350,000 gross per month"
    assert result.score > 60


def test_disclosed_salary_field_wins_over_text() -> None:
    result = analyze(facts("Java Developer", salary_text="KES 400,000 gross"), PROFILE, NOW)
    assert result.salary == "KES 400,000 gross"


def test_verification() -> None:
    confirmed = analyze(facts("Java Developer"), PROFILE, NOW)
    assert confirmed.verification == "confirmed"
    assert confirmed.days_left == 20

    undated = analyze(facts("Java Developer", expires_at=None, posted_at=None), PROFILE, NOW)
    assert undated.verification == "unverified"
    assert "No deadline or posting date" in undated.verification_reason

    old = analyze(
        facts("Java Developer", expires_at=None, posted_at=NOW - timedelta(days=400)), PROFILE, NOW
    )
    assert old.verification == "unverified"

    recent_no_deadline = analyze(facts("Java Developer", expires_at=None), PROFILE, NOW)
    assert recent_no_deadline.verification == "confirmed"

    stale = analyze(facts("Java Developer", last_seen_at=NOW - timedelta(days=9)), PROFILE, NOW)
    assert stale.verification == "unverified"


def test_closing_soon_flag() -> None:
    soon = analyze(
        facts("Java Developer", expires_at=NOW.replace(hour=0) + timedelta(days=2)), PROFILE, NOW
    )
    assert "closing soon" in soon.flags
    assert soon.days_left == 2


def test_nairobi_tier_from_the_posting_text_when_the_field_says_only_kenya() -> None:
    plain = analyze(facts("Java Developer", location="Kenya"), PROFILE, NOW)
    stated = analyze(
        facts("Java Developer", location="Kenya", description="Location: Nairobi\nSpring Boot"),
        PROFILE,
        NOW,
    )
    assert plain.location_tier == "Kenya"
    assert stated.location_tier == "Nairobi"
    assert stated.score == plain.score + 5 + 6  # city bonus over Kenya, plus Spring Boot
    assert "Nairobi (stated in the posting text)" in stated.reasons


def test_other_kenyan_city_stays_in_the_kenya_tier_but_is_named() -> None:
    result = analyze(
        facts("Java Developer", location="Kenya", description="Based in Kisumu."), PROFILE, NOW
    )
    assert result.location_tier == "Kenya"
    assert any("Kisumu" in r for r in result.reasons)


def test_skills_split_into_yours_and_the_gap() -> None:
    description = (
        "Requirements: Java, Spring Boot and Kafka experience.\n"
        "Added advantage: Docker, Kubernetes."
    )
    result = analyze(facts("Backend Engineer", description=description), PROFILE, NOW)
    by_name = {name: (level, yours) for name, level, yours in result.skills}
    assert by_name["Java"] == ("required", True)
    assert by_name["Docker"][0] == "advantage"
    # yours come first, then required gaps, then nice-to-haves
    yours_flags = [y for _, _, y in result.skills]
    assert yours_flags == sorted(yours_flags, reverse=True)


@pytest.mark.parametrize(
    ("title", "category"),
    [
        ("Data Engineer", 8),
        ("DevOps Engineer", 9),
        ("Systems Analyst", 6),
        ("M-Pesa Africa: Senior Data Architect", 3),
        ("Solutions Architect", 3),
        ("Finance Systems and Process Management Lead", 5),
        ("Branch Manager", None),
        ("Financial Analyst", None),
    ],
)
def test_adjacent_technical_titles_belong_to_a_role_group(title: str, category: int | None) -> None:
    assert analyze(facts(title), PROFILE, NOW).category_id == category


def test_a_consultant_job_title_is_not_a_contract() -> None:
    permanent = analyze(facts("Managing Consultant, Business Development"), PROFILE, NOW)
    assert permanent.filtered_reason is None
    for title in ("Consultancy: Data Migration", "Individual Consultant, Payments"):
        assert analyze(facts(title), PROFILE, NOW).filtered_reason is not None

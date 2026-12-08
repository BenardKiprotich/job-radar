"""Skills summary: whole-word matching, required vs 'added advantage', denominators, scope."""

from datetime import timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient

from job_radar.config.settings import Settings, get_settings
from job_radar.modules.hunt.profile import load_profile
from job_radar.modules.stats.skills import classify_mentions, extra_keyword_patterns, tally
from job_radar.shared.utils import utcnow
from tests.factories import make_employer, make_job

PROFILE = load_profile()
CATALOG = {**PROFILE.priority_tech, **PROFILE.other_tech, **PROFILE.business_tech}
ADV = PROFILE.advantage


def mentions(title: str, description: str) -> dict[str, str]:
    return classify_mentions(title, description, CATALOG, ADV)


def test_title_mention_is_required() -> None:
    assert mentions("Java Developer", "")["Java"] == "required"


def test_plain_mention_is_required_and_advantage_phrase_demotes_it() -> None:
    result = mentions(
        "Analyst",
        "Strong Excel skills. Experience with SQL, Python or Power BI is an added advantage.",
    )
    assert result["Excel"] == "required"
    assert result["Python"] == "advantage"
    assert result["Power BI"] == "advantage"


def test_advantage_heading_covers_the_bullets_below_it() -> None:
    description = (
        "Requirements:\n- Bachelor's degree\n- Docker experience\n"
        "Added advantage:\n- Kubernetes\n- Kafka\nResponsibilities:\n- Build services with Java\n"
    )
    result = mentions("Engineer", description)
    assert result["Docker"] == "required"
    assert result["Kubernetes"] == "advantage"
    assert result["Kafka"] == "advantage"
    assert result["Java"] == "required"  # a new section ends the advantage block


def test_one_required_mention_beats_an_advantage_mention() -> None:
    result = mentions("Dev", "Python preferred. You will write Python daily.")
    assert result["Python"] == "required"


def test_whole_words_only() -> None:
    result = mentions("JavaScript Developer", "We love javascript and typescript, not coffee.")
    assert "Java" not in result
    assert "JavaScript" in result


def test_tally_counts_jobs_not_mentions() -> None:
    jobs = [
        ("A", "Python, Python and more Python."),
        ("B", "Python is an added advantage."),
        ("C", "Excel only."),
    ]
    result = tally(jobs, CATALOG, ADV)
    assert (result["Python"].required, result["Python"].advantage) == (1, 1)
    assert result["Excel"].total == 1


def test_extra_keywords_skip_names_already_in_the_catalog() -> None:
    extras = extra_keyword_patterns(["java", "Rust", "c++"], CATALOG)
    assert set(extras) == {"Rust", "c++"}
    assert extras["c++"][0].search("we use C++ daily")


def seed(db: Any) -> None:
    now = utcnow()
    emp = make_employer(db, "bank", country="Kenya")
    make_job(db, emp, "1", "Java Developer", is_kenya=True, now=now - timedelta(days=1),
             description_text="Spring Boot and PostgreSQL. Docker is an added advantage.")  # fmt: skip
    make_job(db, emp, "2", "Actuarial Analyst", is_kenya=True, now=now - timedelta(days=2),
             description_text="Excel. SQL, Python or Power BI is an added advantage.")  # fmt: skip
    make_job(db, emp, "3", "Branch Teller", is_kenya=True, now=now - timedelta(days=3),
             description_text="")  # fmt: skip
    make_job(db, emp, "4", "Closed Role", is_kenya=True, status="closed",  # never counted
             description_text="Python Python", now=now)  # fmt: skip


def test_skills_endpoint_reports_split_share_and_denominators(client: TestClient, db: Any) -> None:
    seed(db)
    body = client.get("/api/v1/stats/skills").json()
    assert body["jobs_considered"] == 3  # the closed job is excluded
    assert body["jobs_without_description"] == 1
    by_name = {i["skill"]: i for i in body["items"]}
    assert (by_name["Java"]["required_count"], by_name["Java"]["advantage_count"]) == (1, 0)
    assert by_name["Docker"]["advantage_count"] == 1
    assert (by_name["Python"]["count"], by_name["Python"]["advantage_count"]) == (1, 1)
    assert by_name["Excel"]["share"] == pytest.approx(0.333, abs=0.001)
    assert all(i["count"] > 0 for i in body["items"])  # zero-count skills are omitted


def test_roles_scope_counts_only_jobs_in_your_role_groups(client: TestClient, db: Any) -> None:
    seed(db)
    body = client.get("/api/v1/stats/skills?scope=roles").json()
    assert body["scope"] == "roles"
    assert body["jobs_considered"] == 1  # only "Java Developer" is in a role group
    names = {i["skill"] for i in body["items"]}
    assert "Java" in names
    assert "Excel" not in names


def test_configured_keywords_are_added(client: TestClient, db: Any) -> None:
    seed(db)
    extra = Settings(skill_keywords=["Actuarial"])
    client.app.dependency_overrides[get_settings] = lambda: extra  # type: ignore[attr-defined]
    items = client.get("/api/v1/stats/skills").json()["items"]
    assert any(i["skill"] == "Actuarial" for i in items)

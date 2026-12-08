"""'Related to my role first': ordering, flags and the keyword matcher."""

from datetime import timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient

from job_radar.modules.jobs.roles import RoleMatcher, postgres_pattern
from job_radar.shared.utils import utcnow
from tests.factories import make_employer, make_job

KEYWORDS = ["java", "spring boot", "backend", "c++"]


@pytest.mark.parametrize(
    ("title", "description", "score"),
    [
        ("Senior Java Developer", "", 2),
        ("Backend Engineer", "", 2),
        ("Integration Lead", "You will work with Spring Boot services", 1),
        ("JavaScript Developer", "", 0),  # whole words only: not "java"
        ("Accountant", "Excel and reporting", 0),
        ("Systems Programmer (C++)", "", 2),
        ("Teller", "", 0),
    ],
)
def test_matcher_scores(title: str, description: str, score: int) -> None:
    assert RoleMatcher(KEYWORDS).score(title, description) == score


def test_no_keywords_means_nothing_matches() -> None:
    assert not RoleMatcher([]).matches("Java Developer")
    assert RoleMatcher(["java"]).matches("Java Developer")
    assert not RoleMatcher(["java"]).matches("Teller")
    assert postgres_pattern([]) is None
    assert postgres_pattern(["  "]) is None


def seed(db: Any) -> None:
    now = utcnow()
    ke = make_employer(db, "bank", country="Kenya")
    gl = make_employer(db, "global", country="United States")
    # newest first by date; role-related ones are older on purpose
    make_job(db, ke, "k-teller", "Branch Teller", is_kenya=True, now=now - timedelta(hours=1))
    make_job(db, ke, "k-desc", "Integration Lead", is_kenya=True,
             description_text="Build Spring Boot services", now=now - timedelta(days=2))  # fmt: skip
    make_job(db, ke, "k-java", "Java Developer", is_kenya=True, now=now - timedelta(days=5))
    make_job(db, gl, "g-nurse", "Nurse", is_kenya=False, now=now - timedelta(hours=2))
    make_job(db, gl, "g-py", "Python Engineer", is_kenya=False, now=now - timedelta(days=9))


def test_kenya_first_then_role_related_then_sort(client: TestClient, db: Any) -> None:
    seed(db)
    titles = [j["title"] for j in client.get("/api/v1/jobs").json()["items"]]
    assert titles == [
        "Java Developer",      # Kenya, keyword in title
        "Integration Lead",   # Kenya, keyword only in description
        "Branch Teller",       # Kenya, unrelated
        "Python Engineer",     # outside Kenya, related
        "Nurse",               # outside Kenya, unrelated
    ]  # fmt: skip


def test_role_flag_on_each_job(client: TestClient, db: Any) -> None:
    seed(db)
    flags = {j["title"]: j["role_match"] for j in client.get("/api/v1/jobs").json()["items"]}
    assert flags == {
        "Java Developer": True,
        "Integration Lead": False,  # keyword only in the description: ordered, not flagged
        "Branch Teller": False,
        "Python Engineer": True,
        "Nurse": False,
    }


def test_role_first_can_be_disabled(client: TestClient, db: Any) -> None:
    seed(db)
    titles = [j["title"] for j in client.get("/api/v1/jobs?role_first=false").json()["items"]]
    assert titles[:3] == ["Branch Teller", "Integration Lead", "Java Developer"]  # by date


def test_new_jobs_and_detail_respect_role(client: TestClient, db: Any) -> None:
    seed(db)
    since = (utcnow() - timedelta(days=30)).strftime("%Y-%m-%dT%H:%M:%SZ")
    items = client.get(f"/api/v1/jobs/new?since={since}").json()["items"]
    assert items[0]["title"] == "Java Developer"
    job_id = items[0]["id"]
    assert client.get(f"/api/v1/jobs/{job_id}").json()["role_match"] is True
    teller = next(j for j in items if j["title"] == "Branch Teller")
    assert client.get(f"/api/v1/jobs/{teller['id']}").json()["role_match"] is False


def test_top_titles_put_role_titles_first(client: TestClient, db: Any) -> None:
    seed(db)
    # Branch Teller x2 would win on frequency alone
    ke = make_employer(db, "other", country="Kenya")
    make_job(db, ke, "t2", "Branch Teller", is_kenya=True)
    items = client.get("/api/v1/stats/top-titles").json()["items"]
    related = [i for i in items if i["role_match"]]
    unrelated = [i for i in items if not i["role_match"]]
    assert items[: len(related)] == related  # all related titles precede unrelated ones
    assert unrelated[0]["title"] == "branch teller"  # most frequent unrelated
    plain = client.get("/api/v1/stats/top-titles?role_first=false").json()["items"]
    assert plain[0]["title"] == "branch teller"

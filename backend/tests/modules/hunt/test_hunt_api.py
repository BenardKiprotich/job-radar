from datetime import timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient

from job_radar.config.database import get_db
from job_radar.config.settings import Settings, get_settings
from job_radar.main import create_app
from job_radar.modules.jobs.models import JobStatus
from job_radar.shared.utils import utcnow
from tests.factories import make_employer, make_job


def seed(db: Any) -> dict[str, int]:
    now = utcnow()
    emp = make_employer(db, "bank", country="Kenya")
    return {
        "java": make_job(
            db, emp, "j", "Senior Java Developer", is_kenya=True, location="Nairobi",
            description_text="Spring Boot, REST APIs, PostgreSQL. Hybrid.", now=now,
            expires_at=now + timedelta(days=10),
        ).id,
        "teller": make_job(db, emp, "t", "Branch Teller", is_kenya=True, now=now).id,
        "contract": make_job(
            db, emp, "c", "Java Developer", is_kenya=True, employment_type="Fixed Term Contract", now=now
        ).id,
        "closed": make_job(
            db, emp, "x", "Java Developer", is_kenya=True, status=JobStatus.closed, closed_at=now, now=now
        ).id,
    }  # fmt: skip


def test_title_matching_role_keywords_joins_the_hunt_in_its_own_group(
    client: TestClient, db: Any
) -> None:
    # "software" is a default role keyword (the Jobs page flags it "your role") but no profile group
    # matches this title: the hunt must still show it, in the keyword group.
    emp = make_employer(db, "bank", country="Kenya")
    job = make_job(db, emp, "q", "Software Wrangler", is_kenya=True, now=utcnow())

    item = next(i for i in client.get("/api/v1/hunt").json()["items"] if i["job_id"] == job.id)

    assert item["category_id"] == 99
    assert item["category_name"] == "Matches your role keywords"
    assert "Title matches your role keywords" in item["reasons"]


def test_hunt_lists_live_jobs_best_first_with_analysis(client: TestClient, db: Any) -> None:
    ids = seed(db)
    body = client.get("/api/v1/hunt").json()
    assert body["total"] == 3  # the closed job is never part of it
    assert [c["id"] for c in body["categories"]] == [1, 2, 3, 4, 5, 7, 8, 9, 10, 11, 12, 13, 6, 99]
    assert "Java" in body["priority_stack"]
    first = body["items"][0]
    assert first["job_id"] == ids["java"]
    assert first["category_id"] == 1
    assert first["location_tier"] == "Nairobi"
    assert first["arrangement"] == "hybrid"
    assert first["stack"][:3] == ["Java", "Spring Boot", "REST APIs"]
    assert first["verification"] == "confirmed"
    assert first["apply_url"].startswith("https://bank.example.com/jobs/")
    assert first["filtered_reason"] is None
    by_id = {i["job_id"]: i for i in body["items"]}
    assert by_id[ids["contract"]]["filtered_reason"] == "Contract / short-term / internship"
    assert by_id[ids["teller"]]["category_id"] is None


def test_decisions_roundtrip_and_survive_in_the_hunt(client: TestClient, db: Any) -> None:
    ids = seed(db)
    put = client.put(
        "/api/v1/hunt/decisions",
        json={"job_id": ids["java"], "decision": "applied", "note": "12 Oct"},
    )
    assert put.status_code == 200
    body = put.json()
    assert (body["job_id"], body["decision"], body["note"], body["follow_up_on"]) == (
        ids["java"],
        "applied",
        "12 Oct",
        None,
    )
    assert [c["done"] for c in body["checklist"]] == [False] * 4  # default checklist

    item = next(i for i in client.get("/api/v1/hunt").json()["items"] if i["job_id"] == ids["java"])
    assert (item["decision"], item["note"]) == ("applied", "12 Oct")

    client.put("/api/v1/hunt/decisions", json={"job_id": ids["java"], "decision": "ruled_out"})
    item = next(i for i in client.get("/api/v1/hunt").json()["items"] if i["job_id"] == ids["java"])
    assert item["decision"] == "ruled_out"  # replaced, not duplicated

    assert client.delete(f"/api/v1/hunt/decisions/{ids['java']}").status_code == 204
    item = next(i for i in client.get("/api/v1/hunt").json()["items"] if i["job_id"] == ids["java"])
    assert item["decision"] is None
    assert client.delete(f"/api/v1/hunt/decisions/{ids['java']}").status_code == 404


def test_decision_for_unknown_job_is_404(client: TestClient) -> None:
    response = client.put("/api/v1/hunt/decisions", json={"job_id": 9999, "decision": "saved"})
    assert response.status_code == 404


def test_decision_is_remembered_when_the_posting_is_reingested(client: TestClient, db: Any) -> None:
    from job_radar.modules.jobs.models import Job

    ids = seed(db)
    client.put("/api/v1/hunt/decisions", json={"job_id": ids["java"], "decision": "applied"})
    job = db.get(Job, ids["java"])
    job.status, job.closed_at = JobStatus.closed, utcnow()
    db.commit()
    job.status, job.closed_at = JobStatus.open, None  # posting reappears
    db.commit()
    item = next(i for i in client.get("/api/v1/hunt").json()["items"] if i["job_id"] == ids["java"])
    assert item["decision"] == "applied"


def test_decisions_require_api_key_when_configured(settings: Settings, db: Any) -> None:
    ids = seed(db)
    locked = settings.model_copy(update={"api_key": "k"})
    app = create_app(locked)
    app.dependency_overrides[get_settings] = lambda: locked
    app.dependency_overrides[get_db] = lambda: db
    client = TestClient(app)
    body = {"job_id": ids["java"], "decision": "saved"}
    assert client.put("/api/v1/hunt/decisions", json=body).status_code == 401
    assert client.get("/api/v1/hunt").status_code == 200  # reading stays open
    assert (
        client.put("/api/v1/hunt/decisions", json=body, headers={"X-API-Key": "k"}).status_code
        == 200
    )


def test_ruling_out_a_job_demotes_similar_ones(client: TestClient, db: Any) -> None:
    emp = make_employer(db, "tele", country="Kenya")
    now = utcnow()
    a = make_job(db, emp, "a", "Payments Integration Engineer", is_kenya=True, now=now).id
    b = make_job(db, emp, "b", "Integration Engineer, Payments", is_kenya=True, now=now).id
    before = {i["job_id"]: i for i in client.get("/api/v1/hunt").json()["items"]}

    client.put("/api/v1/hunt/decisions", json={"job_id": a, "decision": "ruled_out"})
    after = {i["job_id"]: i for i in client.get("/api/v1/hunt").json()["items"]}

    assert after[b]["score"] < before[b]["score"]
    assert any("ruled out" in r for r in after[b]["reasons"])
    assert after[a]["score"] == before[a]["score"]  # the decided job itself is untouched


def test_cross_posted_duplicates_are_folded_into_the_newest(client: TestClient, db: Any) -> None:
    emp = make_employer(db, "dup", country="Kenya")
    make_job(db, emp, "old", "Java Developer", is_kenya=True, location="Nairobi")
    new = make_job(db, emp, "new", "Java  Developer", is_kenya=True, location="nairobi").id
    make_job(db, emp, "other", "Java Developer", is_kenya=True, location="Mombasa")

    body = client.get("/api/v1/hunt").json()

    assert body["total"] == 2
    folded = next(i for i in body["items"] if i["job_id"] == new)
    assert folded["duplicates"] == 1


def test_tracker_records_stage_history_and_follow_up(client: TestClient, db: Any) -> None:
    ids = seed(db)

    def put(decision: str, **extra: Any) -> Any:
        return client.put(
            "/api/v1/hunt/decisions", json={"job_id": ids["java"], "decision": decision, **extra}
        )

    assert put("saved").status_code == 200
    assert put("applied", follow_up_on="2026-10-20", note="via portal").status_code == 200
    assert put("interview").json()["follow_up_on"] == "2026-10-20"  # omitted: kept
    assert put("interview", follow_up_on=None).json()["follow_up_on"] is None  # null: cleared
    client.put("/api/v1/hunt/decisions", json={"job_id": ids["teller"], "decision": "ruled_out"})

    body = client.get("/api/v1/hunt/tracker").json()
    assert body["stages"] == ["saved", "applied", "interview", "offer", "rejected"]
    assert [i["job_id"] for i in body["items"]] == [ids["java"]]  # ruled-out is left out
    item = body["items"][0]
    assert item["decision"] == "interview"
    assert [e["stage"] for e in item["history"]] == ["saved", "applied", "interview"]
    assert item["is_live"] is True
    assert item["days_left"] is not None

    everything = client.get("/api/v1/hunt/tracker", params={"include_ruled_out": True}).json()
    assert {i["job_id"] for i in everything["items"]} == {ids["java"], ids["teller"]}


def test_repeating_the_same_stage_does_not_duplicate_history(client: TestClient, db: Any) -> None:
    ids = seed(db)
    for _ in range(2):
        client.put("/api/v1/hunt/decisions", json={"job_id": ids["java"], "decision": "saved"})
    item = client.get("/api/v1/hunt/tracker").json()["items"][0]
    assert len(item["history"]) == 1


def test_single_job_analysis_includes_skills_and_404s_for_closed(
    client: TestClient, db: Any
) -> None:
    ids = seed(db)

    body = client.get(f"/api/v1/hunt/jobs/{ids['java']}").json()

    assert body["job_id"] == ids["java"]
    assert body["location_tier"] == "Nairobi"
    skills = {s["name"]: s for s in body["skills"]}
    assert skills["Java"]["yours"] is True
    assert body["reasons"]
    assert client.get(f"/api/v1/hunt/jobs/{ids['closed']}").status_code == 404


def test_muted_employer_is_filtered_and_a_saved_job_overrides_it(
    client: TestClient, db: Any
) -> None:
    ids = seed(db)
    employer_id = client.get("/api/v1/hunt").json()["items"][0]["employer_id"]
    client.put("/api/v1/preferences", json={"muted_employer_ids": [employer_id]})

    muted = {i["job_id"]: i for i in client.get("/api/v1/hunt").json()["items"]}
    assert muted[ids["java"]]["filtered_reason"] == "Muted employer"

    client.put("/api/v1/hunt/decisions", json={"job_id": ids["java"], "decision": "saved"})
    kept = {i["job_id"]: i for i in client.get("/api/v1/hunt").json()["items"]}[ids["java"]]
    assert kept["filtered_reason"] is None  # you saved it anyway
    assert any("You kept this although" in r for r in kept["reasons"])


def test_cv_match_appears_once_a_cv_is_saved(client: TestClient, db: Any) -> None:
    ids = seed(db)
    first = {i["job_id"]: i for i in client.get("/api/v1/hunt").json()["items"]}[ids["java"]]
    assert first["cv_match"] is None

    saved = client.put("/api/v1/preferences/cv", json={"text": "Java and Spring Boot developer"})
    assert saved.json()["skills"][:2] == ["Java", "Spring Boot"]

    job = {i["job_id"]: i for i in client.get("/api/v1/hunt").json()["items"]}[ids["java"]]
    assert job["cv_match"]["matched"][:2] == ["Java", "Spring Boot"]
    assert "PostgreSQL" in job["cv_match"]["missing"]
    assert 0 < job["cv_match"]["score"] < 100
    assert job["seniority"] == "senior"  # "Senior Java Developer"
    assert job["first_seen_at"]

    client.put("/api/v1/preferences/cv", json={"text": ""})  # empty: matching off
    cleared = client.get("/api/v1/preferences/cv").json()
    assert cleared["text"] is None and cleared["is_custom"] is True


def test_contacts_interviews_and_checklist_are_kept_until_changed(
    client: TestClient, db: Any
) -> None:
    ids = seed(db)
    when = (utcnow() + timedelta(days=3)).replace(microsecond=0)
    client.put(
        "/api/v1/hunt/decisions",
        json={
            "job_id": ids["java"],
            "decision": "applied",
            "contacts": [{"name": "Jane", "email": "jane@bank.co.ke"}],
            "interviews": [{"at": when.isoformat(), "kind": "Technical", "notes": "Bring laptop"}],
            "checklist": [{"text": "Tailor CV", "done": True}],
        },
    )
    # re-sending the decision without the details leaves them alone
    client.put("/api/v1/hunt/decisions", json={"job_id": ids["java"], "decision": "interview"})

    item = client.get("/api/v1/hunt/tracker").json()["items"][0]
    assert item["contacts"] == [
        {"name": "Jane", "role": None, "email": "jane@bank.co.ke", "phone": None}
    ]
    assert item["interviews"][0]["kind"] == "Technical"
    assert item["checklist"] == [{"text": "Tailor CV", "done": True}]

    ics = client.get("/api/v1/hunt/calendar.ics").text
    assert "Interview: Senior Java Developer (Bank) - Technical" in ics
    assert f"DTSTART:{when:%Y%m%dT%H%M%S}Z" in ics


def test_weekly_review_counts_this_week_and_last(client: TestClient, db: Any) -> None:
    from sqlalchemy import select

    from job_radar.modules.hunt.models import JobDecision

    ids = seed(db)
    client.put("/api/v1/hunt/decisions", json={"job_id": ids["java"], "decision": "saved"})
    client.put("/api/v1/hunt/decisions", json={"job_id": ids["java"], "decision": "applied"})
    client.put("/api/v1/hunt/decisions", json={"job_id": ids["teller"], "decision": "saved"})
    # Inside last calendar week whatever weekday the suite runs on (weeks start on Monday).
    today = utcnow().replace(hour=0, minute=0, second=0, microsecond=0)
    last_week = (today - timedelta(days=today.weekday() + 3)).isoformat()
    row = db.scalars(select(JobDecision).where(JobDecision.external_id == "t")).one()
    row.history = [{"stage": "saved", "at": last_week}]
    db.commit()

    body = client.get("/api/v1/hunt/weekly-review").json()

    assert body["this_week"]["saved"] == 1 and body["this_week"]["applied"] == 1
    assert body["last_week"]["saved"] == 1
    assert (
        body["this_week"]["new_matches"] == 1
    )  # the Java job is new, in a role group, in criteria
    assert body["this_week"]["offers"] == 0


def test_default_cv_is_used_until_you_edit_it_and_can_be_restored(
    client: TestClient, db: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    ids = seed(db)
    monkeypatch.setattr(
        "job_radar.shared.preferences.default_cv_text", lambda: "Java and Spring Boot engineer"
    )

    default = client.get("/api/v1/preferences/cv").json()
    assert default["is_custom"] is False and "Java" in default["skills"]
    job = {i["job_id"]: i for i in client.get("/api/v1/hunt").json()["items"]}[ids["java"]]
    assert job["cv_match"]["matched"][:1] == ["Java"]  # the default CV is already in use

    edited = client.put("/api/v1/preferences/cv", json={"text": "Accountant, Excel"}).json()
    assert edited["is_custom"] is True and edited["text"] == "Accountant, Excel"

    restored = client.put("/api/v1/preferences/cv", json={"text": None}).json()
    assert restored["is_custom"] is False and restored["text"] == "Java and Spring Boot engineer"


def test_the_packaged_default_cv_is_a_real_cv() -> None:
    from job_radar.shared.preferences import DEFAULT_CV

    text = DEFAULT_CV.read_text(encoding="utf-8")
    assert "Spring Boot" in text and "PostgreSQL" in text and len(text.split()) > 300


def test_a_repost_of_a_job_you_applied_for_is_flagged_and_apply_details_are_read(
    client: TestClient, db: Any
) -> None:
    emp = make_employer(db, "bank2", country="Kenya")
    now = utcnow()
    first = make_job(
        db, emp, "r1", "Principal Software Engineer", is_kenya=True, now=now,
        status=JobStatus.closed, closed_at=now,
    )  # fmt: skip  # the old posting is gone; the repost is what is live now
    repost = make_job(
        db, emp, "r2", "Principal Software Engineer", is_kenya=True, now=now,
        description_text=(
            "Send your CV to careers@bank2.example, indicating the job reference number "
            "PSE/2026/04 as the subject of your email."
        ),
    )  # fmt: skip
    client.put("/api/v1/hunt/decisions", json={"job_id": first.id, "decision": "applied"})
    client.put("/api/v1/hunt/decisions", json={"job_id": first.id, "decision": "rejected"})

    items = {i["job_id"]: i for i in client.get("/api/v1/hunt").json()["items"]}

    prior = items[repost.id]["previous_application"]
    assert prior["title"] == "Principal Software Engineer" and prior["stage"] == "rejected"
    assert prior["applied_on"] is not None
    assert first.id not in items  # the closed original is not listed
    assert items[repost.id]["apply_email"] == "careers@bank2.example"
    assert items[repost.id]["apply_subject"] == "PSE/2026/04"

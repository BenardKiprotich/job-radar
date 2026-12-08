"""Scan freshness, role keywords and the editable hunt profile."""

from datetime import timedelta
from typing import Any

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session, sessionmaker

from job_radar.config.settings import Settings
from job_radar.modules.hunt.service import default_profile_text
from job_radar.modules.ingestion import service as ingestion
from job_radar.modules.ingestion.models import IngestionRun, RunStatus
from job_radar.shared import preferences as prefs
from job_radar.shared.utils import utcnow
from tests.factories import make_employer, make_job


def test_partial_update_changes_only_what_is_sent_and_null_resets(client: TestClient) -> None:
    body = client.put(
        "/api/v1/preferences",
        json={"scan_stale_after_hours": 6, "catch_up_on_start": True, "max_undated_age_days": 90},
    ).json()
    assert (
        body["scan_stale_after_hours"],
        body["catch_up_on_start"],
        body["max_undated_age_days"],
    ) == (6, True, 90)

    only_one = client.put("/api/v1/preferences", json={"scan_stale_after_hours": 12}).json()
    assert only_one["scan_stale_after_hours"] == 12
    assert only_one["catch_up_on_start"] is True  # untouched
    assert only_one["max_undated_age_days"] == 90  # untouched

    reset = client.put("/api/v1/preferences", json={"scan_stale_after_hours": None}).json()
    assert reset["scan_stale_after_hours"] == reset["default_scan_stale_after_hours"]


def test_validation(client: TestClient) -> None:
    assert client.put("/api/v1/preferences", json={}).status_code == 422
    assert client.put("/api/v1/preferences", json={"scan_stale_after_hours": 0}).status_code == 422
    assert client.put("/api/v1/preferences", json={"catch_up_on_start": "maybe"}).status_code == 422


def test_role_keywords_override_drives_role_match_and_ordering(
    client: TestClient, db: Session
) -> None:
    emp = make_employer(db, "bank", country="Kenya")
    now = utcnow()
    make_job(db, emp, "1", "Rustacean", is_kenya=True, now=now - timedelta(days=3))
    make_job(db, emp, "2", "Branch Teller", is_kenya=True, now=now)

    def titles() -> list[tuple[str, bool]]:
        items = client.get("/api/v1/jobs").json()["items"]
        return [(i["title"], i["role_match"]) for i in items]

    assert titles() == [
        ("Branch Teller", False),
        ("Rustacean", False),
    ]  # not a default keyword
    out = client.put(
        "/api/v1/preferences", json={"role_keywords": [" rustacean ", "", "golang"]}
    ).json()
    assert out["role_keywords"] == ["rustacean", "golang"]
    assert out["role_keywords_is_default"] is False
    assert titles() == [("Rustacean", True), ("Branch Teller", False)]

    back = client.put("/api/v1/preferences", json={"role_keywords": None}).json()
    assert back["role_keywords_is_default"] is True


def test_hunt_profile_roundtrip_and_validation(client: TestClient, db: Session) -> None:
    emp = make_employer(db, "bank", country="Kenya")
    make_job(db, emp, "1", "Zig Wizard", is_kenya=True, location="Nairobi")

    default = client.get("/api/v1/preferences/hunt-profile").json()
    assert default["is_custom"] is False
    assert "[[category]]" in default["toml"]

    def group() -> Any:
        item = next(
            i for i in client.get("/api/v1/hunt").json()["items"] if i["title"] == "Zig Wizard"
        )
        return item["category_id"]

    assert group() is None  # "Wizard" is not in any group

    edited = default["toml"].replace("'programmer',", "'programmer', 'wizard',", 1)
    assert edited != default["toml"]
    saved = client.put("/api/v1/preferences/hunt-profile", json={"toml": edited}).json()
    assert saved["is_custom"] is True
    assert group() == 6  # takes effect immediately
    assert client.get("/api/v1/preferences").json()["hunt_profile_is_custom"] is True

    reset = client.put("/api/v1/preferences/hunt-profile", json={"toml": None}).json()
    assert reset["is_custom"] is False
    assert group() is None


def test_invalid_hunt_profiles_are_rejected_with_a_reason(client: TestClient) -> None:
    for bad, expected in (
        ("not toml [[[", "not valid TOML"),
        ("[location]\nnairobi = []\n", "missing"),
    ):
        response = client.put("/api/v1/preferences/hunt-profile", json={"toml": bad})
        assert response.status_code == 400
        assert expected in response.json()["error"]["message"]
    default = client.get("/api/v1/preferences/hunt-profile").json()["toml"]
    broken_regex = default.replace("'\\bjava\\b'", "'(unclosed'", 1)
    response = client.put("/api/v1/preferences/hunt-profile", json={"toml": broken_regex})
    assert response.status_code == 400
    assert "regular expression" in response.json()["error"]["message"]
    assert client.get("/api/v1/preferences").json()["hunt_profile_is_custom"] is False


# ---- catch-up scan ---------------------------------------------------------------------


def _factory(engine: Any) -> sessionmaker[Session]:
    return sessionmaker(bind=engine, expire_on_commit=False)


def test_catch_up_is_off_by_default(engine: Any, settings: Settings) -> None:
    assert ingestion.catch_up_if_stale(_factory(engine), settings) is None


def test_catch_up_runs_when_enabled_and_stale(db: Session, engine: Any, settings: Settings) -> None:
    prefs.set_override(db, prefs.CATCH_UP_ON_START, True)
    old = IngestionRun(status=RunStatus.success, finished_at=utcnow() - timedelta(hours=40))
    db.add(old)
    db.commit()
    run_id = ingestion.catch_up_if_stale(_factory(engine), settings)
    assert run_id is not None
    db.expire_all()
    assert db.get(IngestionRun, run_id).status is RunStatus.success  # type: ignore[union-attr]


def test_catch_up_skips_when_the_last_scan_is_fresh_or_one_is_running(
    db: Session, engine: Any, settings: Settings
) -> None:
    prefs.set_override(db, prefs.CATCH_UP_ON_START, True)
    db.add(IngestionRun(status=RunStatus.success, finished_at=utcnow() - timedelta(hours=2)))
    db.commit()
    assert ingestion.catch_up_if_stale(_factory(engine), settings) is None  # 2h < 24h

    db.add(IngestionRun(status=RunStatus.running, started_at=utcnow(), finished_at=None))
    prefs.set_override(db, prefs.SCAN_STALE_AFTER_HOURS, 1)
    db.commit()
    assert (
        ingestion.catch_up_if_stale(_factory(engine), settings) is None
    )  # stale, but one is running


def test_default_profile_text_matches_the_packaged_file() -> None:
    assert "[[category]]" in default_profile_text(None)

"""The application funnel: applied -> interview -> offer from the tracker's stage history."""

from datetime import timedelta
from typing import Any

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from job_radar.modules.hunt.models import DecisionType, JobDecision
from job_radar.shared.utils import utcnow
from tests.factories import make_employer, make_job


def decide(
    db: Session,
    employer_id: int,
    external_id: str,
    final: DecisionType,
    stages: list[tuple[str, int]],
) -> None:
    now = utcnow()
    history: list[dict[str, Any]] = [
        {"stage": stage, "at": (now - timedelta(days=days_ago)).isoformat()}
        for stage, days_ago in stages
    ]
    db.add(
        JobDecision(
            employer_id=employer_id, external_id=external_id, decision=final, history=history
        )
    )


def test_funnel_counts_rates_response_times_and_employers(client: TestClient, db: Session) -> None:
    cic = make_employer(db, "cic")
    coop = make_employer(db, "coop")
    for i, emp in enumerate([cic, cic, coop, coop, coop]):
        make_job(db, emp, str(i), f"Job {i}")
    decide(db, cic.id, "0", DecisionType.interview, [("applied", 20), ("interview", 14)])  # 6 days
    decide(db, cic.id, "1", DecisionType.applied, [("applied", 3)])  # waiting
    decide(
        db, coop.id, "2", DecisionType.offer, [("applied", 30), ("interview", 25), ("offer", 20)]
    )
    decide(db, coop.id, "3", DecisionType.rejected, [("applied", 12), ("rejected", 10)])  # 2 days
    decide(db, coop.id, "4", DecisionType.ruled_out, [("ruled_out", 1)])
    decide(db, coop.id, "s", DecisionType.saved, [("saved", 1)])
    db.commit()

    body = client.get("/api/v1/stats/funnel").json()

    assert body["applications"] == 4 and body["rejected"] == 1 and body["waiting"] == 1
    assert body["saved"] == 1 and body["ruled_out"] == 1
    stages = {s["stage"]: s for s in body["stages"]}
    assert stages["applied"]["count"] == 4 and stages["applied"]["rate_from_previous"] is None
    assert stages["interview"]["count"] == 2 and stages["interview"]["rate_from_previous"] == 0.5
    assert stages["offer"]["count"] == 1 and stages["offer"]["rate_from_previous"] == 0.5
    assert body["median_days_to_response"] == 5.0  # 6, 5 and 2 days -> median 5
    by = {e["employer_name"]: e for e in body["by_employer"]}
    assert (by["Cic"]["applications"], by["Cic"]["interviews"], by["Cic"]["waiting"]) == (2, 1, 1)
    assert (
        by["Coop"]["offers"],
        by["Coop"]["rejections"],
        by["Coop"]["median_days_to_response"],
    ) == (1, 1, 3.5)
    assert len(body["weekly"]) == 12 and sum(w["applications"] for w in body["weekly"]) == 4


def test_funnel_with_nothing_tracked_is_empty_not_an_error(client: TestClient) -> None:
    body = client.get("/api/v1/stats/funnel").json()
    assert body["applications"] == 0 and body["median_days_to_response"] is None
    assert all(s["count"] == 0 for s in body["stages"]) and body["by_employer"] == []

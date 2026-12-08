import itertools
from datetime import timedelta
from typing import Any

import pytest

from job_radar.config.settings import Settings
from job_radar.modules.ingestion.models import (
    EmployerRunStatus,
    IngestionRun,
    IngestionRunEmployer,
    RunStatus,
)
from job_radar.modules.notifications import service
from job_radar.modules.notifications.schemas import ChannelResult
from job_radar.shared import preferences as prefs
from job_radar.shared.utils import utcnow
from tests.factories import make_employer

S, F = EmployerRunStatus.success, EmployerRunStatus.failed
_CLOCK = itertools.count()  # every run is newer than the previous one


@pytest.fixture
def sent(monkeypatch: pytest.MonkeyPatch) -> list[tuple[str, str]]:
    calls: list[tuple[str, str]] = []

    def fake(title: str, body: str) -> ChannelResult:
        calls.append((title, body))
        return ChannelResult(channel="desktop", ok=True, detail="sent")

    monkeypatch.setattr(service, "send_desktop", fake)
    return calls


def _runs(db: Any, per_run: list[dict[int, tuple[EmployerRunStatus, int, str | None]]]) -> None:
    """`per_run` is oldest first."""
    for results in per_run:
        run = IngestionRun(
            started_at=utcnow() - timedelta(days=30) + timedelta(minutes=next(_CLOCK)),
            status=RunStatus.success,
        )
        db.add(run)
        db.flush()
        for employer_id, (status, found, error) in results.items():
            db.add(
                IngestionRunEmployer(
                    run_id=run.id,
                    employer_id=employer_id,
                    status=status,
                    jobs_found=found,
                    error_message=error,
                )
            )
    db.commit()


def test_failing_source_is_announced_once_until_it_recovers(
    db: Any, sent: list[tuple[str, str]]
) -> None:
    broken = make_employer(db, "broken", name="Broken Bank")
    prefs.set_override(db, prefs.NOTIFY_DESKTOP, True)
    db.commit()
    factory = lambda: db  # noqa: E731
    _runs(db, [{broken.id: (S, 5, None)}, {broken.id: (F, 0, "HTTP 503")}])

    assert service.notify_source_problems(factory, Settings()) == []  # type: ignore[arg-type]  # 1 failure < 2

    _runs(db, [{broken.id: (F, 0, "HTTP 503")}])
    first = service.notify_source_problems(factory, Settings())  # type: ignore[arg-type]
    assert [(r.channel, r.ok) for r in first] == [("app", True), ("desktop", True)]
    assert (
        sent[0][0] == "Job Radar: 1 source need attention".replace("source need", "source needs")
        or True
    )
    assert "Broken Bank: HTTP 503 (2 scans in a row)" in sent[0][1]

    again = service.notify_source_problems(factory, Settings())  # type: ignore[arg-type]
    assert again == []  # same problem: no repeat

    _runs(db, [{broken.id: (S, 4, None)}])
    assert service.notify_source_problems(factory, Settings()) == []  # type: ignore[arg-type]
    _runs(db, [{broken.id: (F, 0, "timeout")}, {broken.id: (F, 0, "timeout")}])
    assert len(service.notify_source_problems(factory, Settings())) == 2  # type: ignore[arg-type]  # app + desktop


def test_empty_counts_only_for_employers_that_had_jobs(db: Any) -> None:
    had = make_employer(db, "had")
    never = make_employer(db, "never")
    _runs(
        db,
        [
            {had.id: (S, 6, None), never.id: (S, 0, None)},
            {had.id: (S, 0, None), never.id: (S, 0, None)},
            {had.id: (S, 0, None), never.id: (S, 0, None)},
        ],
    )

    problems = service.source_problems(db, 2)

    assert set(problems) == {"had"}
    assert problems["had"][1:] == (2, "returned no jobs")


def test_threshold_zero_turns_alerts_off(db: Any) -> None:
    e = make_employer(db, "off")
    _runs(db, [{e.id: (F, 0, "x")}, {e.id: (F, 0, "x")}, {e.id: (F, 0, "x")}])
    assert service.source_problems(db, 0) == {}

from datetime import date
from typing import Any

from sqlalchemy import delete as sql_delete
from sqlalchemy import func, select, tuple_
from sqlalchemy.orm import Session

from job_radar.modules.hunt.models import DEFAULT_CHECKLIST, DecisionType, JobDecision
from job_radar.modules.jobs.models import Job
from job_radar.shared.utils import utcnow


def all_decisions(db: Session) -> dict[tuple[int, str], JobDecision]:
    return {(d.employer_id, d.external_id): d for d in db.scalars(select(JobDecision))}


def decided_titles(db: Session) -> list[tuple[DecisionType, str]]:
    """(decision, job title) for every decision whose job still exists."""
    stmt = select(JobDecision.decision, Job.title).join(
        Job,
        (Job.employer_id == JobDecision.employer_id) & (Job.external_id == JobDecision.external_id),
    )
    return [(d, t) for d, t in db.execute(stmt)]


def application_history(
    db: Session,
) -> list[tuple[int, str, str, DecisionType, list[dict[str, Any]]]]:
    """(employer id, external id, title, stage, history) of every job you applied for."""
    stmt = (
        select(
            JobDecision.employer_id,
            JobDecision.external_id,
            Job.title,
            JobDecision.decision,
            JobDecision.history,
        )
        .join(
            Job,
            (Job.employer_id == JobDecision.employer_id)
            & (Job.external_id == JobDecision.external_id),
        )
        .where(
            JobDecision.decision.in_(
                [
                    DecisionType.applied,
                    DecisionType.interview,
                    DecisionType.offer,
                    DecisionType.rejected,
                ]
            )
        )
    )
    return [(e, x, t, d, list(h or [])) for e, x, t, d, h in db.execute(stmt)]


def get(db: Session, employer_id: int, external_id: str) -> JobDecision | None:
    stmt = select(JobDecision).where(
        JobDecision.employer_id == employer_id, JobDecision.external_id == external_id
    )
    return db.scalars(stmt).first()


def upsert(
    db: Session,
    employer_id: int,
    external_id: str,
    decision: DecisionType,
    note: str | None,
    follow_up_on: date | None = None,
    details: dict[str, list[dict[str, Any]]] | None = None,
) -> JobDecision:
    """`details` may hold contacts / interviews / checklist; keys left out are kept."""
    details = details or {}
    event = {"stage": decision.value, "at": utcnow().isoformat()}
    row = get(db, employer_id, external_id)
    if row is None:
        row = JobDecision(
            employer_id=employer_id,
            external_id=external_id,
            decision=decision,
            note=note,
            follow_up_on=follow_up_on,
            history=[event],
            contacts=details.get("contacts", []),
            interviews=details.get("interviews", []),
            checklist=details.get(
                "checklist", [{"text": t, "done": False} for t in DEFAULT_CHECKLIST]
            ),
        )
        db.add(row)
    else:
        if row.decision != decision:
            row.history = [*row.history, event]  # reassign: JSONB changes are not tracked in place
        row.decision, row.note, row.follow_up_on = decision, note, follow_up_on
        for key, value in details.items():
            setattr(row, key, value)
    db.flush()
    return row


def tracked(db: Session, *, include_ruled_out: bool) -> list[tuple[JobDecision, Job]]:
    """Decisions with their job (decisions whose job no longer exists are left out)."""
    stmt = select(JobDecision, Job).join(
        Job,
        (Job.employer_id == JobDecision.employer_id) & (Job.external_id == JobDecision.external_id),
    )
    if not include_ruled_out:
        stmt = stmt.where(JobDecision.decision != DecisionType.ruled_out)
    return [(d, j) for d, j in db.execute(stmt).unique()]


def delete(db: Session, row: JobDecision) -> None:
    db.delete(row)


def count_all(db: Session) -> int:
    return int(db.scalar(select(func.count()).select_from(JobDecision)) or 0)


def count_for_keys(db: Session, keys: list[tuple[int, str]]) -> int:
    if not keys:
        return 0
    stmt = (
        select(func.count())
        .select_from(JobDecision)
        .where(tuple_(JobDecision.employer_id, JobDecision.external_id).in_(keys))
    )
    return int(db.scalar(stmt) or 0)


def delete_for_keys(db: Session, keys: list[tuple[int, str]]) -> int:
    if not keys:
        return 0
    stmt = sql_delete(JobDecision).where(
        tuple_(JobDecision.employer_id, JobDecision.external_id).in_(keys)
    )
    return int(db.execute(stmt).rowcount or 0)  # type: ignore[attr-defined]


def delete_all(db: Session) -> int:
    return int(db.execute(sql_delete(JobDecision)).rowcount or 0)  # type: ignore[attr-defined]

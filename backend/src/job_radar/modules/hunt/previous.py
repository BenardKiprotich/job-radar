"""Spots a posting that looks like one you already applied to (a repost of the same role)."""

import re
from dataclasses import dataclass
from datetime import date, datetime
from typing import Any

from job_radar.modules.hunt.models import DecisionType

# Stages that mean you really went for the job (saving or ruling out does not count).
APPLIED_STAGES = (
    DecisionType.applied,
    DecisionType.interview,
    DecisionType.offer,
    DecisionType.rejected,
)


@dataclass(frozen=True)
class Prior:
    """One earlier application: where it got to, and when."""

    employer_id: int
    external_id: str
    title: str
    stage: DecisionType
    applied_on: date | None
    updated_on: date | None


def _tokens(title: str) -> frozenset[str]:
    # Words only: requisition numbers and punctuation must not make two titles look different.
    words = re.findall(r"[a-z]+", title.lower())
    return frozenset(w for w in words if w not in {"and", "the", "of", "for", "a", "an", "to"})


def similar_titles(a: str, b: str) -> bool:
    ta, tb = _tokens(a), _tokens(b)
    if not ta or not tb:
        return False
    return len(ta & tb) / len(ta | tb) >= 0.7


def _day(value: Any) -> date | None:
    try:
        return datetime.fromisoformat(str(value)).date()
    except (TypeError, ValueError):
        return None


def build_prior(
    employer_id: int,
    external_id: str,
    title: str,
    stage: DecisionType,
    history: list[dict[str, Any]],
) -> Prior:
    applied = next((e for e in history if e.get("stage") == DecisionType.applied.value), None)
    return Prior(
        employer_id=employer_id,
        external_id=external_id,
        title=title,
        stage=stage,
        applied_on=_day(applied.get("at")) if applied else None,
        updated_on=_day(history[-1].get("at")) if history else None,
    )


def find_prior(priors: list[Prior], employer_id: int, external_id: str, title: str) -> Prior | None:
    """The most recent earlier application at this employer with a near-identical title."""
    hits = [
        p
        for p in priors
        if p.employer_id == employer_id
        and p.external_id != external_id
        and similar_titles(p.title, title)
    ]
    return max(hits, key=lambda p: p.updated_on or date.min, default=None)

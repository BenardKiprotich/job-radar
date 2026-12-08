"""Matches a posting's skills against the text of your CV (keyword overlap, no AI)."""

import re
from collections.abc import Mapping, Sequence

Patterns = Mapping[str, Sequence[re.Pattern[str]]]
REQUIRED_WEIGHT, ADVANTAGE_WEIGHT = 1.0, 0.5
MIN_SKILLS_FOR_SCORE = 2  # one skill matching says nothing: "100%" would mislead


def cv_skills(cv_text: str, catalog: Patterns) -> frozenset[str]:
    """Skills of the catalog that the CV mentions."""
    return frozenset(
        name for name, patterns in catalog.items() if any(p.search(cv_text) for p in patterns)
    )


def match(
    job_skills: Sequence[tuple[str, str]], have: frozenset[str]
) -> tuple[int | None, list[str], list[str]]:
    """(score 0-100 or None, skills in both, skills only in the posting).

    `job_skills` are (name, "required" | "advantage"). Required skills weigh twice a nice-to-have.
    The score is None when the posting names fewer than two known skills (too little to judge).
    """
    if not job_skills:
        return None, [], []
    weights = {n: REQUIRED_WEIGHT if lv == "required" else ADVANTAGE_WEIGHT for n, lv in job_skills}
    total = sum(weights.values())
    got = sum(w for n, w in weights.items() if n in have)
    ordered = sorted(job_skills, key=lambda s: (s[1] != "required", s[0]))
    matched = [n for n, _ in ordered if n in have]
    missing = [n for n, _ in ordered if n not in have]
    score = round(100 * got / total) if len(job_skills) >= MIN_SKILLS_FOR_SCORE else None
    return score, matched, missing

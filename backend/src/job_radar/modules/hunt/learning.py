"""Nudges the ranking using your past decisions. A transparent heuristic, not a model.

A live job whose title shares at least two significant words with a job you ruled out loses
points; one similar to a job you saved or applied to gains some. Every adjustment is
explained in the job's `reasons`, and jobs you have decided on yourself are never adjusted.
"""

import re

from job_radar.modules.hunt.models import LIKED, DecisionType

PENALTY = 15
BOOST = 8
MIN_SHARED_WORDS = 2

_WORD = re.compile(r"[a-z][a-z+#.]{1,}")
# Words that appear in most titles and say nothing about the kind of work.
_NOISE = frozenset(
    [
        "and",
        "the",
        "for",
        "with",
        "of",
        "in",
        "at",
        "to",
        "a",
        "an",
        "senior",
        "junior",
        "lead",
        "principal",
        "associate",
        "assistant",
        "head",
        "chief",
        "officer",
        "manager",
        "specialist",
        "executive",
        "intern",
        "ii",
        "iii",
        "iv",
        "i",
    ]
)


def title_words(title: str) -> frozenset[str]:
    return frozenset(w for w in _WORD.findall(title.lower()) if w not in _NOISE)


def similar(a: frozenset[str], b: frozenset[str]) -> bool:
    """Same kind of role: >=2 shared words, or an identical (shorter) set of words."""
    if not a or not b:
        return False
    shared = len(a & b)
    return shared >= MIN_SHARED_WORDS or (shared > 0 and a == b)


class Taste:
    def __init__(self, ruled_out: list[str], liked: list[str]) -> None:
        self._ruled_out = [(t, title_words(t)) for t in ruled_out]
        self._liked = [(t, title_words(t)) for t in liked]

    def __bool__(self) -> bool:
        return bool(self._ruled_out or self._liked)

    def adjust(self, title: str) -> tuple[int, list[str]]:
        """Returns (score delta, reasons) for a live job title."""
        words = title_words(title)
        delta, reasons = 0, []
        out = next((t for t, w in self._ruled_out if similar(words, w)), None)
        if out is not None:
            delta -= PENALTY
            reasons.append(f"Similar to a job you ruled out (“{out}”)")
        liked = next((t for t, w in self._liked if similar(words, w)), None)
        if liked is not None:
            delta += BOOST
            reasons.append(f"Similar to a job you saved or applied to (“{liked}”)")
        return delta, reasons


def taste_from(rows: list[tuple[DecisionType, str]]) -> Taste:
    ruled = [t for d, t in rows if d == DecisionType.ruled_out]
    liked = [t for d, t in rows if d in LIKED]
    return Taste(ruled, liked)

"""Counts how many postings mention each skill, and whether as a requirement or a nice-to-have.

Pure functions over (title, description) pairs so the rules are easy to test. The split is a
sentence-level heuristic: a mention inside a sentence (or under a short heading) that says
"added advantage", "preferred", "nice to have" ... is an *advantage* mention; anything else
(including a skill in the job title) is a *required / stated* mention.
"""

import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass

Patterns = Mapping[str, Sequence[re.Pattern[str]]]

_SENTENCES = re.compile(r"(?<=[.!?])\s+|[\n\r]+|•|;")
_SECTION_HEADING = re.compile(
    r"(?i)^\W*(key )?(responsibilit|requirement|qualification|dut(y|ies)|about|skills?\b|"
    r"experience|competenc|education|what you)"
)
_MAX_HEADING_LENGTH = 80


@dataclass
class SkillTally:
    required: int = 0
    advantage: int = 0

    @property
    def total(self) -> int:
        return self.required + self.advantage


def classify_mentions(
    title: str,
    description: str,
    catalog: Patterns,
    advantage: Sequence[re.Pattern[str]],
) -> dict[str, str]:
    """{skill: "required" | "advantage"} for one posting; skills it never mentions are absent."""
    found: dict[str, str] = {}
    for skill, patterns in catalog.items():
        if any(p.search(title) for p in patterns):
            found[skill] = "required"  # in the title: the role itself is about it

    in_advantage_block = False
    for raw in _SENTENCES.split(description):
        sentence = raw.strip()
        if not sentence:
            continue
        is_advantage_sentence = any(p.search(sentence) for p in advantage)
        is_heading = len(sentence) <= _MAX_HEADING_LENGTH and not sentence.endswith(".")
        if is_heading and is_advantage_sentence:
            in_advantage_block = True  # "Added advantage:" followed by bullets
            continue
        if is_heading and _SECTION_HEADING.search(sentence):
            in_advantage_block = False
        level = "advantage" if (is_advantage_sentence or in_advantage_block) else "required"
        for skill, patterns in catalog.items():
            mentioned = any(p.search(sentence) for p in patterns)
            if mentioned and found.get(skill) != "required":  # one required mention is enough
                found[skill] = level
    return found


def tally(
    jobs: Sequence[tuple[str, str]],
    catalog: Patterns,
    advantage: Sequence[re.Pattern[str]],
) -> dict[str, SkillTally]:
    result: dict[str, SkillTally] = {}
    for title, description in jobs:
        for skill, level in classify_mentions(title, description, catalog, advantage).items():
            entry = result.setdefault(skill, SkillTally())
            if level == "required":
                entry.required += 1
            else:
                entry.advantage += 1
    return result


def extra_keyword_patterns(
    keywords: Sequence[str], existing: Patterns
) -> dict[str, list[re.Pattern[str]]]:
    """Whole-word patterns for user-configured keywords that the catalog does not already have."""
    known = {name.lower() for name in existing}
    out: dict[str, list[re.Pattern[str]]] = {}
    for keyword in keywords:
        cleaned = keyword.strip()
        if cleaned and cleaned.lower() not in known:
            out[cleaned] = [
                re.compile(rf"(?<![A-Za-z0-9]){re.escape(cleaned)}(?![A-Za-z0-9])", re.IGNORECASE)
            ]
    return out

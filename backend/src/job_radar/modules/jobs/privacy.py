"""Spots adverts that ask for sensitive personal data, so you can decide before you apply.

Pure text rules, no model. They only look at the advert, so a form that asks for your ID number
later (as AAA Growers' portal did) is not visible here: record that on the employer instead, with
`"sensitive_application": ["ID number", "payslip"]` in its selector_config, and it is shown on
every job of that employer.
"""

import re
from dataclasses import dataclass
from typing import Literal

Severity = Literal["high", "medium"]

_ASK = r"(?:provide|state|indicate|specify|include|attach|submit|enclose|upload|send|copy of|copies of)"
_GAP = r"(?:\s+\w+){0,4}?\s+"
_LONG_GAP = r"(?:\s+\w+){0,8}?\s+"  # "attach a copy of your ID and your latest payslip"

# (kind, label, severity, pattern). Patterns need a request cue so that an equal-opportunity
# sentence ("regardless of gender") or a travel requirement ("valid passport") is not flagged.
RULES: list[tuple[str, str, Severity, re.Pattern[str]]] = [
    (
        "national_id",
        "National ID or identity number",
        "high",
        re.compile(
            rf"\b(?:national\s+id|identity\s+(?:card|number|document)|id\s+(?:number|no\.?|card|copy)|"
            rf"{_ASK}{_GAP}(?:national\s+)?id\b)",
            re.IGNORECASE,
        ),
    ),
    (
        "passport",
        "Passport copy or number",
        "high",
        re.compile(
            rf"\b(?:passport\s+(?:copy|number|no\.?)|{_ASK}{_GAP}passport\b(?![\s-]*size)(?!\s+photo))",
            re.IGNORECASE,
        ),
    ),
    (
        "payslip",
        "Payslip, salary slip or bank statement",
        "high",
        re.compile(
            rf"\b(?:{_ASK}{_LONG_GAP}(?:pay\s?slips?|salary\s+slips?|bank\s+statements?)\b|"
            rf"(?:pay\s?slips?|salary\s+slips?)\s+(?:copy|copies)\b|last\s+drawn\s+salary)",
            re.IGNORECASE,
        ),
    ),
    (
        "salary_history",
        "Current or expected salary",
        "medium",
        re.compile(
            rf"\b(?:current\s+(?:salary|remuneration|pay)|salary\s+expectations?|"
            rf"expected\s+(?:salary|remuneration)|{_ASK}{_GAP}(?:current|expected)\s+salary)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "gender",
        "Gender",
        "high",
        re.compile(
            rf"\b(?:{_ASK}{_GAP}(?:gender|sex)\b|(?:gender|sex)\s*[:\-]\s*\S|male\s*(?:/|or)\s*female)",
            re.IGNORECASE,
        ),
    ),
    (
        "personal_details",
        "Age, date of birth, marital status, religion or ethnicity",
        "high",
        re.compile(
            rf"\b(?:{_ASK}{_GAP}(?:age|date\s+of\s+birth|dob|marital\s+status|religion|tribe|ethnic\w*)\b|"
            rf"(?:marital\s+status|religion|tribe|date\s+of\s+birth)\s*[:\-]\s*\S)",
            re.IGNORECASE,
        ),
    ),
    (
        "photo",
        "Photograph",
        "medium",
        re.compile(
            r"\b(?:passport[\s-]?size[d]?\s+photo\w*|recent\s+photo\w*|your\s+photo\w*)",
            re.IGNORECASE,
        ),
    ),
    (
        "medical",
        "Medical or pregnancy information",
        "high",
        re.compile(
            rf"\b(?:{_ASK}{_GAP}(?:hiv|pregnan\w+|medical\s+(?:report|history))\b)", re.IGNORECASE
        ),
    ),
    (
        "statutory_numbers",
        "KRA PIN, NSSF, SHA/NHIF or HELB numbers",
        "medium",
        re.compile(
            r"\b(?:kra\s+pin|nssf\s+(?:number|no)|n?hif\s+(?:number|no)|sha\s+number|helb)\b",
            re.IGNORECASE,
        ),
    ),
]


_NEGATION = re.compile(
    r"\b(?:do\s+not|don't|dont|never|not\s+to|avoid|refrain|should\s+not|must\s+not|no\s+need)\b",
    re.IGNORECASE,
)


_WARNING = re.compile(
    r"scam|fraud|red\s+flags?|be\s+wary|never\s+ask|will\s+never|do\s+not\s+(?:provide|send|share)|"
    r"phishing|impersonat",
    re.IGNORECASE,
)


def _in_warning(text: str, start: int, end: int) -> bool:
    """True inside a passage warning candidates about fraud ("we will never ask for your ID")."""
    return bool(_WARNING.search(text[max(0, start - 500) : end + 400]))


def _negated(text: str, start: int) -> bool:
    """True when the sentence says not to send it ("please do not include copies of ID")."""
    sentence_start = max(text.rfind(".", 0, start), text.rfind("\n", 0, start)) + 1
    return bool(_NEGATION.search(text[max(sentence_start, start - 160) : start]))


@dataclass(frozen=True)
class Flag:
    kind: str
    label: str
    severity: Severity
    source: Literal["advert", "employer"]
    snippet: str


def _snippet(text: str, start: int, end: int) -> str:
    left, right = max(0, start - 50), min(len(text), end + 60)
    return (
        ("..." if left else "")
        + " ".join(text[left:right].split())
        + ("..." if right < len(text) else "")
    )


def find_flags(text: str, employer_notes: list[str] | None = None) -> list[Flag]:
    """One flag per kind found in the advert (first occurrence), then the employer's own notes."""
    flags: list[Flag] = []
    for kind, label, severity, pattern in RULES:
        match = next(
            (
                m
                for m in pattern.finditer(text)
                if not _negated(text, m.start()) and not _in_warning(text, m.start(), m.end())
            ),
            None,
        )
        if match:
            flags.append(
                Flag(kind, label, severity, "advert", _snippet(text, match.start(), match.end()))
            )
    for note in employer_notes or []:
        if str(note).strip():
            flags.append(
                Flag(
                    "employer_note",
                    str(note).strip(),
                    "high",
                    "employer",
                    "Recorded by you for this employer.",
                )
            )
    return flags

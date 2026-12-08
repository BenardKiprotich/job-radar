"""How much experience a posting asks for, and how senior it is (pure functions).

Only explicit statements count: "at least 5 years' experience", "3-5 years relevant experience",
or seniority words in the title. Nothing is guessed from the employer or the pay grade.
"""

import re
from typing import Literal

Seniority = Literal["entry", "mid", "senior", "not stated"]

_YEARS = re.compile(
    r"(?<![\d.])(?P<low>\d{1,2})\s*(?:\+|plus)?(?:\s*(?:-|\u2013|to)\s*(?P<high>\d{1,2}))?"
    r"\s*(?:\+\s*)?years?\b"
)
_ENTRY_TITLE = re.compile(
    r"(?i)\b(intern|internship|graduate|trainee|junior|jr\.?|entry[- ]level|attach[e\u00e9]e?)\b"
)
_SENIOR_TITLE = re.compile(
    r"(?i)\b(senior|sr\.?|lead|principal|head|director|chief|vp|vice president|"
    r"architect|manager)\b"
)
_MAX_YEARS = 25
_WORD_NUMBERS = {
    "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8,
    "nine": 9, "ten": 10, "twelve": 12, "fifteen": 15,
}  # fmt: skip
# "Three (3)" -> "3", "five (5)" -> "5", then bare number words ("five years") -> digits.
_PAREN_NUMBER = re.compile(r"(?i)\b[a-z]+\s*\((\d{1,2})\)")
_NUMBER_WORD = re.compile(
    r"(?i)\b(" + "|".join(_WORD_NUMBERS) + r")\b(?=\s*(?:\+|-|to|\u2013|years?\b))"
)


def _digits(text: str) -> str:
    text = _PAREN_NUMBER.sub(r"\1", text)
    return _NUMBER_WORD.sub(lambda m: str(_WORD_NUMBERS[m.group(1).lower()]), text)


_NEAR = 70  # "experience" must be this close to the number


def experience_years(text: str) -> int | None:
    """The largest minimum number of years of experience the text asks for."""
    best: int | None = None
    text = _digits(text)
    for match in _YEARS.finditer(text):
        low = int(match.group("low"))
        if not 1 <= low <= _MAX_YEARS:
            continue
        around = text[max(0, match.start() - _NEAR) : match.end() + _NEAR].lower()
        if "experience" not in around and "experienced" not in around:
            continue
        best = low if best is None else max(best, low)
    return best


def seniority(title: str, years: int | None) -> Seniority:
    """From the stated years when there are any, else from the title's seniority words."""
    if years is not None:
        return "entry" if years <= 2 else "mid" if years <= 5 else "senior"
    entry, senior = bool(_ENTRY_TITLE.search(title)), bool(_SENIOR_TITLE.search(title))
    if entry and not senior:
        return "entry"
    if senior and not entry:
        return "senior"
    return "not stated"

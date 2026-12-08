"""The cover letter: a model drafts it from your own CV lines, and code checks the draft.

The model sees only the job, the lines of your CV chosen for it and how long you have worked. A
draft is rejected, and a plain template used instead, if it contains a number or a capitalised
name (a tool, a company) that your CV, the job title or the employer does not contain. So a
letter can be weaker than you would write it, but it cannot claim something you do not have.
"""

import re
from collections.abc import Sequence

from job_radar.modules.ai.provider import AiProvider, AiUnavailableError
from job_radar.modules.apply.cvdoc import CvDoc

SYSTEM = (
    "You write a short cover letter for a job application, in the first person, plain and "
    "specific. Use ONLY the facts in CANDIDATE EVIDENCE. Never add a number, tool, employer, "
    "qualification or result that is not written there. Never mention salary. No flattery or "
    "cliches. Write exactly three short paragraphs separated by a blank line: first the role "
    "applied for and who the candidate is; second the two or three pieces of evidence most "
    "relevant to the job; third one sentence offering to discuss. Under 180 words. No greeting, "
    "no sign-off, no headings, no lists."
)
_NUMBER = re.compile(r"\d[\d,.]*\+?")
_CAPITALISED = re.compile(r"\b[A-Z][A-Za-z0-9+#.\-/]{2,}\b")
_ALLOWED = {"dear", "hiring", "team", "yours", "sincerely", "nairobi", "kenya", "thank", "kindly"}


def _words(text: str) -> set[str]:
    return {w.lower().strip(".,-/") for w in re.findall(r"[A-Za-z0-9+#.\-/]+", text)}


def violations(letter: str, cv_text: str, job_title: str, employer: str, name: str) -> list[str]:
    """What in the letter is not backed by your CV (empty when it is safe to use)."""
    known = _words(cv_text) | _words(job_title) | _words(employer) | _words(name) | _ALLOWED
    cv_lower = cv_text.lower()
    found: list[str] = []
    for number in _NUMBER.findall(letter):
        if number.strip(".,") not in cv_text:
            found.append(f"number {number.strip('.,')}")
    for sentence in re.split(r"(?<=[.!?])\s+", letter):
        for index, word in enumerate(_CAPITALISED.findall(sentence)):
            plain = word.strip(".,-/").lower()
            first = sentence.lstrip().startswith(word) and index == 0
            if not first and plain not in known and plain not in cv_lower:
                found.append(f"term {word}")
    return list(dict.fromkeys(found))


def template(doc: CvDoc, employer: str, job_title: str, evidence: Sequence[str]) -> list[str]:
    """A plain letter built only from your own words: used when no model is available or its
    draft contained something your CV does not."""
    if doc.roles:
        since = re.split(r"\s*[-\u2013\u2014]\s*", doc.roles[0].dates)[0].strip()
        current = f"{doc.roles[0].title.replace(' | ', ' at ')} (since {since})"
    else:
        current = "an engineer"
    return [
        f"I am writing to apply for the {job_title} position at {employer}. I currently work as "
        f"{current}.",
        "The parts of my experience that best match this role:",
        *[f"• {line}" for line in evidence],
        "I would welcome the opportunity to discuss how this experience can support your team. "
        "Thank you for your time and consideration.",
    ]


def draft(
    provider: AiProvider,
    doc: CvDoc,
    employer: str,
    job_title: str,
    requirements: Sequence[str],
    evidence: Sequence[str],
    experience: str | None,
) -> list[str] | None:
    """The model's three paragraphs, or None when it is unavailable or returns nothing usable."""
    prompt = (
        f"JOB: {job_title} at {employer}\n"
        f"WHAT THE JOB ASKS FOR:\n" + "\n".join(f"- {r}" for r in requirements[:8]) + "\n\n"
        f"CANDIDATE: {doc.name}\nCANDIDATE EVIDENCE (the only facts you may use):\n"
        + "\n".join(f"- {e}" for e in evidence)
        + (f"\nTIME WORKED: {experience}" if experience else "")
    )
    try:
        # Plain text, not constrained JSON: a small model loops when a schema forces long fields.
        text = "".join(
            provider.chat_stream(
                [{"role": "system", "content": SYSTEM}, {"role": "user", "content": prompt}]
            )
        )
    except AiUnavailableError:
        return None
    paragraphs = [" ".join(p.split()) for p in re.split(r"\n\s*\n", text) if p.strip()]
    return (
        paragraphs[:4]
        if len(paragraphs) >= 3 and all(len(p) >= 20 for p in paragraphs[:3])
        else None
    )

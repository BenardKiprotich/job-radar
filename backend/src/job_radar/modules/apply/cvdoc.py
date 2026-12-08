"""Reads the saved CV text into sections, roles and bullets.

Everything the tailored CV shows is copied from this text: nothing is rewritten or invented.
It expects the layout of the CV saved in Settings: a name, a headline, a contact line, then
ALL-CAPS section headings; a role is a "Title | Employer" line followed by a dates line and
"•" bullets.
"""

import re
from dataclasses import dataclass, field

_HEADING = re.compile(r"^[A-Z][A-Z &/,-]{2,}$")
_DATES = re.compile(
    r"^(?:[A-Za-z]{3,9}\s+)?\d{4}\s*[-\u2013\u2014]\s*(?:(?:[A-Za-z]{3,9}\s+)?\d{4}|Present|Current)$"
)
_BULLET = re.compile(r"^[\u2022\u25cf\u25aa*-]\s*")


@dataclass
class Role:
    title: str  # "Automation Engineer | Example Bank Ltd"
    dates: str
    bullets: list[str] = field(default_factory=list)


@dataclass
class CvDoc:
    name: str
    headline: str
    contact: str
    profile: str
    skills: list[str]
    roles: list[Role]
    education: list[
        tuple[str, str]
    ]  # ("BSc Computer Science | Example University", "2016 to 2022")
    certifications: list[str]


class CvFormatError(ValueError):
    pass


def _sections(lines: list[str]) -> tuple[list[str], dict[str, list[str]]]:
    """The first three non-empty lines are the name, headline and contact line (the name is
    ALL CAPS too, so it must not be read as a heading); the rest is split at ALL-CAPS headings."""
    head: list[str] = []
    sections: dict[str, list[str]] = {}
    current: list[str] | None = None
    for raw in lines:
        line = raw.strip()
        if len(head) < 3:
            if line:
                head.append(line)
        elif _HEADING.match(line):
            current = sections.setdefault(line, [])
        elif current is not None:
            current.append(line)
    return head, sections


def _bullets(lines: list[str]) -> list[str]:
    return [_BULLET.sub("", ln).strip() for ln in lines if ln and _BULLET.match(ln)]


def parse(cv_text: str) -> CvDoc:
    head, sections = _sections(cv_text.splitlines())
    if len(head) < 3 or "PROFESSIONAL EXPERIENCE" not in sections:
        raise CvFormatError(
            "The saved CV is not in the expected layout (name, headline, contact line, then "
            "headings such as PROFESSIONAL EXPERIENCE)."
        )
    roles: list[Role] = []
    current: Role | None = None
    pending_title = ""
    for line in sections["PROFESSIONAL EXPERIENCE"]:
        if not line:
            continue
        if _DATES.match(line) and pending_title:
            current = Role(pending_title, line)
            roles.append(current)
            pending_title = ""
        elif _BULLET.match(line):
            if current is not None:
                current.bullets.append(_BULLET.sub("", line).strip())
        else:
            pending_title = line
    education: list[tuple[str, str]] = []
    title = ""
    for line in sections.get("EDUCATION", []):
        if not line:
            continue
        if _DATES.match(line) and title:
            education.append((title, line))
            title = ""
        else:
            if title:
                education.append((title, ""))
            title = line
    if title:
        education.append((title, ""))
    profile_key = next(
        (k for k in sections if k in {"PROFILE", "SUMMARY", "PROFESSIONAL SUMMARY"}), None
    )
    skills_key = next((k for k in sections if "SKILLS" in k), None)
    return CvDoc(
        name=head[0],
        headline=head[1],
        contact=head[2],
        profile=" ".join(ln for ln in sections.get(profile_key or "", []) if ln),
        skills=_bullets(sections.get(skills_key or "", [])),
        roles=roles,
        education=education,
        certifications=_bullets(sections.get("CERTIFICATIONS", [])),
    )

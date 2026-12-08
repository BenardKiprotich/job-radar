"""Turns an advert into a structured list of requirements with the local model, then checks the
answer against the advert text so an invented skill or number is dropped."""

import re
from typing import Any

from job_radar.modules.ai.provider import AiProvider
from job_radar.modules.hunt.experience import experience_years

MAX_ADVERT_CHARS = 7000
CATEGORIES = ("experience", "education", "certification", "skill", "other")

SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "requirements": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "text": {"type": "string"},
                    "kind": {"type": "string", "enum": ["mandatory", "desirable"]},
                    "category": {"type": "string", "enum": list(CATEGORIES)},
                    "skill": {"type": ["string", "null"]},
                    "years": {"type": ["integer", "null"]},
                },
                "required": ["text", "kind", "category", "skill", "years"],
            },
        },
        "degree": {"type": ["string", "null"]},
    },
    "required": ["requirements", "degree"],
}

SYSTEM = (
    'You extract requirements from a job advert. Reply as JSON with a "requirements" list and '
    '"degree".\n'
    "Every sentence of the advert that asks something of the candidate (qualification, years of "
    "experience, a skill, a certification) becomes an entry; a sentence naming several skills "
    "becomes one entry per skill. Use only what the advert says; skip duties and benefits.\n"
    'kind = "mandatory" unless the sentence says added advantage, desirable, preferred or nice '
    'to have, then "desirable".\n'
    "category = experience | education | certification | skill | other.\n"
    'skill = the single technology the entry is about (like "Java"), else null. '
    "years = the number of years stated, else null. degree = the education level asked, else null.\n"
    'Example entry: {"text":"3 years of Python experience","kind":"mandatory",'
    '"category":"skill","skill":"Python","years":3}'
)


def _norm(value: str) -> str:
    return re.sub(r"[^a-z0-9#+.]+", " ", value.lower()).strip()


def _in_advert(value: str, advert: str) -> bool:
    return _norm(value) in _norm(advert)


def _clean(raw: dict[str, Any], advert: str) -> dict[str, Any]:
    requirements: list[dict[str, Any]] = []
    seen: set[str] = set()
    for item in raw.get("requirements", []):
        if not isinstance(item, dict):
            continue
        text = str(item.get("text") or "").strip()
        key = _norm(text)
        if len(text) < 4 or key in seen:
            continue
        seen.add(key)
        category = item.get("category") if item.get("category") in CATEGORIES else "other"
        skill = item.get("skill")
        skill = skill.strip() if isinstance(skill, str) and _in_advert(skill, advert) else None
        years = item.get("years")
        stated = str(years) in re.findall(r"\d+", advert) if isinstance(years, int) else False
        requirements.append(
            {
                "text": text[:300],
                "kind": "desirable" if item.get("kind") == "desirable" else "mandatory",
                "category": category,
                "skill": skill or None,
                "years": years if isinstance(years, int) and stated and 0 < years <= 25 else None,
            }
        )
    degree = raw.get("degree")
    total = experience_years(advert)
    if total and not any(r["years"] for r in requirements):
        requirements.append(
            {
                "text": f"At least {total} years of relevant experience",
                "kind": "mandatory",
                "category": "experience",
                "skill": None,
                "years": total,
            }
        )
    return {
        "degree": degree.strip() if isinstance(degree, str) and degree.strip() else None,
        "experience_years": total,
        "requirements": requirements[:30],
    }


def extract(provider: AiProvider, title: str, description: str) -> dict[str, Any]:
    advert = f"{title}\n\n{description}"[:MAX_ADVERT_CHARS]
    raw = provider.generate_json(SYSTEM, f"JOB ADVERT:\n{advert}", SCHEMA)
    return _clean(raw, advert)

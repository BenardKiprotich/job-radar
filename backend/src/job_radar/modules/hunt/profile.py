"""Loads the job-hunt profile (profile.toml) into compiled patterns."""

import re
import tomllib
from dataclasses import dataclass
from pathlib import Path
from typing import Any

DEFAULT_PROFILE = Path(__file__).parent / "profile.toml"


def _compile(patterns: list[str]) -> list[re.Pattern[str]]:
    return [re.compile(p, re.IGNORECASE) for p in patterns]


@dataclass(frozen=True)
class Category:
    id: int
    name: str
    title: list[re.Pattern[str]]


@dataclass(frozen=True)
class Profile:
    nairobi: re.Pattern[str]
    categories: list[Category]
    priority_tech: dict[str, list[re.Pattern[str]]]
    other_tech: dict[str, list[re.Pattern[str]]]
    business_tech: dict[str, list[re.Pattern[str]]]
    advantage: list[re.Pattern[str]]
    frontend_title: list[re.Pattern[str]]
    contract_field: list[re.Pattern[str]]
    contract_text: list[re.Pattern[str]]
    remote_only: list[re.Pattern[str]]
    on_site: list[re.Pattern[str]]
    hybrid: list[re.Pattern[str]]
    permanent: list[re.Pattern[str]]
    recently_seen_days: int
    max_age_without_deadline_days: int


def load_profile(path: Path | None = None) -> Profile:
    return load_profile_text((path or DEFAULT_PROFILE).read_text(encoding="utf-8"))


def load_profile_text(text: str) -> Profile:
    """Parses and compiles profile TOML. Raises ValueError with a readable message."""
    try:
        raw = tomllib.loads(text)
        return _build(raw)
    except tomllib.TOMLDecodeError as exc:
        raise ValueError(f"not valid TOML: {exc}") from exc
    except KeyError as exc:
        raise ValueError(f"missing required section or key {exc}") from exc
    except re.error as exc:
        raise ValueError(f"invalid regular expression: {exc}") from exc
    except (TypeError, AttributeError) as exc:
        raise ValueError(f"unexpected structure: {exc}") from exc


def _build(raw: dict[str, Any]) -> Profile:
    exclude = raw["exclude"]
    nairobi_terms = "|".join(raw["location"]["nairobi"])
    return Profile(
        nairobi=re.compile(nairobi_terms, re.IGNORECASE),
        categories=[Category(c["id"], c["name"], _compile(c["title"])) for c in raw["category"]],
        priority_tech={k: _compile(v) for k, v in raw["tech"]["priority"].items()},
        other_tech={k: _compile(v) for k, v in raw["tech"]["other"].items()},
        business_tech={k: _compile(v) for k, v in raw["tech"].get("business", {}).items()},
        advantage=_compile(raw.get("skills", {}).get("advantage_phrases", [])),
        frontend_title=_compile(exclude["frontend_title"]),
        contract_field=_compile(exclude["contract_field"]),
        contract_text=_compile(exclude["contract_text"]),
        remote_only=_compile(exclude["remote_only"]),
        on_site=_compile(exclude["on_site"]),
        hybrid=_compile(exclude["hybrid"]),
        permanent=_compile(exclude["permanent"]),
        recently_seen_days=int(raw["verification"]["recently_seen_days"]),
        max_age_without_deadline_days=int(raw["verification"]["max_age_without_deadline_days"]),
    )

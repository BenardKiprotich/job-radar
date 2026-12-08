"""Orders your own CV text by how well it fits one job. Nothing is added, cut or reworded."""

import math
import re
from collections.abc import Sequence
from dataclasses import replace

from sqlalchemy.orm import Session

from job_radar.modules.ai import evidence
from job_radar.modules.ai.provider import AiProvider, AiUnavailableError
from job_radar.modules.apply.cvdoc import CvDoc, Role

_WORD = re.compile(r"[a-z0-9#+.]{3,}")
_COMMON = {
    "and", "the", "for", "with", "that", "this", "from", "have", "has", "are", "was", "will",
    "your", "our", "you", "who", "all", "any", "can", "per", "into", "using", "use", "used",
    "work", "working", "years", "year", "experience", "strong", "good", "ability",
}  # fmt: skip


def job_query(title: str, requirements: Sequence[str], description: str) -> str:
    """What the job asks for, as one text: its title and mandatory requirements (or, for a job
    that has not been analysed, the start of the advert)."""
    body = " ".join(requirements[:10]) if requirements else description[:1200]
    return f"{title}. {body}"


def _keyword_scores(query: str, items: Sequence[str]) -> list[float]:
    wanted = {w for w in _WORD.findall(query.lower()) if w not in _COMMON}
    scores = []
    for item in items:
        words = {w for w in _WORD.findall(item.lower()) if w not in _COMMON}
        scores.append(len(wanted & words) / math.sqrt(len(words) or 1))
    return scores


def scores(
    db: Session, provider: AiProvider | None, query: str, items: Sequence[str]
) -> tuple[list[float], str]:
    """A relevance score per item, and how it was worked out ('embeddings' or 'keywords')."""
    if provider is not None and items:
        try:
            model = provider.embed_model
            vectors = evidence._vectors(
                db, provider, [evidence._prefixed(model, t, query=False) for t in items]
            )
            db.commit()
            q = provider.embed([evidence._prefixed(model, query, query=True)])[0]
            return [evidence.cosine(q, v) for v in vectors], "embeddings"
        except AiUnavailableError:
            pass
    return _keyword_scores(query, items), "keywords"


def _by_score(items: Sequence[str], values: Sequence[float]) -> list[str]:
    order = sorted(range(len(items)), key=lambda i: (-values[i], i))  # ties keep CV order
    return [items[i] for i in order]


def tailor(
    db: Session, provider: AiProvider | None, doc: CvDoc, query: str
) -> tuple[CvDoc, str, list[str]]:
    """The CV with skills, and each role's bullets, most relevant first. Roles stay in date order.

    Returns the new document, the scoring method, and the three most relevant bullets overall
    (verbatim; the cover letter draws on them)."""
    skill_scores, method = scores(db, provider, query, doc.skills)
    roles: list[Role] = []
    ranked: list[tuple[float, str]] = []
    for role in doc.roles:
        values, _ = scores(db, provider, query, role.bullets)
        roles.append(replace(role, bullets=_by_score(role.bullets, values)))
        ranked += list(zip(values, role.bullets, strict=True))
    top = [text for _, text in sorted(ranked, key=lambda item: -item[0])[:3]]
    return replace(doc, skills=_by_score(doc.skills, skill_scores), roles=roles), method, top

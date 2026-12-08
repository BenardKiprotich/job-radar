"""Compares each requirement with the lines of your CV using embeddings (cached by model+text)."""

import math
import re
from collections.abc import Sequence
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

from job_radar.modules.ai.models import AiEmbedding
from job_radar.modules.ai.provider import AiProvider
from job_radar.shared.utils import sha256_hex

MIN_LINE_CHARS = 25
MAX_LINES = 200
BATCH = 24
MAX_CHUNK_CHARS = 500  # an advert paragraph, merged up to about this size
MIN_CHUNK_CHARS = 40
MAX_CHUNKS_PER_JOB = 14  # bounds the cold-start cost of embedding a long advert


def cv_lines(cv_text: str) -> list[str]:
    lines: list[str] = []
    for raw in cv_text.splitlines():
        line = re.sub(r"^[\s\-*•●▪>]+", "", raw).strip()
        if len(line) >= MIN_LINE_CHARS and line not in lines:
            lines.append(line)
    return lines[:MAX_LINES]


def _prefixed(model: str, text: str, *, query: bool) -> str:
    if "embeddinggemma" in model:  # this model expects task prefixes
        return f"task: search result | query: {text}" if query else f"title: none | text: {text}"
    return text


def _vectors(db: Session, provider: AiProvider, texts: Sequence[str]) -> list[list[float]]:
    model = provider.embed_model
    hashes = [sha256_hex(t) for t in texts]
    cached = {
        row.text_hash: row.vector
        for row in db.scalars(
            select(AiEmbedding).where(AiEmbedding.model == model, AiEmbedding.text_hash.in_(hashes))
        )
    }
    missing = [(h, t) for h, t in dict.fromkeys(zip(hashes, texts, strict=True)) if h not in cached]
    for start in range(0, len(missing), BATCH):
        chunk = missing[start : start + BATCH]
        for (h, _), vector in zip(chunk, provider.embed([t for _, t in chunk]), strict=True):
            db.add(AiEmbedding(model=model, text_hash=h, vector=vector))
            cached[h] = vector
    db.flush()
    return [cached[h] for h in hashes]


def cosine(a: Sequence[float], b: Sequence[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b, strict=True))
    norm = math.sqrt(sum(x * x for x in a)) * math.sqrt(sum(y * y for y in b))
    return dot / norm if norm else 0.0


def label_for(similarity: float, direct: float, transferable: float) -> str:
    return (
        "direct"
        if similarity >= direct
        else "transferable"
        if similarity >= transferable
        else "missing"
    )


def match_requirements(
    db: Session,
    provider: AiProvider,
    requirements: Sequence[str],
    cv_text: str,
    direct: float,
    transferable: float,
) -> list[dict[str, object]]:
    """For each requirement: label, similarity and the closest CV line."""
    lines = cv_lines(cv_text)
    if not requirements:
        return []
    if not lines:
        return [{"label": "missing", "similarity": 0.0, "cv_line": None} for _ in requirements]
    model = provider.embed_model
    line_vectors = _vectors(db, provider, [_prefixed(model, line, query=False) for line in lines])
    req_vectors = _vectors(db, provider, [_prefixed(model, r, query=True) for r in requirements])
    results: list[dict[str, object]] = []
    for vector in req_vectors:
        scores = [cosine(vector, other) for other in line_vectors]
        best = max(range(len(lines)), key=scores.__getitem__)
        similarity = round(scores[best], 3)
        results.append(
            {
                "label": label_for(similarity, direct, transferable),
                "similarity": similarity,
                "cv_line": lines[best],
            }
        )
    return results


# ---- retrieval over job adverts (used by the chat) -----------------------------------------


def advert_chunks(text: str) -> list[str]:
    """An advert cut into paragraph-sized pieces: short lines are merged up to MAX_CHUNK_CHARS."""
    chunks: list[str] = []
    current = ""
    for raw in text.splitlines():
        line = re.sub(r"^[\s\-*\u2022\u25cf\u25aa>]+", "", raw).strip()
        if not line:
            continue
        if current and len(current) + len(line) + 1 > MAX_CHUNK_CHARS:
            chunks.append(current)
            current = line
        else:
            current = f"{current} {line}".strip()
    if current:
        chunks.append(current)
    kept = [c[: MAX_CHUNK_CHARS * 2] for c in dict.fromkeys(chunks) if len(c) >= MIN_CHUNK_CHARS]
    return kept[:MAX_CHUNKS_PER_JOB]


@dataclass(frozen=True)
class ChunkSource:
    """A job whose advert may be searched. Provenance travels with every retrieved chunk."""

    job_id: int
    title: str
    employer: str
    text: str


@dataclass(frozen=True)
class Retrieved:
    job_id: int
    title: str
    employer: str
    text: str
    similarity: float


def retrieve(
    db: Session,
    provider: AiProvider,
    question: str,
    sources: Sequence[ChunkSource],
    *,
    top_k: int,
    per_job: int,
    min_similarity: float,
) -> list[Retrieved]:
    """The advert chunks closest in meaning to the question, best first.

    Chunk vectors come from the shared cache (keyed by model and text hash), so an unchanged
    advert is embedded once. The question is embedded fresh (one short text, never cached).
    A similarity here only ranks evidence; it never decides whether you are qualified."""
    pieces = [(src, chunk) for src in sources for chunk in advert_chunks(src.text)]
    if not pieces or not question.strip():
        return []
    model = provider.embed_model
    vectors = _vectors(db, provider, [_prefixed(model, chunk, query=False) for _, chunk in pieces])
    db.commit()  # keep the cached vectors even if the rest of the request fails
    query = provider.embed([_prefixed(model, question, query=True)])[0]
    ranked = sorted(
        (
            (cosine(query, vector), src, chunk)
            for (src, chunk), vector in zip(pieces, vectors, strict=True)
        ),
        key=lambda item: -item[0],
    )
    taken: dict[int, int] = {}
    found: list[Retrieved] = []
    for similarity, src, chunk in ranked:
        if similarity < min_similarity or len(found) >= top_k:
            break
        if taken.get(src.job_id, 0) >= per_job:
            continue
        taken[src.job_id] = taken.get(src.job_id, 0) + 1
        found.append(Retrieved(src.job_id, src.title, src.employer, chunk, round(similarity, 3)))
    return found

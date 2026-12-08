"""A small permanent test set for the assistant, so a change to a prompt or a model can be measured.

Two parts, both run by `python -m job_radar.cli ai-eval`:

* QUESTIONS (eval/questions.json, tracked): fixed questions with objective checks that need no
  human judge: every #id the answer cites is a live job, the cited ids come from an exact word
  search of the adverts, words that must or must not appear, a time limit.
* PAIRS (eval/pairs.json, yours, not tracked because it quotes your CV): requirement / CV line
  pairs you labelled direct, related or unrelated. It reports how the embedding model and the two
  cut-offs agree with your labels, and how many "direct" calls were false.
"""

import json
import re
import time
from collections.abc import Sequence
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from job_radar.modules.ai import evidence
from job_radar.modules.ai import service as ai_service
from job_radar.modules.ai.models import JobAnalysis
from job_radar.modules.ai.provider import AiProvider, AiUnavailableError
from job_radar.modules.ai.schemas import ChatMessage
from job_radar.modules.jobs.models import Job, live_filter
from job_radar.shared import preferences as prefs
from job_radar.shared.utils import utcnow

_IDS = re.compile(r"#(\d{1,7})\b")


@dataclass
class Result:
    id: str
    question: str
    passed: bool
    seconds: float
    failures: list[str] = field(default_factory=list)
    answer: str = ""


def _live_jobs(db: Session) -> list[Job]:
    return list(
        db.scalars(select(Job).where(live_filter(utcnow(), prefs.max_undated_age_days(db))))
    )


def ids_with_word(jobs: Sequence[Job], word: str) -> set[int]:
    pattern = ai_service._contains(word.lower())
    return {
        j.id
        for j in jobs
        if pattern.search(f"{j.title}\n{j.employer_name}\n{j.description_text}".lower())
    }


def check(answer: str, seconds: float, spec: dict[str, Any], jobs: Sequence[Job]) -> list[str]:
    """What is wrong with one answer (empty = all checks pass)."""
    failures: list[str] = []
    cited = {int(i) for i in _IDS.findall(answer)}
    live = {j.id for j in jobs}
    if spec.get("ids_exist", True) and (invented := sorted(cited - live)):
        failures.append(f"cites jobs that are not live: {invented}")
    words = spec.get("ids_from_search") or []
    if words:
        truth = set().union(*(ids_with_word(jobs, w) for w in words))
        if outside := sorted(cited - truth):
            failures.append(f"cites jobs whose advert lacks {words}: {outside[:8]}")
        if spec.get("cites_all") and (missing := sorted(truth - cited)):
            failures.append(f"leaves out {len(missing)} of {len(truth)} matching jobs")
    lowered = answer.lower()
    failures += [
        f"does not mention '{w}'" for w in spec.get("mentions", []) if w.lower() not in lowered
    ]
    failures += [f"mentions '{w}'" for w in spec.get("avoids", []) if w.lower() in lowered]
    failures += [
        f"does not match /{pattern}/"
        for pattern in spec.get("matches", [])
        if not re.search(pattern, answer, re.IGNORECASE | re.MULTILINE)
    ]
    limit = spec.get("max_seconds")
    if limit and seconds > limit:
        failures.append(f"took {seconds:.0f}s (limit {limit}s)")
    return failures


def run_questions(
    db: Session, provider: AiProvider, questions: list[dict[str, Any]]
) -> list[Result]:
    jobs = _live_jobs(db)
    results: list[Result] = []
    for item in questions:
        started = time.perf_counter()
        try:
            turns = [ChatMessage(role=r, content=c) for r, c in item.get("history", [])]
            stream = ai_service.chat(
                db,
                provider,
                [*turns, ChatMessage(role="user", content=item["question"])],
                item.get("job_id"),
            )
            answer = "".join(stream)
        except AiUnavailableError as error:
            results.append(
                Result(item["id"], item["question"], False, 0.0, [f"model unavailable: {error}"])
            )
            continue
        seconds = time.perf_counter() - started
        failures = check(answer, seconds, item.get("checks", {}), jobs)
        results.append(
            Result(item["id"], item["question"], not failures, round(seconds, 1), failures, answer)
        )
    return results


# ---- labelled requirement / CV-line pairs -------------------------------------------------------


@dataclass
class PairScore:
    total: int
    agreement: int
    false_direct: int
    matrix: dict[str, dict[str, int]]  # label -> predicted -> count
    best: tuple[float, float, int, int] | None  # direct, transferable, false_direct, agreement
    mistakes: list[str]


def _predict(similarity: float, direct: float, transferable: float) -> str:
    return evidence.label_for(similarity, direct, transferable)


def score_pairs(
    db: Session,
    provider: AiProvider,
    pairs: list[dict[str, Any]],
    direct: float,
    transferable: float,
) -> PairScore:
    """Compare the model's calls with your labels (direct / transferable / missing). Pairs whose
    label is still empty are ignored."""
    pairs = [p for p in pairs if p.get("label") in {"direct", "transferable", "missing"}]
    if not pairs:
        return PairScore(0, 0, 0, {}, None, [])
    model = provider.embed_model
    reqs = evidence._vectors(
        db, provider, [evidence._prefixed(model, p["requirement"], query=True) for p in pairs]
    )
    lines = evidence._vectors(
        db, provider, [evidence._prefixed(model, p["cv_line"], query=False) for p in pairs]
    )
    db.commit()
    sims = [evidence.cosine(r, ln) for r, ln in zip(reqs, lines, strict=True)]
    labels = [p["label"] for p in pairs]
    matrix: dict[str, dict[str, int]] = {
        a: {b: 0 for b in ("direct", "transferable", "missing")}
        for a in ("direct", "transferable", "missing")
    }
    mistakes: list[str] = []
    agree = false_direct = 0
    for p, s, label in zip(pairs, sims, labels, strict=True):
        got = _predict(s, direct, transferable)
        matrix[label][got] += 1
        agree += got == label
        false_direct += got == "direct" and label != "direct"
        if got != label:
            mistakes.append(f"{label} -> {got} ({s:.2f}): {p['requirement'][:70]}")
    best: tuple[float, float, int, int] | None = None
    for hi in (x / 100 for x in range(30, 90)):
        for lo in (x / 100 for x in range(15, int(hi * 100))):
            fd = sum(
                _predict(s, hi, lo) == "direct" and lab != "direct"
                for s, lab in zip(sims, labels, strict=True)
            )
            ag = sum(_predict(s, hi, lo) == lab for s, lab in zip(sims, labels, strict=True))
            if best is None or (fd, -ag) < (best[2], -best[3]):
                best = (hi, lo, fd, ag)
    return PairScore(len(pairs), agree, false_direct, matrix, best, mistakes)


_QUALIFICATION = re.compile(
    r"(?i)degree|bachelor|master|diploma|certificat|qualification|graduate|kcse|licen[cs]e|"
    r"accredited|\bcpa\b|admitted|advocate|phd"
)


def make_sheet(db: Session, per_job: int = 3) -> list[dict[str, Any]]:
    """Candidate pairs to label, from jobs already analysed: a requirement and the CV line the
    model found closest to it. Degrees and formal qualifications are left out (your facts decide
    those). The label is empty: fill in direct / transferable / missing yourself."""
    sheet: list[dict[str, Any]] = []
    rows = db.scalars(
        select(JobAnalysis).where(JobAnalysis.status == "ok").order_by(JobAnalysis.job_id)
    )
    for row in rows:
        picked = 0
        found = row.evidence or []
        for index, req in enumerate((row.extracted or {}).get("requirements", [])):
            ev = found[index] if index < len(found) else None
            text = str(req.get("text", ""))
            if not ev or not ev.get("cv_line") or len(text) < 25 or _QUALIFICATION.search(text):
                continue
            sheet.append(
                {
                    "set": f"job {row.job_id}",
                    "requirement": text,
                    "cv_line": ev["cv_line"],
                    "label": "",
                }
            )
            picked += 1
            if picked >= per_job:
                break
    return sheet


def load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def to_json(results: list[Result]) -> str:
    return json.dumps([asdict(r) for r in results], indent=1, ensure_ascii=False)

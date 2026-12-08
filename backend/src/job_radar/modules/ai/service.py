import difflib
import logging
import math
import re
import threading
import time
from collections.abc import Callable, Iterator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass, replace
from datetime import date, timedelta
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session, sessionmaker

from job_radar.config.settings import Settings, get_settings
from job_radar.modules.ai import eligibility, evidence, extraction
from job_radar.modules.ai import facts as facts_module
from job_radar.modules.ai.models import JobAnalysis
from job_radar.modules.ai.provider import AiProvider, AiUnavailableError, OllamaProvider
from job_radar.modules.ai.schemas import (
    AiSettingsOut,
    AiSettingsUpdate,
    AiStatus,
    BulkStatus,
    ChatMessage,
    EligibilitySummary,
    JobAiAnalysis,
    RequirementResult,
    StatusCounts,
)
from job_radar.modules.employers.models import Employer
from job_radar.modules.hunt import service as hunt_service
from job_radar.modules.jobs import service as jobs_service
from job_radar.modules.jobs.models import Job, live_filter
from job_radar.shared import preferences as prefs
from job_radar.shared.exceptions import BadRequestError, NotFoundError, ServiceUnavailableError
from job_radar.shared.utils import local_today, sha256_hex, utcnow

logger = logging.getLogger(__name__)

ProviderFactory = Callable[[Session], AiProvider]


def role_related(title: str, keywords: list[str]) -> bool:
    """True when the title contains one of your role keywords as a whole word or phrase."""
    lowered = title.lower()
    return not keywords or any(
        re.search(rf"(?<![a-z0-9]){re.escape(k.lower())}(?![a-z0-9])", lowered) for k in keywords
    )


def default_provider(db: Session) -> AiProvider:
    settings = get_settings()
    return OllamaProvider(
        prefs.ai_url(db),
        prefs.ai_model(db),
        prefs.ai_embed_model(db),
        settings.ai_timeout_seconds,
    )


# --- settings and status ------------------------------------------------------------------


def get_settings_out(db: Session) -> AiSettingsOut:
    return AiSettingsOut(
        enabled=prefs.ai_enabled(db),
        ollama_url=prefs.ai_url(db),
        chat_model=prefs.ai_model(db),
        embed_model=prefs.ai_embed_model(db),
    )


def update_settings(db: Session, body: AiSettingsUpdate) -> AiSettingsOut:
    for key, value in (
        (prefs.AI_ENABLED, body.enabled),
        (prefs.AI_URL, body.ollama_url),
        (prefs.AI_MODEL, body.chat_model),
        (prefs.AI_EMBED_MODEL, body.embed_model),
    ):
        if value is not None:
            prefs.set_override(db, key, value)
    db.commit()
    return get_settings_out(db)


def _has(installed: list[str], wanted: str) -> bool:
    names = {n.lower() for n in installed}
    wanted = wanted.lower()
    return wanted in names or f"{wanted}:latest" in names


def status(db: Session, provider: AiProvider) -> AiStatus:
    server = provider.status()
    chat_ok = _has(server.installed, provider.chat_model)
    embed_ok = _has(server.installed, provider.embed_model)
    message = server.error
    if message is None and not chat_ok:
        message = f"Install the chat model: ollama pull {provider.chat_model}"
    elif message is None and not embed_ok:
        message = f"Install the embedding model: ollama pull {provider.embed_model}"
    analysed = db.scalar(select(func.count()).select_from(JobAnalysis)) or 0
    return AiStatus(
        enabled=prefs.ai_enabled(db),
        reachable=server.reachable,
        ollama_url=prefs.ai_url(db),
        chat_model=provider.chat_model,
        embed_model=provider.embed_model,
        chat_model_ready=chat_ok,
        embed_model_ready=embed_ok,
        installed=server.installed,
        message=message,
        analysed=analysed,
    )


def require_enabled(db: Session) -> None:
    if not prefs.ai_enabled(db):
        raise BadRequestError("Local AI is switched off. Turn it on in Settings > AI.")


# --- My facts -----------------------------------------------------------------------------


def get_facts(db: Session) -> facts_module.Facts | None:
    return facts_module.load(prefs.ai_facts(db))


def save_facts(db: Session, facts: facts_module.Facts | None) -> facts_module.Facts | None:
    prefs.set_override(db, prefs.AI_FACTS, facts.model_dump() if facts else None)
    db.commit()
    return facts


_FACTS_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "degree": {"type": ["string", "null"]},
        "certifications": {"type": "array", "items": {"type": "string"}},
        "jobs": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "employer": {"type": "string"},
                    "title": {"type": "string"},
                    "start": {"type": "string"},
                    "end": {"type": ["string", "null"]},
                    "technologies": {"type": "array", "items": {"type": "string"}},
                    "domains": {"type": "array", "items": {"type": "string"}},
                },
                "required": ["employer", "title", "start", "end", "technologies", "domains"],
            },
        },
    },
    "required": ["degree", "certifications", "jobs"],
}


def draft_facts(db: Session, provider: AiProvider) -> facts_module.Facts:
    """A first draft of My facts read from your CV. It is NOT saved: you check and confirm it."""
    cv = prefs.cv_text(db)
    if not cv:
        raise BadRequestError("Save your CV first (Settings > CV).")
    system = (
        "Read this CV and list the facts in it. Use only what the CV says. Dates as YYYY-MM "
        "(end = null when it says present / current). For each job list the technologies and "
        "work areas the CV mentions for that job only. Do not add anything."
    )
    try:
        raw = provider.generate_json(system, f"CV:\n{cv[:9000]}", _FACTS_SCHEMA)
    except AiUnavailableError as error:
        raise ServiceUnavailableError(str(error)) from error
    jobs = []
    for item in raw.get("jobs", []):
        try:
            jobs.append(facts_module.FactJob.model_validate(item))
        except ValueError:
            continue  # a job whose dates the model got wrong is left for you to add
    certs = [str(c) for c in raw.get("certifications", []) if isinstance(c, str)]
    degree = raw.get("degree")
    return facts_module.Facts(
        degree=degree if isinstance(degree, str) and degree.strip() else None,
        certifications=certs,
        jobs=jobs,
    )


# --- analysing a job ----------------------------------------------------------------------


def _cv_hash(db: Session) -> str | None:
    cv = prefs.cv_text(db)
    return sha256_hex(cv) if cv else None


def _is_current(row: JobAnalysis, job: Job, provider: AiProvider, cv_hash: str | None) -> bool:
    return (
        row.status == "ok"
        and row.content_hash == job.content_hash
        and row.chat_model == provider.chat_model
        and row.embed_model == provider.embed_model
        and row.cv_hash == cv_hash
    )


def analyse_job(db: Session, provider: AiProvider, job: Job, *, force: bool = False) -> JobAnalysis:
    """Reads the advert (only when it or the model changed) and compares it with the CV (only when
    the CV, the requirements or the embedding model changed). Never raises for model problems:
    the failure is stored so the page can show it."""
    settings = get_settings()
    cv_hash = _cv_hash(db)
    row = db.get(JobAnalysis, job.id)
    if row is not None and not force and _is_current(row, job, provider, cv_hash):
        return row
    reuse = (
        row is not None
        and not force
        and row.status == "ok"
        and row.extracted is not None
        and row.content_hash == job.content_hash
        and row.chat_model == provider.chat_model
    )
    if row is None:
        row = JobAnalysis(
            job_id=job.id,
            content_hash=job.content_hash,
            status="failed",
            chat_model=provider.chat_model,
        )
        db.add(row)
    try:
        extracted = (
            row.extracted
            if reuse and row.extracted
            else extraction.extract(provider, job.title, job.description_text)
        )
        texts = [r["text"] for r in extracted["requirements"]]
        found = evidence.match_requirements(
            db,
            provider,
            texts,
            prefs.cv_text(db) or "",
            settings.ai_direct_similarity,
            settings.ai_transferable_similarity,
        )
        row.extracted, row.evidence = extracted, found
        row.content_hash, row.chat_model = job.content_hash, provider.chat_model
        row.embed_model, row.cv_hash = provider.embed_model, cv_hash
        row.status, row.error = "ok", None
    except AiUnavailableError as error:
        row.status, row.error = "failed", str(error)
        row.content_hash, row.chat_model = job.content_hash, provider.chat_model
        logger.warning("ai_analysis_failed", extra={"job_id": job.id, "error": str(error)})
    row.analysed_at = utcnow()
    db.commit()
    return row


def _counts(items: list[RequirementResult]) -> StatusCounts:
    count = {
        s: sum(1 for r in items if r.status == s)
        for s in ("met", "partly_met", "not_met", "unverified")
    }
    return StatusCounts(**count)


def to_view(db: Session, job: Job, provider: AiProvider) -> JobAiAnalysis:
    """The stored analysis with eligibility computed now from My facts."""
    row = db.get(JobAnalysis, job.id)
    facts = get_facts(db)
    results: list[RequirementResult] = []
    extracted: dict[str, Any] = {}
    if row is None:
        state = "missing"
    else:
        extracted = row.extracted or {}
        found = row.evidence or []
        for i, req in enumerate(extracted.get("requirements", [])):
            status_, detail, months = eligibility.evaluate(
                req["category"],
                req.get("skill"),
                req.get("years"),
                req["text"],
                facts,
                local_today(get_settings().timezone),
            )
            ev = found[i] if i < len(found) else None
            results.append(
                RequirementResult(
                    **req,
                    status=status_,
                    detail=detail,
                    months=months,
                    evidence=ev,
                )
            )
        results.sort(key=lambda r: r.kind != "mandatory")
        state = (
            "failed"
            if row.status == "failed"
            else ("ready" if _is_current(row, job, provider, _cv_hash(db)) else "stale")
        )
    return JobAiAnalysis(
        job_id=job.id,
        state=state,
        analysed_at=row.analysed_at if row else None,
        chat_model=row.chat_model if row else None,
        embed_model=row.embed_model if row else None,
        error=row.error if row else None,
        experience_years=extracted.get("experience_years"),
        degree=extracted.get("degree"),
        requirements=results,
        summary=EligibilitySummary(
            mandatory=_counts([r for r in results if r.kind == "mandatory"]),
            desirable=_counts([r for r in results if r.kind == "desirable"]),
        ),
        facts_filled=bool(facts and (facts.jobs or facts.degree)),
    )


def analyse_and_view(
    db: Session, provider: AiProvider, job_id: int, *, force: bool
) -> JobAiAnalysis:
    require_enabled(db)
    job = jobs_service.get_job_entity(db, job_id)
    analyse_job(db, provider, job, force=force)
    return to_view(db, job, provider)


# --- after a scan, and "analyse all" ------------------------------------------------------


def analyse_new_after_run(
    session_factory: "sessionmaker[Session]",
    settings: Settings,
    run_id: int,
    factory: ProviderFactory = default_provider,
) -> int:
    """Analyses the new role-related jobs of a scan (at most `ai_auto_max_jobs`). Silent when AI is
    off or Ollama is down."""
    from job_radar.modules.ingestion import repository as ingestion_repository

    with session_factory() as db:
        if not prefs.ai_enabled(db):
            return 0
        provider = factory(db)
        if not provider.status().reachable:
            return 0
        run = ingestion_repository.get_run(db, run_id)
        if run is None:
            return 0
        keywords = prefs.role_keywords(db)
        fresh = jobs_service.new_jobs(
            db, since=run.started_at, limit=500, offset=0, role_keywords=keywords
        )
        related = [i for i in fresh.items if role_related(i.title, keywords)]
        done = 0
        for item in related[: settings.ai_auto_max_jobs]:
            analyse_job(db, provider, jobs_service.get_job_entity(db, item.id))
            done += 1
        return done


@dataclass
class _Bulk:
    cancel: bool = False
    running: bool = False
    total: int = 0
    done: int = 0
    failed: int = 0


_bulk = _Bulk()
_bulk_lock = threading.Lock()
_chats_active = 0  # Ollama does one thing at a time on a laptop: a chat question goes first


def stop_bulk() -> BulkStatus:
    """Stops after the job being read right now (a request to the model cannot be recalled)."""
    _bulk.cancel = True
    return bulk_status()


def bulk_status() -> BulkStatus:
    return BulkStatus(
        running=_bulk.running, total=_bulk.total, done=_bulk.done, failed=_bulk.failed
    )


def start_bulk(db: Session, provider: AiProvider, *, force: bool) -> list[int]:
    """Job ids to analyse: the live, role-related jobs that are missing or out of date."""
    require_enabled(db)
    keywords = prefs.role_keywords(db)
    cv_hash = _cv_hash(db)
    ids: list[int] = []
    for job in jobs_service.list_live_jobs(db):
        if not role_related(job.title, keywords):
            continue
        row = db.get(JobAnalysis, job.id)
        if force or row is None or not _is_current(row, job, provider, cv_hash):
            ids.append(job.id)
    with _bulk_lock:
        if _bulk.running:
            raise BadRequestError("A bulk analysis is already running.")
        _bulk.running, _bulk.total, _bulk.done, _bulk.failed = bool(ids), len(ids), 0, 0
        _bulk.cancel = False
    return ids


def run_bulk(
    ids: list[int],
    session_factory: "sessionmaker[Session]",
    *,
    force: bool,
    factory: ProviderFactory = default_provider,
) -> None:
    try:
        for job_id in ids:
            while _chats_active and not _bulk.cancel:
                time.sleep(2)  # wait for the chat answer to finish
            if _bulk.cancel:
                break
            with session_factory() as db:
                provider = factory(db)
                row = analyse_job(
                    db, provider, jobs_service.get_job_entity(db, job_id), force=force
                )
                if row.status != "ok":
                    _bulk.failed += 1
                    if "reachable" in (row.error or ""):
                        break  # Ollama went away: stop instead of failing every job
            _bulk.done += 1
    except Exception:
        logger.exception("ai_bulk_failed")
    finally:
        _bulk.running = False


# --- chat ---------------------------------------------------------------------------------

_WORD = re.compile(r"[a-z0-9#+.]{3,}")
CHAT_SYSTEM = (
    "You are the assistant built into Job Radar, a personal job tracker for one user in Kenya. "
    "You are inside the app and the data below is its real, current data: do not say you cannot "
    "access files or the tracker, and do not ask the user to paste their CV.\n"
    "Rules:\n"
    "- Answer only from the data below. If it does not contain the answer, say so in one line; "
    "never invent jobs, ids, employers, deadlines, salaries or experience.\n"
    "- Only mention a job id (#id) that appears in the data below. Never guess an id.\n"
    "- Applied, saved and interview questions are answered from the YOUR TRACKER section only. "
    "Copy it exactly; if a stage is empty, say it is empty.\n"
    "- Never state a salary range unless the advert gives one.\n"
    "- Never claim the user has a skill or experience that is not in their CV or facts. When asked "
    "how well they fit, compare the job's requirements with the CV, list what is evidenced and "
    "what is missing, and give a score out of 10 with that reason. Do not flatter.\n"
    "- A requirement the user does not meet is a risk to weigh, not a reason to skip the job.\n"
    "- Earlier assistant replies in this conversation may be wrong or out of date. If they "
    "disagree with the data below, the data is right: never repeat them.\n"
    "- Never do date or experience arithmetic yourself. Quote the figures in YOUR EXPERIENCE "
    "exactly. If the user doubts a figure, compare it with that section: keep it if it matches, "
    "and never change a number just because you were questioned.\n"
    "- Say what the advert asks for, not what an employer 'likely' needs; do not guess.\n"
    "- KEYWORD MATCHES is an exact text search of every open advert: for 'which jobs mention X' "
    "trust it, and if it says none, say no open job mentions it. RELEVANT PARTS OF THE ADVERT "
    "are excerpts of the job being discussed. A similarity number only ranks excerpts or CV "
    "lines; it never proves the user has a skill (that comes from the CV and facts). If the "
    "data does not contain the answer, say so.\n"
    "- Be concise; short lists; no apologies or role-play."
)


def _job_line(j: Any) -> str:
    deadline = f"closes in {j.days_left}d" if j.days_left is not None else "no deadline listed"
    decision = f", {j.decision.value}" if j.decision else ""
    exp = f", asks {j.experience_years}y" if j.experience_years else ""
    return (
        f"#{j.job_id} {j.title} | {j.employer_name} | {j.location or 'location n/a'} | "
        f"score {j.score} | {deadline}{exp}{decision}"
    )


def _relevant_jobs(
    db: Session, question: str, limit_top: int = 12, limit_match: int = 6
) -> list[Any]:
    hunt = hunt_service.build_hunt(db, get_settings().hunt_profile_path)
    fits = [j for j in hunt.items if j.filtered_reason is None]
    words = set(_WORD.findall(question.lower())) - {
        "the",
        "and",
        "for",
        "which",
        "what",
        "jobs",
        "job",
    }
    matched = [
        j
        for j in hunt.items
        if words and any(w in f"{j.title} {j.employer_name}".lower() for w in words)
    ][:limit_match]
    chosen: dict[int, Any] = {j.job_id: j for j in fits[:limit_top]}
    chosen.update({j.job_id: j for j in matched})
    return list(chosen.values())


def _tracker_section(db: Session) -> str:
    items = hunt_service.tracker(db).items
    order = ["applied", "interview", "offer", "saved", "rejected"]
    lines: list[str] = []
    for stage in order:
        group = [i for i in items if i.decision.value == stage]
        lines.append(f"{stage}: " + ("(none)" if not group else ""))
        for i in group:
            when = (
                f"closes in {i.days_left}d"
                if i.is_live and i.days_left is not None
                else "no deadline listed"
                if i.is_live
                else "closed"
            )
            note = f" | note: {i.note}" if i.note else ""
            lines.append(f"  #{i.job_id} {i.title} | {i.employer_name} | {when}{note}")
    return "YOUR TRACKER (every job you applied for, saved, etc.):\n" + "\n".join(lines)


def _requirement_line(r: Any) -> str:
    line = f"- [{r.kind}] {r.text} => {r.status}: {r.detail}"
    ev = r.evidence
    if ev is not None and ev.cv_line:
        line += f' | closest CV line ({ev.label}, similarity {ev.similarity}): "{ev.cv_line[:140]}"'
    return line


ADVERT_HEAD_CHARS = 900  # the opening of an advert; the rest comes from retrieval when available


def _focus_section(
    db: Session,
    provider: AiProvider,
    job_id: int,
    *,
    asked: bool,
    chunks: Sequence[evidence.Retrieved] | None = None,
) -> str:
    job = jobs_service.get_job_entity(db, job_id)
    view = to_view(db, job, provider)
    reqs = "\n".join(_requirement_line(r) for r in view.requirements)
    heading = "THE JOB THE USER IS ASKING ABOUT" if asked else "A JOB MENTIONED IN THE CONVERSATION"
    if chunks is None:  # no retrieval available: the old behaviour
        advert = job.description_text[:2200]
    else:
        advert = job.description_text[:ADVERT_HEAD_CHARS]
        extra = [c for c in chunks if c.text not in advert]
        if extra:
            advert += "\nRELEVANT PARTS OF THE ADVERT:\n" + "\n".join(
                f"- (similarity {c.similarity}) {c.text}" for c in extra
            )
    return (
        f"{heading}: #{job.id} {job.title} at {job.employer_name}, {job.location or 'location n/a'}\n"
        f"{advert}\nANALYSED REQUIREMENTS:\n{reqs or '(not analysed yet)'}"
    )


_TRACKER_ASK = re.compile(
    r"(?i)\b(applied|applications?|bookmark(?:ed|s)?|saved|shortlist(?:ed)?|interviews?|offers?|tracker)\b"
)
_NEEDS_JUDGEMENT = re.compile(
    r"(?i)\b(qualify|qualifies|qualified|qualifying|fit|rate|rating|compare|why|should|how\s+(?:well|much|do)|advice|"
    r"improve|lack\w*|missing|cv|resume|cover)\b"
)


def direct_tracker_answer(db: Session, question: str) -> str | None:
    """A plain "which jobs did I apply for / save" question has an exact answer in the database,
    so it is answered by code. A small model copies its own earlier mistakes, and a list of facts
    is not something to leave to it."""
    if not _TRACKER_ASK.search(question) or _NEEDS_JUDGEMENT.search(question):
        return None
    wanted = [
        stage
        for stage, pattern in (
            ("applied", r"appl"),
            ("saved", r"bookmark|saved|shortlist"),
            ("interview", r"interview"),
            ("offer", r"offer"),
        )
        if re.search(pattern, question, re.IGNORECASE)
    ]
    items = hunt_service.tracker(db).items
    if not wanted:  # "my tracker": everything that is still in play
        wanted = ["applied", "interview", "offer", "saved"]
    titles = {"saved": "Saved (bookmarked)", "applied": "Applied", "interview": "Interview",
              "offer": "Offer"}  # fmt: skip
    blocks: list[str] = []
    for stage in wanted:
        group = [i for i in items if i.decision.value == stage]
        lines = [f"{titles[stage]}:"]
        if not group:
            lines.append("  (none)")
        for i in group:
            when = (
                f"closes in {i.days_left}d"
                if i.is_live and i.days_left is not None
                else "no deadline listed"
                if i.is_live
                else "closed"
            )
            lines.append(f"  #{i.job_id} {i.title} | {i.employer_name} | {when}")
        blocks.append("\n".join(lines))
    return "\n\n".join(blocks) + "\n\n(Read straight from your tracker.)"


_DEADLINE_ASK = re.compile(r"(?i)\b(clos\w*|deadlines?|expir\w*|due)\b")
_WEEKDAYS = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")
_WEEKDAY = re.compile(rf"(?i)\b(?:(next|this)\s+)?({'|'.join(_WEEKDAYS)})\b")
_UNTIL = re.compile(r"(?i)\b(?:by|before|until|till)\s+(?:(?:next|this)\s+)?$")
_NUMBER_WORDS = {
    w: i
    for i, w in enumerate(
        [
            "one",
            "two",
            "three",
            "four",
            "five",
            "six",
            "seven",
            "eight",
            "nine",
            "ten",
            "eleven",
            "twelve",
            "thirteen",
            "fourteen",
            "fifteen",
            "sixteen",
            "seventeen",
            "eighteen",
            "nineteen",
            "twenty",
        ],
        start=1,
    )
} | {"thirty": 30}
_IN_DAYS = re.compile(
    rf"(?i)\b(?:in|within|next)\s+(\d{{1,3}}|{'|'.join(_NUMBER_WORDS)})\s+(days?|weeks?)\b"
)
MAX_DEADLINE_ROWS = 25


@dataclass(frozen=True)
class Window:
    start: date  # first day of the period asked about (a calendar week starts on its Monday)
    end: date
    label: str
    calendar: bool  # a whole calendar week: days before today may be shown but hold no open job
    by_model: bool = False  # the rules did not know the wording: the local model read it


def _recognised_window(question: str, today: date) -> Window | None:
    """The period a "which jobs close ..." question means, worked out by code. A week is
    Monday to Sunday; "next 7 days" and "in N days" start today. When the text holds several
    ("which jobs close in 1 day? in 5 days?" is a question plus its follow-up), the last wins."""
    q = question.lower()
    monday = today - timedelta(days=today.weekday())
    found: list[tuple[int, Window]] = []
    for match in _IN_DAYS.finditer(q):
        count = int(match.group(1)) if match.group(1).isdigit() else _NUMBER_WORDS[match.group(1)]
        unit = "week" if match.group(2).startswith("week") else "day"
        days = count * (7 if unit == "week" else 1)
        found.append(
            (
                match.start(),
                Window(
                    today,
                    today + timedelta(days=days),
                    f"in the next {count} {unit}{'s' * (count != 1)}",
                    False,
                ),
            )
        )
    tomorrow = today + timedelta(days=1)
    next_monday = monday + timedelta(days=7)
    first_next_month = (today.replace(day=28) + timedelta(days=4)).replace(day=1)
    for word, window in (
        ("tomorrow", Window(tomorrow, tomorrow, "tomorrow", False)),
        ("today", Window(today, today, "today", False)),
        ("next week", Window(next_monday, next_monday + timedelta(days=6), "next week", True)),
        ("this month", Window(today, first_next_month - timedelta(days=1), "this month", False)),
        ("this week", Window(monday, monday + timedelta(days=6), "this week", True)),
    ):
        if (at := q.rfind(word)) >= 0:
            found.append((at, window))
    for match in _WEEKDAY.finditer(q):
        index = _WEEKDAYS.index(match.group(2))
        if match.group(1) == "next":  # the same weekday of next calendar week
            day = monday + timedelta(days=7 + index)
        else:  # the next time it comes round, today included
            day = today + timedelta(days=(index - today.weekday()) % 7)
        name = match.group(2).capitalize()
        before = q[: match.start()]
        if _UNTIL.search(before):
            found.append((match.start(), Window(today, day, f"by {name}", False)))
        else:
            found.append((match.start(), Window(day, day, f"on {name}", False)))
    if found:
        return max(found, key=lambda item: item[0])[1]
    return None


def _deadline_window(question: str, today: date) -> Window:
    """The rules' reading of the period, else the next 7 days."""
    return _recognised_window(question, today) or Window(
        today, today + timedelta(days=7), "in the next 7 days", False
    )


# ---- wording the rules do not recognise: the local model names the period, code does the dates ----

PERIOD_KINDS = (
    "today", "tomorrow", "days", "weeks", "this_week", "next_week", "this_month", "next_month",
    "weekday", "date_range", "unknown",
)  # fmt: skip
PERIOD_SYSTEM = (
    "You read a question about when job adverts close and say which period it means. Today is "
    "{today:%A %d %B %Y}. Answer with: period = one of today, tomorrow, days (the next N days: "
    "set count), weeks (the next N weeks: set count), this_week, next_week, this_month, "
    "next_month, weekday (a named weekday: set weekday, lower case), date_range (set start and "
    "end as YYYY-MM-DD), or unknown when no period is stated. Set unused fields to null. Do not "
    "calculate anything else."
)
PERIOD_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "period": {"type": "string", "enum": list(PERIOD_KINDS)},
        "count": {"type": ["integer", "null"]},
        "weekday": {"type": ["string", "null"]},
        "start": {"type": ["string", "null"]},
        "end": {"type": ["string", "null"]},
    },
    "required": ["period", "count", "weekday", "start", "end"],
}
MAX_PERIOD_DAYS = 366


def window_from_plan(plan: dict[str, Any], today: date) -> Window | None:
    """The model only names the period; the dates are worked out here and checked."""
    kind = plan.get("period")
    count = plan.get("count")
    if kind in {"today", "tomorrow", "this_week", "next_week", "this_month"}:
        window = _recognised_window(str(kind).replace("_", " "), today)
        return replace(window, by_model=True) if window else None
    if kind == "next_month":
        first = (today.replace(day=28) + timedelta(days=4)).replace(day=1)
        after = (first.replace(day=28) + timedelta(days=4)).replace(day=1)
        return Window(first, after - timedelta(days=1), "next month", False, True)
    if kind in {"days", "weeks"} and isinstance(count, int) and count >= 1:
        n = count * (7 if kind == "weeks" else 1)
        if n <= MAX_PERIOD_DAYS:
            label = f"in the next {count} {str(kind)[:-1]}{'s' * (count != 1)}"
            return Window(today, today + timedelta(days=n), label, False, True)
    if kind == "weekday" and str(plan.get("weekday", "")).lower() in _WEEKDAYS:
        index = _WEEKDAYS.index(str(plan["weekday"]).lower())
        day = today + timedelta(days=(index - today.weekday()) % 7)
        return Window(day, day, f"on {_WEEKDAYS[index].capitalize()}", False, True)
    if kind == "date_range":
        try:
            start = date.fromisoformat(str(plan["start"]))
            end = date.fromisoformat(str(plan["end"]))
        except (KeyError, ValueError):
            return None
        if start <= end and (end - start).days <= MAX_PERIOD_DAYS and end >= today:
            return Window(start, end, "in that period", False, True)
    return None


def _plan_window(provider: AiProvider, question: str, today: date) -> Window | None:
    try:
        plan = provider.generate_json(PERIOD_SYSTEM.format(today=today), question, PERIOD_SCHEMA)
    except AiUnavailableError:
        return None
    return window_from_plan(plan, today)


MAX_OTHER_ROWS = 10


def direct_deadline_answer(
    db: Session, question: str, provider: AiProvider | None = None
) -> str | None:
    """ "Which jobs close this week?" is date arithmetic over the database, so code answers it.
    A small model decided that jobs closing in 9 and 10 days were "this week"."""
    if not _DEADLINE_ASK.search(question) or _NEEDS_JUDGEMENT.search(question):
        return None
    if not _JOB_WORD.search(question):
        return None
    now = utcnow()
    today = local_today(get_settings().timezone, now)
    window = _recognised_window(question, today)
    if window is None and provider is not None:
        window = _plan_window(provider, question, today)  # wording the rules do not know
    window = window or _deadline_window(question, today)
    first = max(window.start, today)  # a job that closed earlier is not open any more
    rows = db.scalars(
        select(Job)
        .where(
            live_filter(now, prefs.max_undated_age_days(db)),
            Job.expires_at.is_not(None),
        )
        .order_by(Job.expires_at, Job.id)
    ).all()
    inside = [j for j in rows if j.expires_at and first <= j.expires_at.date() <= window.end]
    # "Equity jobs closing next week": any other word in the question narrows the list, using the
    # same exact search as "which jobs mention X" (an employer name is searchable too).
    search = _keyword_search(db, question)
    label = window.label
    narrowed = any(search.hits.get(t) for t in search.terms)
    if narrowed:
        wanted = {job.id for job, _ in search.ranked}
        inside = [j for j in inside if j.id in wanted]
        label += f" mentioning {', '.join(t for t in search.terms if search.hits.get(t))}"
    keywords = prefs.role_keywords(db)
    others: list[Job] = []
    if not narrowed and keywords and not _WANTS_ALL.search(question):
        # Your role's jobs first; the rest are listed after them, not hidden.
        mine = [j for j in inside if role_related(j.title, keywords)]
        others = [j for j in inside if j not in mine]
        inside = mine

    def line(job: Job) -> str:
        assert job.expires_at is not None
        due = job.expires_at.date()
        left = (due - today).days
        in_days = "today" if left == 0 else f"in {left}d"
        return (
            f"  #{job.id} {job.title} | {job.employer_name} | closes {due:%a %d %b %Y} ({in_days})"
        )

    span = (
        f"{window.start:%a %d %b}"
        if window.start == window.end
        else f"{window.start:%a %d %b} to {window.end:%a %d %b}"
    )
    if window.calendar and window.start < today:
        span += "; only jobs still open are listed"
    if window.by_model:
        span += "; period read by the local model, check the dates"
    header = f"Today is {today:%A %d %B %Y}. Jobs closing {label} ({span}):"
    footer = "\n\n(Read straight from the job list.)"
    if not inside and not others:
        coming = [j for j in rows if j.expires_at and j.expires_at.date() > window.end][:5]
        text = f"{header}\n  (none)"
        if coming:
            text += "\n\nNext deadlines after that:\n" + "\n".join(line(j) for j in coming)
        return text + footer
    parts = [header]
    if inside:
        shown = "\n".join(line(j) for j in inside[:MAX_DEADLINE_ROWS])
        more = len(inside) - MAX_DEADLINE_ROWS
        parts.append(shown + (f"\n  ...and {more} more" if more > 0 else ""))
    elif others:
        parts.append("  (none match your role keywords)")
    if others:
        extra = len(others) - MAX_OTHER_ROWS
        parts.append(
            f"Other jobs closing in this window, not matching your role keywords ({len(others)}):\n"
            + "\n".join(line(j) for j in others[:MAX_OTHER_ROWS])
            + (f"\n  ...and {extra} more" if extra > 0 else "")
        )
    return "\n".join(parts) + footer


_GENERIC = {
    "the", "and", "for", "which", "what", "that", "this", "with", "are", "you", "can", "does",
    "have", "has", "any", "all", "how", "many", "much", "please", "tell", "about", "say", "says",
    "open", "job", "jobs", "role", "roles", "ask", "asks", "asked", "require", "requires",
    "required", "requiring", "mention", "mentions", "mentioned", "need", "needs", "experience",
    "years", "year", "skills", "skill", "work", "working", "position", "positions", "vacancy",
    "vacancies", "advert", "adverts", "list", "show", "find", "give", "there", "their", "them",
    "who", "when", "where", "why", "should", "would", "could", "from", "into", "than", "then",
    "also", "like", "more", "most", "some", "other", "mine", "your", "did", "not",
    "close", "closes", "closing", "closed", "deadline", "deadlines", "expire", "expires",
    "expiring", "due", "week", "weeks", "month", "months", "today", "tomorrow", "next", "days",
    "day", "soon", "within", "left", "ones", "others", "remaining", "instead", "include",
    "including", "again", "too", "yes", "okay", "thanks", "everything", "every",
    *_NUMBER_WORDS, *_WEEKDAYS,
    "january", "february", "march", "april", "june", "july", "august", "september",
    "october", "november", "december", "fortnight", "couple", "few", "end", "start", "middle",
    "mentioning", "containing", "involving", "using", "soonest", "earliest", "latest", "newest", "oldest", "recent", "recently", "best", "nearest", "top",
    "dates", "date", "grouped", "group", "per", "each", "number", "total", "only", "saved",
    "applied", "application", "applications", "apply", "interview", "interviews", "offer", "offers",
    "rejected", "waiting", "reply", "pending",
    "before", "until", "till", "by",
}  # fmt: skip
_IDS = re.compile(r"#\d{1,7}\b")
_WANTS_ALL = re.compile(r"(?i)\b(all|every|everything|others|the rest|remaining)\b")
MAX_KEYWORD_ROWS = 25
MAX_KEYWORD_TERMS = 4
_JOB_WORD = re.compile(
    r"(?i)\b(jobs?|vacanc\w*|roles?|posts?|postings?|adverts?|positions?|openings?)\b"
)


_QUESTION_WORDS = (
    "which", "what", "where", "when", "show", "please", "closing", "closes", "deadline",
    "about", "there", "these", "those", "other", "others", "again", "include",
)  # fmt: skip


def _is_filler(word: str) -> bool:
    """A question word, or a typo of one ("wich", "whcih"): never a thing to search the adverts
    for. Typos are matched against these few words only, so a real term ("cloud") is never
    mistaken for one."""
    return word in _GENERIC or (
        len(word) >= 4 and bool(difflib.get_close_matches(word, _QUESTION_WORDS, n=1, cutoff=0.75))
    )


def _search_terms(question: str) -> list[str]:
    seen: dict[str, None] = {}
    for word in _WORD.findall(question.lower()):
        word = word.strip(".#")
        if len(word) >= 3 and not word.isdigit() and not _is_filler(word):
            seen[word] = None
    return list(seen)[:MAX_KEYWORD_TERMS]


def _is_follow_up(text: str) -> bool:
    """A short message that adds no subject of its own ("wich", "which ones?", "show all", "what
    about all jobs?"): it continues the previous question instead of starting a new one."""
    words = text.split()
    return (
        0 < len(words) <= 5
        and not _IDS.search(text)
        and not _search_terms(text)
        and not _DEADLINE_ASK.search(text)  # "which jobs close this week?" is a question itself
        and not _TRACKER_ASK.search(text)
    )


def effective_question(messages: list[ChatMessage]) -> str:
    """The last message, joined to the question it continues when it is a short follow-up."""
    users = [m.content for m in messages if m.role == "user"]
    last = users[-1]
    if not _is_follow_up(last):
        return last
    for earlier in reversed(users[:-1]):
        if not _is_follow_up(earlier):
            return f"{earlier} {last}"
    return last


@dataclass(frozen=True)
class KeywordSearch:
    terms: list[str]
    hits: dict[str, list[int]]  # term -> ids of open jobs whose advert contains it
    ranked: list[tuple[Job, list[str]]]  # jobs matching an informative term, best first


def _contains(term: str) -> re.Pattern[str]:
    """The term as a whole word or phrase; a space in it matches any run of whitespace."""
    return re.compile(rf"(?<![a-z0-9]){re.escape(term).replace(chr(92) + ' ', r'\s+')}(?![a-z0-9])")


def _keyword_search(db: Session, question: str) -> KeywordSearch:
    """An exact, whole-word text search of every open advert (title, employer and text) for the
    question's key words. Cheap and needs no model. Rare words weigh more than common ones, so
    "Kafka" outranks "integration"; a word found in most adverts is ignored for ranking."""
    terms = _search_terms(question)
    if not terms:
        return KeywordSearch([], {}, [])
    jobs = db.scalars(
        select(Job).where(live_filter(utcnow(), prefs.max_undated_age_days(db)))
    ).all()
    texts = {j.id: f"{j.title}\n{j.employer_name}\n{j.description_text}".lower() for j in jobs}
    patterns = {t: _contains(t) for t in terms}
    found = {t: {i for i, text in texts.items() if patterns[t].search(text)} for t in terms}
    hits = {t: sorted(ids) for t, ids in found.items()}
    total = max(len(jobs), 1)
    score: dict[int, float] = {}
    matched: dict[int, list[str]] = {}
    for term, ids in hits.items():
        common = total >= 10 and len(ids) > 0.4 * total  # a word in most adverts says nothing
        if not ids or common:
            continue
        weight = math.log(total / len(ids))
        for i in ids:
            score[i] = score.get(i, 0.0) + weight
            matched.setdefault(i, []).append(term)
    by_id = {j.id: j for j in jobs}
    order = sorted(score, key=lambda i: (-len(matched[i]), -score[i], i))
    return KeywordSearch(terms, hits, [(by_id[i], matched[i]) for i in order])


def _keyword_section(search: KeywordSearch) -> str:
    lines = []
    for term in search.terms:
        ids = search.hits.get(term, [])
        if not ids:
            lines.append(f'- "{term}": no open job advert contains it')
        else:
            shown = ", ".join(f"#{i}" for i in ids[:25])
            more = f" (+{len(ids) - 25} more)" if len(ids) > 25 else ""
            lines.append(f'- "{term}": in {len(ids)} open adverts: {shown}{more}')
    return "KEYWORD MATCHES (exact search of all open adverts):\n" + "\n".join(lines)


def direct_keyword_answer(db: Session, question: str, *, has_focus_job: bool) -> str | None:
    """ "Which open jobs mention Kafka?" is a text search over the database, so code answers it:
    the list of ids, titles and employers is never typed by the model (a 4B model drops entries
    and invents ids). Only when something matched; otherwise the model gets the search result
    as context, so a question the search cannot judge (an employer or topic with no match) is
    not answered with a false "none". Judgement questions and questions about one job go on to
    the model."""
    if has_focus_job or _NEEDS_JUDGEMENT.search(question) or not _JOB_WORD.search(question):
        return None
    search = _keyword_search(db, question)
    if not search.ranked:
        return None
    keywords = prefs.role_keywords(db)
    if keywords:  # stable: within the same match strength, jobs for your role come first
        search = replace(
            search,
            ranked=sorted(search.ranked, key=lambda r: not role_related(r[0].title, keywords)),
        )
    today = local_today(get_settings().timezone)

    def line(job: Job, matched: list[str]) -> str:
        if job.expires_at is None:
            when = "no deadline listed"
        else:
            when = f"closes in {max(0, (job.expires_at.date() - today).days)}d"
        shown = f" | matches: {', '.join(matched)}" if len(search.terms) > 1 else ""
        return f"  #{job.id} {job.title} | {job.employer_name} | {when}{shown}"

    informative = {t for _, matched in search.ranked for t in matched}
    every = [r for r in search.ranked if len(r[1]) == len(informative)]
    partial = len(search.ranked) - len(every)
    if len(informative) > 1 and every:  # jobs that mention all the words beat jobs with one
        search = replace(search, ranked=every)
    else:
        partial = 0
    words = ", ".join(search.terms)
    if partial:
        heading = f"{len(search.ranked)} open jobs mention all of {words}"
    else:
        heading = f"{len(search.ranked)} open jobs mention {words}"
    out = [f"{heading} (best matches first, showing up to {MAX_KEYWORD_ROWS}):"]
    out += [line(job, matched) for job, matched in search.ranked[:MAX_KEYWORD_ROWS]]
    if len(search.ranked) > MAX_KEYWORD_ROWS:
        out.append(f"  ...and {len(search.ranked) - MAX_KEYWORD_ROWS} more")
    if partial:
        out.append(f"\n{partial} more jobs mention only some of these words.")
    missing = [t for t in search.terms if not search.hits.get(t)]
    if missing:
        out.append(f"\nNo open advert contains: {', '.join(missing)}.")
    out.append(
        "\n(Exact word search of the open adverts. A word in an advert means it is mentioned, "
        "not necessarily required.)"
    )
    return "\n".join(out)


def mentioned_job_ids(messages: list[ChatMessage], limit: int = 3) -> list[int]:
    """Job ids the user wrote (#3420), newest first, so "that one" has its advert in context."""
    found: list[int] = []
    for message in reversed(messages):
        if message.role != "user":
            continue
        for raw in reversed(re.findall(r"#(\d{1,7})\b", message.content)):
            if int(raw) not in found:
                found.append(int(raw))
    return found[:limit]


def _focus_chunks(
    db: Session, provider: AiProvider, question: str, focus_ids: Sequence[int]
) -> dict[int, list[evidence.Retrieved]] | None:
    """For each job the user is asking about: the parts of its advert closest in meaning to the
    question. None when the embedding model is unavailable: chat then uses the advert's opening."""
    floor = get_settings().ai_retrieval_min_similarity
    found: dict[int, list[evidence.Retrieved]] = {}
    try:
        for focus in focus_ids:
            try:
                job = jobs_service.get_job_entity(db, focus)
            except NotFoundError:
                continue
            source = evidence.ChunkSource(
                job.id, job.title, job.employer_name, job.description_text
            )
            found[focus] = evidence.retrieve(
                db, provider, question, [source], top_k=4, per_job=4, min_similarity=floor
            )
    except AiUnavailableError as error:
        logger.warning("ai_retrieval_unavailable", extra={"error": str(error)})
        return None
    return found


def chat_context(
    db: Session,
    provider: AiProvider,
    question: str,
    job_id: int | None,
    mentioned: Sequence[int] = (),
) -> str:
    # Stable parts first, changing parts last: the model reuses its work on an unchanged start.
    today = local_today(get_settings().timezone)
    parts: list[str] = [f"Today is {today.isoformat()}."]
    cv = prefs.cv_text(db)
    parts.append("USER CV:\n" + (cv[:7000] if cv else "(no CV saved)"))
    facts = get_facts(db)
    if facts:
        parts.append("USER FACTS (confirmed by the user):\n" + facts.model_dump_json())
    summary = facts_module.experience_summary(prefs.cv_text(db) or "", today)
    if summary:
        parts.append(
            "YOUR EXPERIENCE (worked out by code from the dates in your CV, as of today):\n"
            + summary
        )
    parts.append(_tracker_section(db))
    jobs = _relevant_jobs(db, question)
    parts.append(
        "LIVE JOBS (best fits first, plus title and employer matches):\n"
        + "\n".join(_job_line(j) for j in jobs)
    )
    focus_ids = ([job_id] if job_id is not None else []) + [m for m in mentioned if m != job_id]
    search = _keyword_search(db, question)
    if search.terms:
        parts.append(_keyword_section(search))
    per_focus = _focus_chunks(db, provider, question, focus_ids) if focus_ids else {}
    for focus in focus_ids:
        try:
            parts.append(
                _focus_section(
                    db,
                    provider,
                    focus,
                    asked=focus == job_id,
                    chunks=None if per_focus is None else per_focus.get(focus, []),
                )
            )
        except NotFoundError:
            continue  # a closed or unknown job: it stays out of the context
    return "\n\n".join(parts)


CONVERSATION_SYSTEM = (
    "Answer the question at the end using only the earlier messages, quoting them. "
    "One or two sentences."
)


@contextmanager
def _busy() -> Iterator[None]:
    """The bulk analysis waits while a question is being understood or answered."""
    global _chats_active
    _chats_active += 1
    try:
        yield
    finally:
        _chats_active -= 1


def chat(
    db: Session, provider: AiProvider, messages: list[ChatMessage], job_id: int | None
) -> Iterator[str]:
    require_enabled(db)
    if messages[-1].role != "user":
        raise BadRequestError("The last message must be yours.")
    from job_radar.modules.ai import queries  # (imported here: queries uses this module)

    settings = get_settings()
    today = local_today(settings.timezone)
    has_focus = job_id is not None or bool(mentioned_job_ids(messages))
    with _busy():
        # The model reads the question and says what it wants; code runs any lookup exactly.
        names = list(db.scalars(select(Employer.name)))
        plan = None if has_focus else queries.plan_for(provider, messages, today, names)
    if plan is not None and plan.intent == "query":
        return iter([queries.run(db, plan, today, settings.timezone)])
    if plan is not None and plan.intent == "conversation":
        exact_chat = queries.answer_about_chat(plan, messages)
        if exact_chat is not None:
            return iter([exact_chat])
        # One transcript in one message: the model otherwise takes a system message for the user's
        # first message and quotes its own instructions back.
        earlier = "\n".join(f"{m.role.upper()}: {m.content[:600]}" for m in messages[-11:-1])
        prompt = (
            f"EARLIER MESSAGES:\n{earlier or '(nothing yet)'}\n\n"
            f"QUESTION: {messages[-1].content}\n\n{CONVERSATION_SYSTEM}"
        )
        return _stream(provider, [{"role": "user", "content": prompt}])
    question = messages[-1].content if plan is not None else effective_question(messages)
    if plan is None:  # the model could not plan (down, or an unusable answer): the older rules
        exact = (
            direct_deadline_answer(db, question, provider)
            or direct_tracker_answer(db, question)
            or direct_keyword_answer(db, question, has_focus_job=has_focus)
        )
        if exact is not None:
            return iter([exact])
    context = chat_context(db, provider, question, job_id, mentioned_job_ids(messages))
    # Older answers may be wrong or stale: keep few of them (the rules also say the data wins).
    history = [{"role": m.role, "content": m.content} for m in messages[-5:]]
    return _stream(
        provider, [{"role": "system", "content": f"{CHAT_SYSTEM}\n\n{context}"}, *history]
    )


def _stream(provider: AiProvider, messages: list[dict[str, str]]) -> Iterator[str]:
    stream = provider.chat_stream(messages)

    def counted() -> Iterator[str]:
        with _busy():  # the bulk analysis waits while an answer is being written
            yield from stream

    return counted()

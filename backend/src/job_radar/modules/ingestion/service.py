"""Run orchestration: fetch (async, concurrent) -> apply freshness logic (sync, per employer)."""

import asyncio
import dataclasses
import logging
import time
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Literal

import httpx
from sqlalchemy.orm import Session, sessionmaker

from job_radar.config.settings import Settings
from job_radar.modules.ai import service as ai_service
from job_radar.modules.employers import service as employers_service
from job_radar.modules.employers.models import Employer, undated_limit
from job_radar.modules.ingestion import repository
from job_radar.modules.ingestion.models import (
    EmployerRunStatus,
    IngestionRun,
    IngestionRunEmployer,
    RunStatus,
)
from job_radar.modules.ingestion.schemas import (
    EmployerHealth,
    IngestionRunDetail,
    IngestionRunOut,
    RecentResult,
    SourceTestOut,
)
from job_radar.modules.jobs import service as jobs_service
from job_radar.modules.jobs.models import is_stale_undated
from job_radar.modules.jobs.service import CloseGuard
from job_radar.modules.notifications import service as notifications_service
from job_radar.modules.sources.base import RawJob
from job_radar.modules.sources.http import HttpFetcher
from job_radar.modules.sources.registry import build_sources
from job_radar.shared import preferences as prefs
from job_radar.shared.exceptions import ConflictError, NotFoundError
from job_radar.shared.preferences import max_undated_age_days
from job_radar.shared.schemas import Page
from job_radar.shared.utils import utcnow

logger = logging.getLogger(__name__)

# A run stuck in "running" (crashed process) stops blocking new runs after this long.
STALE_RUN_AFTER = timedelta(hours=2)


@dataclass
class FetchOutcome:
    employer: Employer
    jobs: list[RawJob] | None  # None => the fetch failed
    error: str | None
    duration_ms: int


def _with_default_location(employer: Employer, jobs: list[RawJob]) -> list[RawJob]:
    """Employers whose pages never state a place (`selector_config.default_location`, e.g.
    "Nairobi, Kenya") get it on jobs that have no location of their own."""
    place = (employer.selector_config or {}).get("default_location")
    if not isinstance(place, str) or not place.strip():
        return jobs
    return [j if j.location else dataclasses.replace(j, location=place.strip()) for j in jobs]


async def _fetch_all(
    employers: Sequence[Employer], settings: Settings, undated_days: int = 0
) -> list[FetchOutcome]:
    semaphore = asyncio.Semaphore(settings.scrape_concurrency)  # max concurrent employers
    async with httpx.AsyncClient(
        headers={"User-Agent": settings.scrape_user_agent},
        timeout=httpx.Timeout(settings.scrape_timeout_seconds),
        follow_redirects=True,
    ) as client:
        fetcher = HttpFetcher(
            client,
            max_retries=settings.scrape_max_retries,
            backoff_seconds=settings.scrape_backoff_seconds,
            host_delay_seconds=settings.scrape_host_delay_seconds,
        )
        sources = build_sources(fetcher, settings.scrape_user_agent, undated_days)

        async def fetch_one(employer: Employer) -> FetchOutcome:
            async with semaphore:
                started = time.perf_counter()
                try:
                    jobs = _with_default_location(
                        employer, await sources[employer.ats_type].fetch(employer)
                    )
                    error = None
                except Exception as exc:  # one employer must never abort the run
                    jobs, error = None, f"{type(exc).__name__}: {exc}"
                    if type(exc).__module__ != "job_radar.modules.sources.base":
                        logger.exception(
                            "unexpected_fetch_error", extra={"employer": employer.slug}
                        )
                duration = int((time.perf_counter() - started) * 1000)
                return FetchOutcome(employer, jobs, error, duration)

        return list(await asyncio.gather(*(fetch_one(e) for e in employers)))


def start_run(db: Session) -> IngestionRun:
    """Creates the run record (status running). Refuses if another run is in progress."""
    active = repository.find_running_since(db, utcnow() - STALE_RUN_AFTER)
    if active is not None:
        raise ConflictError(f"Ingestion run {active.id} is already in progress")
    run = IngestionRun(started_at=utcnow(), status=RunStatus.running)
    repository.add_run(db, run)
    db.commit()
    return run


def execute_run(
    run_id: int,
    employer_slug: str | None,
    session_factory: "sessionmaker[Session]",
    settings: Settings,
) -> None:
    """Runs a previously created run to completion. Safe to call from a background task."""
    try:
        _execute(run_id, employer_slug, session_factory, settings)

        def announce_matches() -> None:
            notifications_service.notify_after_run(session_factory, settings, run_id)

        def announce_problems() -> None:
            notifications_service.notify_source_problems(session_factory, settings)

        def analyse_with_ai() -> None:
            ai_service.analyse_new_after_run(session_factory, settings, run_id)

        for notify in (announce_matches, announce_problems, analyse_with_ai):
            try:
                notify()
            except Exception:  # a notification problem must never fail a good scan
                logger.exception("notification_failed", extra={"run_id": run_id})
    except Exception:
        logger.exception("ingestion_run_crashed", extra={"run_id": run_id})
        with session_factory() as db:
            run = repository.get_run(db, run_id)
            if run is not None and run.status is RunStatus.running:
                run.status = RunStatus.failed
                run.finished_at = utcnow()
                db.commit()


def _execute(
    run_id: int,
    employer_slug: str | None,
    session_factory: "sessionmaker[Session]",
    settings: Settings,
) -> None:
    started = time.perf_counter()
    with session_factory() as db:
        run = repository.get_run(db, run_id)
        if run is None:
            raise NotFoundError(f"Ingestion run {run_id} not found")
        employers = employers_service.employers_for_ingestion(db, employer_slug)
        logger.info(
            "ingestion_run_started",
            extra={"run_id": run_id, "employers": [e.slug for e in employers]},
        )

        undated_days = max_undated_age_days(db)  # editable from the UI; read once per run
        guard = CloseGuard(
            settings.mass_close_guard_ratio,
            settings.mass_close_min_open,
            settings.mass_close_grace_days,
        )
        outcomes = asyncio.run(_fetch_all(employers, settings, undated_days))

        for outcome in outcomes:
            _record_outcome(db, run, outcome, undated_days, guard)

        run.employers_attempted = len(outcomes)
        run.finished_at = utcnow()
        if run.employers_failed == 0:
            run.status = RunStatus.success
        elif run.employers_failed == run.employers_attempted:
            run.status = RunStatus.failed
        else:
            run.status = RunStatus.partial
        db.commit()
        logger.info(
            "ingestion_run_finished",
            extra={
                "run_id": run_id,
                "status": run.status.value,
                "employers_attempted": run.employers_attempted,
                "employers_failed": run.employers_failed,
                "jobs_found": run.jobs_found,
                "jobs_new": run.jobs_new,
                "jobs_closed": run.jobs_closed,
                "duration_ms": int((time.perf_counter() - started) * 1000),
            },
        )


def _record_outcome(
    db: Session,
    run: IngestionRun,
    outcome: FetchOutcome,
    undated_days: int = 0,
    guard: CloseGuard | None = None,
) -> None:
    """Applies one employer's result in its own transaction."""
    employer = outcome.employer
    # read before any rollback expires state
    slug, employer_id, country = employer.slug, employer.id, employer.country
    undated_days = undated_limit(employer.selector_config, undated_days)  # may be its own
    found = new = closed = 0
    error = outcome.error
    if outcome.jobs is not None:
        try:
            now = utcnow()
            # Postings with no closing date that are older than the limit are not kept at all.
            fresh = [
                j
                for j in outcome.jobs
                if not is_stale_undated(j.expires_at, j.posted_at, now, undated_days)
            ]
            stale_ids = frozenset(
                j.external_id
                for j in outcome.jobs
                if is_stale_undated(j.expires_at, j.posted_at, now, undated_days)
            )
            skipped = len(stale_ids)
            if skipped:
                logger.info(
                    "stale_undated_skipped",
                    extra={
                        "run_id": run.id,
                        "employer": slug,
                        "skipped": skipped,
                        "limit_days": undated_days,
                    },
                )
            result = jobs_service.sync_employer_jobs(
                db,
                employer_id,
                fresh,
                now,
                employer_country=country,
                guard=guard,
                known_gone=stale_ids,
            )
            repository.add_sightings(db, run.id, result.seen_job_ids, now)
            warning = None
            if result.close_skipped:
                warning = (
                    f"Warning: source listed {result.source_listed} of {result.open_before} open "
                    f"jobs; {result.close_skipped} not closed yet (closed if still missing after "
                    f"{guard.grace_days if guard else 0} days)."
                )
                logger.warning(
                    "mass_close_guard",
                    extra={
                        "run_id": run.id,
                        "employer": slug,
                        "listed": result.source_listed,
                        "open_before": result.open_before,
                        "not_closed": result.close_skipped,
                    },
                )
            repository.add_run_employer(
                db,
                IngestionRunEmployer(
                    run_id=run.id,
                    employer_id=employer_id,
                    status=EmployerRunStatus.success,
                    jobs_found=result.found,
                    # a note, not a failure: shown in the run details
                    error_message=warning,
                    duration_ms=outcome.duration_ms,
                ),
            )
            db.commit()
            found, new, closed = result.found, result.new, result.closed
        except Exception as exc:
            db.rollback()
            logger.exception("ingestion_apply_failed", extra={"run_id": run.id, "employer": slug})
            error = f"Database error while saving jobs: {type(exc).__name__}"

    if error is not None:
        db.add(
            IngestionRunEmployer(
                run_id=run.id,
                employer_id=employer_id,
                status=EmployerRunStatus.failed,
                jobs_found=0,
                error_message=error[:1000],
                duration_ms=outcome.duration_ms,
            )
        )
        run.employers_failed += 1
    run.jobs_found += found
    run.jobs_new += new
    run.jobs_closed += closed
    db.commit()
    logger.info(
        "ingestion_employer_done",
        extra={
            "run_id": run.id,
            "employer": slug,
            "status": "failed" if error else "success",
            "jobs_found": found,
            "jobs_new": new,
            "jobs_closed": closed,
            "duration_ms": outcome.duration_ms,
            "error": error,
        },
    )


def list_runs(
    db: Session,
    *,
    limit: int,
    offset: int,
    q: str | None = None,
    status: RunStatus | None = None,
) -> Page[IngestionRunOut]:
    rows, total = repository.list_runs(db, limit=limit, offset=offset, q=q, status=status)
    return Page(
        items=[IngestionRunOut.model_validate(r) for r in rows],
        total=total,
        limit=limit,
        offset=offset,
    )


def last_success_at(db: Session) -> datetime | None:
    """When the last run that fetched at least one employer successfully started."""
    return repository.last_success_at(db)


_FIXES: tuple[tuple[tuple[str, ...], str], ...] = (
    (
        ("selector", "no longer shows", "matched nothing", "item_selector"),
        "The page layout changed or the selector is wrong. Open the careers page, then update "
        "this employer's settings.",
    ),
    (
        ("403", "forbidden", "429", "captcha", "blocked"),
        "The site is blocking automatic requests. Try again later; pause this employer if it "
        "keeps failing.",
    ),
    (
        ("timeout", "timed out", "connecterror", "connection"),
        "The site did not answer in time. This is often temporary: test it again later.",
    ),
    (
        ("404", "not found"),
        "The careers address no longer exists. Find the new page and update the employer.",
    ),
    (
        ("ats_identifier", "identifier"),
        "The ATS identifier looks wrong. Compare it with the link on the employer's careers page.",
    ),
)


def suggest_fix(health: str, error: str | None, failures: int = 0) -> str | None:
    """A plain-words next step for a source that is failing, empty or never scanned."""
    if health == "healthy":
        return None
    if health == "never_run":
        return "Not scanned yet: run a scan, or press Test."
    if health == "empty":
        return (
            "The source works but lists no vacancies. There may be none open right now; if you "
            "expect some, check the careers page and this employer's search settings."
        )
    text = (error or "").lower()
    advice = next(
        (fix for words, fix in _FIXES if any(w in text for w in words)),
        "Press Test to see the exact error.",
    )
    if failures >= 5:
        advice += f" It has failed {failures} scans in a row: consider pausing it."
    return advice


HEALTH_WINDOW = 10
_HEALTH_ORDER = {"failing": 0, "empty": 1, "never_run": 2, "healthy": 3}


def employer_health(db: Session) -> list[EmployerHealth]:
    """One row per active employer: is its source still being fetched successfully?"""
    results: dict[int, list[tuple[EmployerRunStatus, int, str | None, datetime]]] = {}
    for employer_id, status, found, error, started in repository.recent_employer_results(
        db, HEALTH_WINDOW
    ):
        results.setdefault(employer_id, []).append((status, found, error, started))
    last_success = repository.last_success_by_employer(db)
    open_jobs = jobs_service.open_counts_by_employer(db)

    rows: list[EmployerHealth] = []
    for employer in employers_service.employers_for_ingestion(db):
        latest_first = results.get(employer.id, [])
        failures = 0
        for status, *_ in latest_first:
            if status != EmployerRunStatus.failed:
                break
            failures += 1
        health: Literal["healthy", "failing", "empty", "never_run"]
        if not latest_first:
            health = "never_run"
        elif latest_first[0][0] == EmployerRunStatus.failed:
            health = "failing"
        elif latest_first[0][1] == 0:
            health = "empty"
        else:
            health = "healthy"
        rows.append(
            EmployerHealth(
                employer_id=employer.id,
                employer_name=employer.name,
                employer_slug=employer.slug,
                ats_type=employer.ats_type.value,
                health=health,
                consecutive_failures=failures,
                last_run_at=latest_first[0][3] if latest_first else None,
                last_success_at=last_success.get(employer.id),
                last_error=latest_first[0][2] if health == "failing" else None,
                open_jobs=open_jobs.get(employer.id, 0),
                recent=[
                    RecentResult(status=s, jobs_found=f, run_started_at=t)
                    for s, f, _e, t in reversed(latest_first)
                ],
                suggestion=suggest_fix(
                    health, latest_first[0][2] if latest_first else None, failures
                ),
            )
        )
    rows.sort(key=lambda r: (_HEALTH_ORDER[r.health], r.employer_name.lower()))
    return rows


def test_employer(db: Session, employer_id: int, settings: Settings) -> SourceTestOut:
    """Fetches one employer's source right now and reports what came back. Nothing is stored."""
    employer = employers_service.get_entity(db, employer_id)
    outcome = asyncio.run(_fetch_all([employer], settings, max_undated_age_days(db)))[0]
    undated_days = undated_limit(employer.selector_config, max_undated_age_days(db))
    returned = outcome.jobs or []
    now = utcnow()
    jobs = [
        j for j in returned if not is_stale_undated(j.expires_at, j.posted_at, now, undated_days)
    ]
    ok = outcome.error is None
    health = "healthy" if ok and jobs else "empty" if ok else "failing"
    return SourceTestOut(
        ok=ok,
        jobs_found=len(jobs),
        skipped_old=len(returned) - len(jobs),
        sample_titles=[j.title for j in jobs[:5]],
        error=outcome.error,
        suggestion=suggest_fix(health, outcome.error),
        duration_ms=outcome.duration_ms,
    )


def get_run(db: Session, run_id: int) -> IngestionRunDetail:
    run = repository.get_run(db, run_id, with_employers=True)
    if run is None:
        raise NotFoundError(f"Ingestion run {run_id} not found")
    return IngestionRunDetail.model_validate(run)


def get_run_summary(db: Session, run_id: int) -> IngestionRunOut:
    run = repository.get_run(db, run_id)
    if run is None:
        raise NotFoundError(f"Ingestion run {run_id} not found")
    return IngestionRunOut.model_validate(run)


def count_runs(db: Session) -> tuple[int, int]:
    return repository.count_runs(db)


def delete_all_runs(db: Session) -> tuple[int, int]:
    return repository.delete_all_runs(db)


def catch_up_if_stale(session_factory: "sessionmaker[Session]", settings: Settings) -> int | None:
    """Runs one scan now if catch-up is enabled and the last successful scan is stale.

    Meant for API startup on a laptop that is not always on (blocking: call from a thread).
    Returns the run id, or None when nothing was started.
    """
    with session_factory() as db:
        if not prefs.catch_up_on_start(db):
            return None
        last = repository.last_success_at(db)
        threshold = timedelta(hours=prefs.scan_stale_after_hours(db))
        if last is not None and utcnow() - last < threshold:
            return None
        try:
            run = start_run(db)
        except ConflictError:
            return None  # a scan is already running
        run_id = run.id
    logger.info("catch_up_scan_started", extra={"run_id": run_id})
    execute_run(run_id, None, session_factory, settings)
    return run_id

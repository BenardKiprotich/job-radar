"""System health: is every moving part of Job Radar working? (database, migrations, scans,
sources, e-mail, desktop pop-ups, disk). The e-mail check really logs in to the SMTP server (no
message is sent), so its result is cached for a minute."""

import platform
import shutil
import smtplib
import time
from concurrent.futures import Future, ThreadPoolExecutor
from concurrent.futures import TimeoutError as FutureTimeout
from datetime import UTC, datetime
from pathlib import Path

from alembic.config import Config
from alembic.script import ScriptDirectory
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from job_radar.config.settings import Settings
from job_radar.modules.employers.models import Employer
from job_radar.modules.hunt.service import count_decisions
from job_radar.modules.ingestion import service as ingestion_service
from job_radar.modules.jobs.models import Job, JobStatus
from job_radar.modules.notifications import service as notifications_service
from job_radar.modules.system.schemas import CheckOut, Status, SystemHealth
from job_radar.shared import preferences as prefs
from job_radar.shared.utils import utcnow

VERSION = "0.1.0"
STARTED = time.monotonic()
SMTP_CACHE_SECONDS = 60
SMTP_TIMEOUT = 15  # same as sending: a slow link is not a failure
SMTP_SLOW_MS = 30000
_smtp_cache: tuple[float, CheckOut] | None = None
_smtp_future: Future[CheckOut] | None = None
_executor = ThreadPoolExecutor(max_workers=2, thread_name_prefix="smtp-check")
SMTP_WAIT = 3  # seconds the page waits for a background probe
SMTP_WAIT_REFRESH = 25  # ... when you pressed Re-check


def _check(
    id_: str,
    name: str,
    status: Status,
    summary: str,
    detail: str | None = None,
    latency_ms: int | None = None,
    facts: dict[str, str] | None = None,
) -> CheckOut:
    return CheckOut(
        id=id_,
        name=name,
        status=status,
        summary=summary,
        detail=detail,
        latency_ms=latency_ms,
        facts=facts or {},
    )


def _human_bytes(n: float) -> str:
    for unit in ("B", "KB", "MB"):
        if n < 1024:
            return f"{n:.0f} {unit}"
        n /= 1024
    return f"{n:.1f} GB"


def _api(settings: Settings) -> CheckOut:
    uptime = int(time.monotonic() - STARTED)
    return _check(
        "api",
        "API",
        "ok",
        f"Running for {uptime // 3600}h {uptime % 3600 // 60}m",
        facts={
            "Version": VERSION,
            "Environment": settings.environment,
            "Python": platform.python_version(),
        },
    )


def _database(db: Session) -> CheckOut:
    started = time.perf_counter()
    try:
        version = str(db.scalar(text("SHOW server_version")))
        size = int(db.scalar(text("SELECT pg_database_size(current_database())")) or 0)
        jobs = int(db.scalar(select(func.count()).select_from(Job)) or 0)
        open_jobs = int(
            db.scalar(select(func.count()).select_from(Job).where(Job.status == JobStatus.open))
            or 0
        )
        employers = int(db.scalar(select(func.count()).select_from(Employer)) or 0)
    except Exception as exc:  # the whole point is to report any failure
        return _check("database", "Database", "error", "Cannot query the database", str(exc)[:300])
    ms = int((time.perf_counter() - started) * 1000)
    return _check(
        "database",
        "Database",
        "ok",
        f"Connected, answered in {ms} ms",
        latency_ms=ms,
        facts={
            "Server": f"PostgreSQL {version}",
            "Size": _human_bytes(size),
            "Jobs": f"{jobs:,} ({open_jobs:,} open)",
            "Employers": f"{employers:,}",
            "Decisions": f"{count_decisions(db):,}",
        },
    )


def _migrations(db: Session) -> CheckOut:
    try:
        current = db.scalar(text("SELECT version_num FROM alembic_version"))
    except Exception as exc:
        return _check(
            "migrations",
            "Database schema",
            "error",
            "Cannot read the schema version",
            str(exc)[:200],
        )
    head: str | None = None
    try:
        cfg = Config()
        cfg.set_main_option(
            "script_location", str(Path(__file__).resolve().parents[4] / "migrations")
        )
        head = ScriptDirectory.from_config(cfg).get_current_head()
    except Exception:  # packaged without the migrations folder
        head = None
    facts = {"Current": str(current), "Latest": head or "unknown"}
    if head is None:
        return _check("migrations", "Database schema", "ok", f"At revision {current}", facts=facts)
    if current == head:
        return _check("migrations", "Database schema", "ok", "Up to date", facts=facts)
    return _check(
        "migrations",
        "Database schema",
        "warn",
        "Migrations are pending",
        "Run `uv run alembic upgrade head` (or `make migrate`) and restart the API.",
        facts=facts,
    )


def _scans(db: Session) -> CheckOut:
    last = ingestion_service.last_success_at(db)
    limit = prefs.scan_stale_after_hours(db)
    if last is None:
        return _check(
            "scans",
            "Scanning",
            "warn",
            "No successful scan yet",
            "Press “Scan now” in the sidebar.",
        )
    age_h = (utcnow() - last).total_seconds() / 3600
    facts = {
        "Last successful scan": last.astimezone(UTC).strftime("%Y-%m-%d %H:%M UTC"),
        "Warn after": f"{limit} h",
    }
    if age_h > limit:
        return _check(
            "scans",
            "Scanning",
            "warn",
            f"Last scan was {age_h:.0f} h ago",
            "Run a scan to refresh the jobs.",
            facts=facts,
        )
    return _check("scans", "Scanning", "ok", f"Last scan {age_h:.1f} h ago", facts=facts)


def _sources(db: Session) -> CheckOut:
    rows = ingestion_service.employer_health(db)
    count = {
        h: sum(1 for r in rows if r.health == h)
        for h in ("healthy", "failing", "empty", "never_run")
    }
    facts = {
        "Active employers": str(len(rows)),
        "Healthy": str(count["healthy"]),
        "Returning nothing": str(count["empty"]),
        "Never scanned": str(count["never_run"]),
        "Failing": str(count["failing"]),
    }
    if count["failing"]:
        names = ", ".join(r.employer_name for r in rows if r.health == "failing")[:200]
        return _check(
            "sources",
            "Employer sources",
            "warn",
            f"{count['failing']} source{'s' if count['failing'] != 1 else ''} failing",
            f"Failing now: {names}. Details on the Ingestion page.",
            facts=facts,
        )
    return _check(
        "sources",
        "Employer sources",
        "ok",
        f"{count['healthy']} of {len(rows)} healthy",
        facts=facts,
    )


def _smtp_probe(settings: Settings, facts: dict[str, str], has_recipient: bool) -> CheckOut:
    """Logs in to the mail server (no message is sent). Slow links make this take many seconds,
    so it runs in a worker thread and fills the cache."""
    global _smtp_cache
    started = time.perf_counter()
    try:
        with smtplib.SMTP(
            settings.smtp_host or "", settings.smtp_port, timeout=SMTP_TIMEOUT
        ) as smtp:
            smtp.starttls()
            if settings.smtp_username and settings.smtp_password:
                smtp.login(settings.smtp_username, settings.smtp_password)
            smtp.noop()
        ms = int((time.perf_counter() - started) * 1000)
        result = _check(
            "smtp",
            "E-mail (SMTP)",
            "ok",
            f"Login succeeded in {ms / 1000:.1f} s",
            latency_ms=ms,
            facts=facts,
        )
        if ms > SMTP_SLOW_MS:
            result = result.model_copy(
                update={
                    "status": "warn",
                    "detail": "The mail server answers very slowly; alerts may be delayed.",
                }
            )
        elif ms > 5000:
            result = result.model_copy(
                update={"detail": "A slow connection to the mail server; alerts still work."}
            )
        if not has_recipient:
            result = result.model_copy(
                update={
                    "status": "warn",
                    "detail": "Set the address that should receive alerts in Settings.",
                }
            )
    except (smtplib.SMTPException, OSError) as exc:
        result = _check(
            "smtp",
            "E-mail (SMTP)",
            "error",
            "Cannot log in to the mail server",
            f"{type(exc).__name__}: {str(exc)[:200]}",
            facts=facts,
        )
    _smtp_cache = (time.monotonic(), result)
    return result


def _smtp(db: Session, settings: Settings, refresh: bool) -> CheckOut:
    """The e-mail check never holds the page up for long: a result newer than a minute is reused;
    otherwise the probe runs in the background and we wait only a few seconds for it."""
    global _smtp_future
    recipient = prefs.notify_email_to(db)
    if not settings.smtp_host:
        return _check(
            "smtp",
            "E-mail (SMTP)",
            "off",
            "Not configured",
            "Set JOBRADAR_SMTP_HOST, JOBRADAR_SMTP_USERNAME and JOBRADAR_SMTP_PASSWORD in the backend .env.",
        )
    now = time.monotonic()
    if not refresh and _smtp_cache and now - _smtp_cache[0] < SMTP_CACHE_SECONDS:
        return _smtp_cache[1]
    facts = {
        "Server": f"{settings.smtp_host}:{settings.smtp_port}",
        "Sender": settings.smtp_from or settings.smtp_username or "—",
        "Alerts go to": recipient or "— (set an address in Settings)",
        "E-mail alerts": "on" if prefs.notify_email(db) else "off",
    }
    if _smtp_future is None or _smtp_future.done() or refresh:
        _smtp_future = _executor.submit(_smtp_probe, settings, facts, bool(recipient))
    try:
        return _smtp_future.result(timeout=SMTP_WAIT_REFRESH if refresh else SMTP_WAIT)
    except FutureTimeout:
        if _smtp_cache:  # show the last known result while the new one is on its way
            return _smtp_cache[1]
        return _check("smtp", "E-mail (SMTP)", "off", "Checking the mail server…", facts=facts)


def _desktop(db: Session) -> CheckOut:
    enabled, available = prefs.notify_desktop(db), notifications_service.desktop_available()
    if not enabled:
        return _check(
            "desktop",
            "System pop-ups",
            "off",
            "Switched off",
            "In-app notifications (the bell) are always on.",
            facts={"notify-send": "found" if available else "not found"},
        )
    if not available:
        return _check(
            "desktop",
            "System pop-ups",
            "warn",
            "Enabled, but notify-send was not found",
            "Install libnotify (notify-send) or switch pop-ups off in Settings.",
        )
    return _check("desktop", "System pop-ups", "ok", "Enabled (notify-send found)")


def _disk() -> CheckOut:
    usage = shutil.disk_usage(Path.cwd())
    free_gb = usage.free / 1024**3
    facts = {"Free": f"{free_gb:.1f} GB", "Total": f"{usage.total / 1024**3:.0f} GB"}
    if free_gb < 1:
        return _check(
            "disk",
            "Disk space",
            "warn",
            f"Only {free_gb:.1f} GB free",
            "Free some space so the database can keep growing.",
            facts=facts,
        )
    return _check("disk", "Disk space", "ok", f"{free_gb:.0f} GB free", facts=facts)


def system_health(db: Session, settings: Settings, *, refresh: bool = False) -> SystemHealth:
    database = _database(db)
    checks = [_api(settings), database]
    if database.status == "ok":
        checks += [_migrations(db), _scans(db), _sources(db)]
    checks += [_smtp(db, settings, refresh), _desktop(db), _disk()]
    if database.status == "error":
        overall = "down"
    elif any(c.status in ("warn", "error") for c in checks):
        overall = "degraded"
    else:
        overall = "ok"
    return SystemHealth(
        generated_at=datetime.now(UTC),
        overall=overall,
        version=VERSION,
        uptime_seconds=int(time.monotonic() - STARTED),
        checks=checks,
    )

"""Announces new high-scoring jobs after a scan (desktop notification and/or e-mail).

Free and local: `notify-send` on the desktop, and plain SMTP (stdlib) for e-mail. Failures are
logged and never fail a scan.
"""

import logging
import shutil
import smtplib
import subprocess
from collections.abc import Sequence
from email.message import EmailMessage

from sqlalchemy import delete, func, select, update
from sqlalchemy.orm import Session, sessionmaker

from job_radar.config.settings import Settings
from job_radar.modules.employers import service as employers_service
from job_radar.modules.hunt import service as hunt_service
from job_radar.modules.hunt.schemas import HuntJob
from job_radar.modules.ingestion import repository as ingestion_repository
from job_radar.modules.ingestion.models import EmployerRunStatus
from job_radar.modules.jobs import service as jobs_service
from job_radar.modules.notifications import email_template
from job_radar.modules.notifications.models import AppNotification
from job_radar.modules.notifications.schemas import (
    BestMatch,
    BestMatchesOut,
    ChannelResult,
    NotificationList,
    NotificationOut,
    TestNotificationOut,
)
from job_radar.shared import preferences as prefs
from job_radar.shared.utils import utcnow

logger = logging.getLogger(__name__)

MAX_LISTED = 5
MAX_EMAIL_JOBS = 10
SEND_ATTEMPTS = 2
SEND_TIMEOUT = 30


def desktop_available() -> bool:
    return shutil.which("notify-send") is not None


def email_configured(settings: Settings, db: Session | None = None) -> bool:
    recipient = (
        prefs.notify_email_to(db)
        if db is not None
        else (settings.notify_email_to or settings.smtp_from)
    )
    return bool(settings.smtp_host and recipient)


def send_desktop(title: str, body: str) -> ChannelResult:
    exe = shutil.which("notify-send")
    if exe is None:
        return ChannelResult(channel="desktop", ok=False, detail="notify-send is not installed")
    try:
        subprocess.run([exe, "--app-name=Job Radar", title, body], timeout=5, check=True)
    except (subprocess.SubprocessError, OSError) as exc:
        return ChannelResult(channel="desktop", ok=False, detail=str(exc))
    return ChannelResult(channel="desktop", ok=True, detail="sent")


def send_email(
    settings: Settings,
    subject: str,
    body: str,
    recipient: str | None = None,
    html: str | None = None,
    attachments: Sequence[tuple[str, bytes, str]] = (),
) -> ChannelResult:
    """`attachments` are (file name, content, MIME type) triples, e.g. ("a.pdf", data, "application/pdf")."""
    recipient = recipient or settings.notify_email_to or settings.smtp_from
    if not settings.smtp_host or not recipient:
        return ChannelResult(
            channel="email",
            ok=False,
            detail="Set JOBRADAR_SMTP_HOST in the backend .env and an address in Settings",
        )
    message = EmailMessage()
    message["Subject"] = subject
    message["From"] = settings.smtp_from or settings.smtp_username or recipient
    message["To"] = recipient
    message.set_content(body)
    if html:
        message.add_alternative(html, subtype="html")
    for filename, content, mime in attachments:
        maintype, _, subtype = mime.partition("/")
        message.add_attachment(content, maintype=maintype, subtype=subtype, filename=filename)
    last_error = ""
    for _attempt in range(SEND_ATTEMPTS):  # a slow link often fails once and works the next time
        try:
            with smtplib.SMTP(
                settings.smtp_host or "", settings.smtp_port, timeout=SEND_TIMEOUT
            ) as smtp:
                smtp.starttls()
                if settings.smtp_username and settings.smtp_password:
                    smtp.login(settings.smtp_username, settings.smtp_password)
                smtp.send_message(message)
            return ChannelResult(channel="email", ok=True, detail=f"sent to {recipient}")
        except smtplib.SMTPAuthenticationError as exc:
            return ChannelResult(channel="email", ok=False, detail=f"Login refused: {exc}")
        except (smtplib.SMTPException, OSError) as exc:
            last_error = f"{type(exc).__name__}: {exc}"
    return ChannelResult(
        channel="email",
        ok=False,
        detail=f"Could not send after {SEND_ATTEMPTS} tries ({last_error})",
    )


def record(db: Session, kind: str, title: str, body: str, link: str | None = None) -> None:
    """Adds a notification to the in-app list (the bell). Always on."""
    db.add(AppNotification(kind=kind, title=title[:200], body=body, link=link))
    db.commit()


def list_notifications(db: Session, limit: int = 50) -> NotificationList:
    rows = db.scalars(
        select(AppNotification).order_by(AppNotification.id.desc()).limit(limit)
    ).all()
    unread = db.scalar(select(func.count()).where(AppNotification.read_at.is_(None))) or 0
    return NotificationList(
        unread=int(unread),
        items=[
            NotificationOut(
                id=r.id,
                kind=r.kind,
                title=r.title,
                body=r.body,
                link=r.link,
                created_at=r.created_at,
                read=r.read_at is not None,
            )
            for r in rows
        ],
    )


def mark_read(db: Session, ids: list[int] | None) -> NotificationList:
    stmt = update(AppNotification).where(AppNotification.read_at.is_(None)).values(read_at=utcnow())
    if ids is not None:
        stmt = stmt.where(AppNotification.id.in_(ids))
    db.execute(stmt)
    db.commit()
    return list_notifications(db)


def clear_notifications(db: Session) -> None:
    db.execute(delete(AppNotification))
    db.commit()


def _deliver(
    db: Session,
    settings: Settings,
    title: str,
    body: str,
    kind: str = "info",
    link: str | None = None,
    email: tuple[str, str] | None = None,
) -> list[ChannelResult]:
    """`email` is an optional (plain text, html) pair used for the e-mail instead of `body`."""
    record(db, kind, title, body, link)
    results: list[ChannelResult] = [
        ChannelResult(channel="app", ok=True, detail="added to the bell")
    ]
    if prefs.notify_desktop(db):
        results.append(send_desktop(title, body))
    if prefs.notify_email(db):
        text, html = email if email else (body, None)
        results.append(send_email(settings, title, text, prefs.notify_email_to(db), html))
    return results


def compose(matches: list[HuntJob]) -> tuple[str, str]:
    title = f"Job Radar: {len(matches)} new match{'es' if len(matches) != 1 else ''}"
    lines = [f"{m.score} · {m.title} — {m.employer_name}" for m in matches[:MAX_LISTED]]
    if len(matches) > MAX_LISTED:
        lines.append(f"…and {len(matches) - MAX_LISTED} more")
    return title, "\n".join(lines)


def new_matches(db: Session, settings: Settings, run_id: int) -> list[HuntJob]:
    """Jobs first seen in this run that fit your criteria and score at least the threshold."""
    min_score = prefs.notify_min_score(db)
    run = ingestion_repository.get_run(db, run_id)
    if min_score <= 0 or run is None:
        return []
    fresh = jobs_service.new_jobs(
        db, since=run.started_at, limit=500, offset=0, role_keywords=prefs.role_keywords(db)
    )
    fresh_ids = {j.id for j in fresh.items}
    hunt = hunt_service.build_hunt(db, settings.hunt_profile_path)
    return [
        j
        for j in hunt.items
        if j.job_id in fresh_ids
        and j.score >= min_score
        and j.filtered_reason is None
        and j.decision is None
    ]


def notify_after_run(
    session_factory: "sessionmaker[Session]", settings: Settings, run_id: int
) -> list[ChannelResult]:
    with session_factory() as db:
        matches = new_matches(db, settings, run_id)
        if not matches:
            return []
        title, body = compose(matches)
        email = email_template.matches_email(
            matches[:MAX_EMAIL_JOBS],
            heading=f"{len(matches)} new match{'es' if len(matches) != 1 else ''} for you",
            intro=(
                f"These jobs appeared in the latest scan and score at least "
                f"{prefs.notify_min_score(db)} on your profile."
            ),
            app_url=settings.app_url,
        )
        results = _deliver(db, settings, title, body, "matches", "/hunt", email)
    logger.info(
        "notifications_sent",
        extra={
            "run_id": run_id,
            "matches": len(matches),
            "results": [r.model_dump() for r in results],
        },
    )
    return results


_HISTORY = 10


def _streak(results: list[tuple[EmployerRunStatus, int, str | None]]) -> tuple[int, str]:
    """(consecutive bad runs counted back from the latest, description of the problem).

    Bad = the fetch failed, or it worked but returned no jobs for an employer that had jobs
    earlier in the window (an employer that never had any is simply not hiring).
    """
    had_jobs = any(s is EmployerRunStatus.success and n > 0 for s, n, _ in results)
    streak, reason = 0, ""
    for status, found, error in results:  # newest first
        failed = status is EmployerRunStatus.failed
        empty = status is EmployerRunStatus.success and found == 0 and had_jobs
        if not (failed or empty):
            break
        if streak == 0:
            reason = (error or "fetch failed") if failed else "returned no jobs"
        streak += 1
    return streak, reason


def source_problems(db: Session, threshold: int) -> dict[str, tuple[str, int, str]]:
    """{slug: (employer name, bad runs in a row, reason)} for sources at or past `threshold`."""
    if threshold <= 0:
        return {}
    by_employer: dict[int, list[tuple[EmployerRunStatus, int, str | None]]] = {}
    for employer_id, status, found, error, _started in ingestion_repository.recent_employer_results(
        db, _HISTORY
    ):
        by_employer.setdefault(employer_id, []).append((status, found, error))
    problems: dict[str, tuple[str, int, str]] = {}
    for employer in employers_service.employers_for_ingestion(db):
        streak, reason = _streak(by_employer.get(employer.id, []))
        if streak >= threshold:
            problems[employer.slug] = (employer.name, streak, reason)
    return problems


def notify_source_problems(
    session_factory: "sessionmaker[Session]", settings: Settings
) -> list[ChannelResult]:
    """Tells you once when a source starts failing; stays quiet until it recovers and breaks again."""
    with session_factory() as db:
        problems = source_problems(db, prefs.source_alert_after_runs(db))
        already = prefs.get_override(db, prefs.SOURCE_ALERT_STATE)
        known = set(already) if isinstance(already, list) else set()
        fresh = {slug: p for slug, p in problems.items() if slug not in known}
        prefs.set_override(db, prefs.SOURCE_ALERT_STATE, sorted(problems) or None)
        db.commit()
        if not fresh:
            return []
        title = f"Job Radar: {len(fresh)} source{'s' if len(fresh) != 1 else ''} need attention"
        body = "\n".join(
            f"{name}: {reason} ({streak} scans in a row)" for name, streak, reason in fresh.values()
        )
        email = email_template.message_email(
            title.removeprefix("Job Radar: ").capitalize(),
            [
                f"{name}: {reason} ({streak} scans in a row)"
                for name, streak, reason in fresh.values()
            ],
            app_url=settings.app_url,
            link_path="/system",
            link_label="Open System health",
        )
        results = _deliver(db, settings, title, body, "source", "/system", email)
    logger.info(
        "source_alerts_sent",
        extra={"employers": sorted(fresh), "results": [r.model_dump() for r in results]},
    )
    return results


BEST_LIMIT = 5


def best_matches(db: Session, settings: Settings, limit: int = BEST_LIMIT) -> list[HuntJob]:
    """The best jobs right now, new or not: inside your criteria, not yet decided on, scoring at
    least your alert threshold (or any score when alerts are off)."""
    floor = max(prefs.notify_min_score(db), 1)
    hunt = hunt_service.build_hunt(db, settings.hunt_profile_path)
    picks = [
        j
        for j in hunt.items  # already best fit first
        if j.score >= floor and j.filtered_reason is None and j.decision is None
    ]
    return picks[:limit]


def send_best_matches(db: Session, settings: Settings, limit: int = BEST_LIMIT) -> BestMatchesOut:
    """Sends the current best matches to every enabled channel (the bell always)."""
    picks = best_matches(db, settings, limit)
    if not picks:
        return BestMatchesOut(matches=[], results=[])
    title = f"Job Radar: your {len(picks)} best match{'es' if len(picks) != 1 else ''} right now"
    body = "\n\n".join(
        f"{m.score} · {m.title} — {m.employer_name}"
        + (f" ({m.location})" if m.location else "")
        + f"\n{m.apply_url}"
        for m in picks
    )
    email = email_template.matches_email(
        picks,
        heading=f"Your {len(picks)} best match{'es' if len(picks) != 1 else ''} right now",
        intro="The highest-scoring open jobs inside your criteria that you haven't acted on yet.",
        app_url=settings.app_url,
    )
    results = _deliver(db, settings, title, body, "matches", "/hunt", email)
    return BestMatchesOut(
        matches=[
            BestMatch(job_id=m.job_id, title=m.title, employer_name=m.employer_name, score=m.score)
            for m in picks
        ],
        results=results,
    )


def send_test(db: Session, settings: Settings) -> TestNotificationOut:
    email = email_template.message_email(
        "Test notification",
        ["If you can read this, e-mail alerts from Job Radar work."],
        app_url=settings.app_url,
        link_path="/settings?tab=scans",
        link_label="Open notification settings",
    )
    results = _deliver(
        db,
        settings,
        "Test notification",
        "If you can read this, notifications work.",
        "test",
        "/settings?tab=scans",
        email,
    )
    return TestNotificationOut(results=results)

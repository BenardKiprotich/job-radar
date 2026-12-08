"""Applications report: which jobs you applied for, as rows, as a PDF, and by e-mail."""

import re
from datetime import UTC, date, datetime
from zoneinfo import ZoneInfo

from sqlalchemy.orm import Session

from job_radar.config.settings import Settings
from job_radar.modules.apply.cvdoc import CvFormatError, parse
from job_radar.modules.hunt import report
from job_radar.modules.hunt import service as hunt_service
from job_radar.modules.hunt.models import DecisionType
from job_radar.modules.hunt.report import ApplicationRow
from job_radar.modules.hunt.schemas import TrackedJob
from job_radar.modules.notifications import service as notifications
from job_radar.shared import preferences as prefs
from job_radar.shared.exceptions import BadRequestError, ServiceUnavailableError
from job_radar.shared.utils import local_today, utcnow

APPLIED_STAGES = (
    DecisionType.applied,
    DecisionType.interview,
    DecisionType.offer,
    DecisionType.rejected,
)
_ADDRESS = re.compile(r"^[^@\s,;<>()\[\]\\\"]+@[^@\s,;<>()\[\]\\\"]+\.[^@\s,;<>()\[\]\\\"]+$")
SCOPE = {
    None: "All jobs you applied for",
    DecisionType.applied: "Waiting for a reply",
    DecisionType.interview: "At interview stage",
    DecisionType.offer: "Offers",
    DecisionType.rejected: "Rejected",
}


def valid_address(value: str) -> bool:
    """One plain address: no name part, no second address, nothing that could add a header."""
    return len(value) <= 254 and bool(_ADDRESS.match(value))


def _closing_note(item: TrackedJob, today: date, closing: date | None) -> str:
    if closing is None:
        return ""
    if not item.is_live:
        return "closed"
    left = (closing - today).days
    if left < 0:
        return "closed"
    if left == 0:
        return "closes today"
    return f"in {left} day{'s' * (left != 1)}"


def rows(
    db: Session, settings: Settings, stage: DecisionType | None = None
) -> list[ApplicationRow]:
    """One row per job you applied for (any job that has been through the applied stage),
    oldest application first so the numbers stay put when you apply for something new."""
    zone = ZoneInfo(settings.timezone)
    today = local_today(settings.timezone)
    found: list[tuple[datetime, int, ApplicationRow]] = []
    for item in hunt_service.tracker(db).items:
        applied_events = [e.at for e in item.history if e.stage == DecisionType.applied]
        if not applied_events and item.decision not in APPLIED_STAGES:
            continue  # only saved, or ruled out: not an application
        if stage is not None and item.decision != stage:
            continue
        applied_at = min(applied_events) if applied_events else item.stage_changed_at
        closing = item.expires_at.astimezone(UTC).date() if item.expires_at else None
        found.append(
            (
                applied_at,
                item.job_id,
                ApplicationRow(
                    employer=item.employer_name,
                    title=item.title,
                    url=item.url,
                    location=item.location,
                    applied_on=applied_at.astimezone(zone).date(),
                    status=item.decision.value,
                    closing=closing,
                    closing_note=_closing_note(item, today, closing),
                    follow_up=item.follow_up_on,
                    note=item.note,
                ),
            )
        )
    return [row for _, _, row in sorted(found, key=lambda f: (f[0], f[1]))]


def _person(db: Session) -> str | None:
    cv = prefs.cv_text(db)
    if not cv:
        return None
    try:
        return parse(cv).name.title()
    except CvFormatError:
        return None


def pdf(
    db: Session, settings: Settings, stage: DecisionType | None = None
) -> tuple[bytes, str, int]:
    """(PDF bytes, file name, number of applications)."""
    listed = rows(db, settings, stage)
    now = utcnow()
    data = report.build_pdf(
        listed,
        generated_at=now.astimezone(ZoneInfo(settings.timezone)),
        timezone_name=settings.timezone,
        person=_person(db),
        scope=SCOPE[stage],
    )
    return data, f"job-applications-{local_today(settings.timezone, now):%Y-%m-%d}.pdf", len(listed)


def email(
    db: Session,
    settings: Settings,
    to: str | None,
    message: str | None,
    stage: DecisionType | None = None,
) -> tuple[str, str, int]:
    """Send the PDF as an attachment. (recipient, file name, number of applications)."""
    recipient = (to or "").strip() or prefs.notify_email_to(db)
    if not recipient:
        raise BadRequestError("Enter an address, or set one under Settings > Notifications.")
    if not valid_address(recipient):
        raise BadRequestError("That is not a valid e-mail address (one address, no name part).")
    if not settings.smtp_host:
        raise BadRequestError(
            "E-mail is not set up: add JOBRADAR_SMTP_HOST (and the login) to the backend .env."
        )
    data, filename, count = pdf(db, settings, stage)
    today = local_today(settings.timezone)
    lines = [
        f"Attached: your Job Radar applications report ({count} application{'s' * (count != 1)}, {today:%d %b %Y}).",
    ]
    if message and message.strip():
        lines += ["", message.strip()]
    result = notifications.send_email(
        settings,
        f"Job applications ({count}) - {today:%d %b %Y}",
        "\n".join(lines) + "\n",
        recipient=recipient,
        attachments=[(filename, data, "application/pdf")],
    )
    if not result.ok:
        raise ServiceUnavailableError(f"The e-mail was not sent: {result.detail}")
    return recipient, filename, count

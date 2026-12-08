"""The employer inbox: careers pages to look at, checked with the existing discovery."""

import re
from urllib.parse import urlsplit

from sqlalchemy import select
from sqlalchemy.orm import Session

from job_radar.config.settings import Settings
from job_radar.modules.discovery import service as discovery
from job_radar.modules.discovery.detect import detect_in_text
from job_radar.modules.discovery.models import EmployerSuggestion
from job_radar.modules.discovery.schemas import (
    DiscoverOut,
    SuggestionIn,
    SuggestionOut,
    SuggestionScanOut,
)
from job_radar.modules.employers import service as employers_service
from job_radar.modules.employers.models import Employer
from job_radar.modules.employers.schemas import EmployerCreate, EmployerOut
from job_radar.modules.jobs.models import Job, live_filter
from job_radar.shared import preferences as prefs
from job_radar.shared.exceptions import BadRequestError, ConflictError, NotFoundError
from job_radar.shared.utils import utcnow

_URL = re.compile(r"https?://[^\s)>\]\"']+")
_CAREERS_HOST = re.compile(r"career|jobs?\.|recruit|talent|apply|hire|vacanc|portal", re.IGNORECASE)


def _out(row: EmployerSuggestion) -> SuggestionOut:
    return SuggestionOut(
        id=row.id,
        careers_url=row.careers_url,
        name=row.name,
        note=row.note,
        source=row.source,
        status=row.status,
        discovery=DiscoverOut.model_validate(row.discovery) if row.discovery else None,
        employer_id=row.employer_id,
        created_at=row.created_at,
    )


def _get(db: Session, suggestion_id: int) -> EmployerSuggestion:
    row = db.get(EmployerSuggestion, suggestion_id)
    if row is None:
        raise NotFoundError(f"Suggestion {suggestion_id} not found")
    return row


def _normalise(url: str) -> str:
    parts = urlsplit(url.strip())
    return f"{parts.scheme.lower()}://{(parts.hostname or '').lower()}{parts.path.rstrip('/')}"


def list_suggestions(db: Session, status: str | None) -> list[SuggestionOut]:
    stmt = select(EmployerSuggestion).order_by(EmployerSuggestion.id.desc())
    if status:
        stmt = stmt.where(EmployerSuggestion.status == status)
    return [_out(r) for r in db.scalars(stmt)]


def add(db: Session, body: SuggestionIn, settings: Settings) -> SuggestionOut:
    """Check the page (nothing is saved if it cannot be checked) and keep it in the inbox."""
    url = _normalise(body.careers_url)
    if db.scalar(select(EmployerSuggestion.id).where(EmployerSuggestion.careers_url == url)):
        raise ConflictError("That page is already in your inbox.")
    found = discovery.discover(db, url, settings)
    row = EmployerSuggestion(
        careers_url=url,
        name=body.name,
        note=body.note,
        source="manual",
        status="new",
        discovery=found.model_dump(mode="json"),
    )
    db.add(row)
    db.commit()
    return _out(row)


def recheck(db: Session, suggestion_id: int, settings: Settings) -> SuggestionOut:
    row = _get(db, suggestion_id)
    row.discovery = discovery.discover(db, row.careers_url, settings).model_dump(mode="json")
    db.commit()
    return _out(row)


def _free_slug(db: Session, slug: str) -> str:
    candidate, n = slug, 1
    while db.scalar(select(Employer.id).where(Employer.slug == candidate)):
        n += 1
        candidate = f"{slug}-{n}"
    return candidate


def accept(db: Session, suggestion_id: int, settings: Settings) -> EmployerOut:
    """Create the employer from what the page was found to use. Only for a source that was
    detected and read: anything else needs its selectors set by hand on the Employers page."""
    row = _get(db, suggestion_id)
    if row.status == "accepted":
        raise ConflictError("Already accepted.")
    found = discovery.discover(db, row.careers_url, settings)
    row.discovery = found.model_dump(mode="json")
    if not (found.detected and found.verified and found.ats_type):
        db.commit()
        raise BadRequestError(
            "No supported job source was found on that page, or it could not be read. "
            "Add the employer on the Employers page with selectors, or dismiss this."
        )
    if found.already_tracked_as:
        db.commit()
        raise ConflictError(f"Already tracked as '{found.already_tracked_as}'.")
    employer = employers_service.create_employer(
        db,
        EmployerCreate(
            name=row.name or found.suggested_name,
            slug=_free_slug(db, found.suggested_slug),
            careers_url=row.careers_url,
            ats_type=found.ats_type,
            ats_identifier=found.ats_identifier,
            selector_config=found.selector_config,
            country=None,
            is_active=True,
        ),
    )
    row.status, row.employer_id = "accepted", employer.id
    db.commit()
    return employer


def dismiss(db: Session, suggestion_id: int) -> SuggestionOut:
    row = _get(db, suggestion_id)
    row.status = "dismissed"
    db.commit()
    return _out(row)


def delete(db: Session, suggestion_id: int) -> None:
    db.delete(_get(db, suggestion_id))
    db.commit()


def scan_adverts(db: Session) -> SuggestionScanOut:
    """Add careers pages linked from live adverts that are not an employer you track: an
    advert that says "apply at <ATS board>" or "careers.<company>" points at another employer.
    Plain text and URL rules only; nothing is fetched until you check a suggestion."""
    known = {
        (urlsplit(c).hostname or "").removeprefix("www.")
        for c in db.scalars(select(Employer.careers_url))
    }
    have = set(db.scalars(select(EmployerSuggestion.careers_url)))
    jobs = db.scalars(select(Job).where(live_filter(utcnow(), prefs.max_undated_age_days(db))))
    unknown: dict[str, str] = {}
    for job in jobs:
        for raw in _URL.findall(job.description_text or ""):
            url = raw.rstrip(".,;")
            host = (urlsplit(url).hostname or "").removeprefix("www.").lower()
            if host and host not in known and host not in unknown:
                unknown[host] = url
    added = 0
    for host, url in unknown.items():
        if not (detect_in_text(url) or _CAREERS_HOST.search(host)):
            continue
        normalised = _normalise(url)
        if normalised in have:
            continue
        db.add(
            EmployerSuggestion(
                careers_url=normalised,
                name=None,
                note="Linked from a live job advert.",
                source="advert",
                status="new",
                discovery=None,
            )
        )
        have.add(normalised)
        added += 1
    db.commit()
    return SuggestionScanOut(added=added, examined_hosts=len(unknown))

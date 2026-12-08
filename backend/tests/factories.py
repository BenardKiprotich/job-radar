"""Helpers that insert rows directly, for tests."""

from datetime import datetime
from typing import Any

from sqlalchemy.orm import Session

from job_radar.modules.employers.models import AtsType, Employer
from job_radar.modules.jobs.models import Job, JobStatus
from job_radar.shared.utils import normalize_text, sha256_hex, utcnow


def make_employer(db: Session, slug: str = "acme", **overrides: Any) -> Employer:
    fields: dict[str, Any] = {
        "name": slug.title(),
        "slug": slug,
        "careers_url": f"https://{slug}.example.com/careers",
        "ats_type": AtsType.greenhouse,
        "ats_identifier": slug,
    }
    fields.update(overrides)
    employer = Employer(**fields)
    db.add(employer)
    db.commit()
    return employer


def make_job(
    db: Session,
    employer: Employer,
    external_id: str,
    title: str = "Backend Engineer",
    **overrides: Any,
) -> Job:
    now: datetime = overrides.pop("now", utcnow())
    fields: dict[str, Any] = {
        "employer_id": employer.id,
        "external_id": external_id,
        "title": title,
        "normalized_title": normalize_text(title),
        "description_text": "",
        "url": f"https://{employer.slug}.example.com/jobs/{external_id}",
        "status": JobStatus.open,
        "first_seen_at": now,
        "last_seen_at": now,
        "content_hash": sha256_hex(title),
    }
    fields.update(overrides)
    job = Job(**fields)
    db.add(job)
    db.commit()
    return job

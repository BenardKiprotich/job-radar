"""Job read-side business logic. (Writes happen in the ingestion module.)"""

import csv
import io
import logging
from collections.abc import Sequence
from dataclasses import dataclass, field, replace
from datetime import UTC, date, datetime, timedelta

from sqlalchemy.orm import Session

from job_radar.modules.jobs import history, repository
from job_radar.modules.jobs import privacy as privacy_rules
from job_radar.modules.jobs.enrich import (
    canonical_employment_type,
    extract_salary,
    infer_employment_type,
)
from job_radar.modules.jobs.models import Job, JobStatus
from job_radar.modules.jobs.regions import is_kenya_job
from job_radar.modules.jobs.repository import JobFilters
from job_radar.modules.jobs.roles import RoleMatcher, postgres_pattern
from job_radar.modules.jobs.schemas import (
    DiffLineOut,
    FieldChangeOut,
    JobChangeOut,
    JobHistory,
    JobOut,
    PrivacyFlagOut,
    PrivacyOut,
    PurgeOut,
)
from job_radar.modules.sources.base import RawJob, is_expired
from job_radar.shared.exceptions import BadRequestError, NotFoundError
from job_radar.shared.schemas import Page, Region
from job_radar.shared.utils import ensure_utc, normalize_text, sha256_hex, utcnow

logger = logging.getLogger(__name__)

DEFAULT_SORT = "-first_seen_at"


def _page(
    db: Session,
    filters: JobFilters,
    sort: str,
    limit: int,
    offset: int,
    kenya_first: bool = True,
    role_keywords: Sequence[str] = (),
    role_first: bool = True,
) -> Page[JobOut]:
    rows, total = repository.search(
        db,
        filters,
        sort=sort,
        limit=limit,
        offset=offset,
        kenya_first=kenya_first,
        role_pattern=postgres_pattern(role_keywords) if role_first else None,
    )
    matcher = RoleMatcher(role_keywords)
    duplicates = repository.duplicate_counts(db, filters, rows)
    items = []
    for row in rows:
        item = JobOut.model_validate(row)
        item.role_match = matcher.matches(row.title)
        item.duplicates = duplicates.get(row.id, 0)
        items.append(item)
    return Page(items=items, total=total, limit=limit, offset=offset)


def search_jobs(
    db: Session,
    filters: JobFilters,
    *,
    sort: str = DEFAULT_SORT,
    limit: int,
    offset: int,
    kenya_first: bool = True,
    role_keywords: Sequence[str] = (),
    role_first: bool = True,
) -> Page[JobOut]:
    filters = replace(
        filters,
        first_seen_from=ensure_utc(filters.first_seen_from) if filters.first_seen_from else None,
        first_seen_to=ensure_utc(filters.first_seen_to) if filters.first_seen_to else None,
    )
    return _page(db, filters, sort, limit, offset, kenya_first, role_keywords, role_first)


EXPORT_COLUMNS = (
    "id", "employer", "title", "location", "employment_type", "salary", "posted_at",
    "expires_at", "first_seen_at", "is_kenya", "role_match", "url",
)  # fmt: skip


def export_csv(
    db: Session,
    filters: JobFilters,
    *,
    sort: str,
    kenya_first: bool,
    role_keywords: Sequence[str],
    role_first: bool,
    limit: int,
) -> str:
    """The same jobs `search_jobs` would list, as CSV text (one row per job, no paging)."""
    page = search_jobs(
        db,
        filters,
        sort=sort,
        limit=limit,
        offset=0,
        kenya_first=kenya_first,
        role_keywords=role_keywords,
        role_first=role_first,
    )
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(EXPORT_COLUMNS)
    for j in page.items:
        writer.writerow(
            [
                j.id, j.employer_name, j.title, j.location or "", j.employment_type or "",
                j.salary_text or "",
                j.posted_at.date().isoformat() if j.posted_at else "",
                j.expires_at.date().isoformat() if j.expires_at else "",
                j.first_seen_at.date().isoformat(), j.is_kenya, j.role_match, j.url,
            ]
        )  # fmt: skip
    return out.getvalue()


def get_job_history(db: Session, job_id: int) -> JobHistory:
    job = repository.get_live(db, job_id)
    if job is None:
        raise NotFoundError(f"Job {job_id} not found")
    found = history.changes(job, repository.revisions(db, job.id))
    return JobHistory(
        job_id=job.id,
        changes=[
            JobChangeOut(
                changed_at=c.changed_at,
                fields=[
                    FieldChangeOut(field=f.field, before=f.before, after=f.after) for f in c.fields
                ],
                description_diff=[DiffLineOut(op=d.op, text=d.text) for d in c.description_diff],
            )
            for c in found
        ],
    )


def _tracked_job(db: Session, job_id: int) -> Job | None:
    """A closed or expired job you have a decision on (applied, interview...): its advert stays
    readable after it leaves the jobs list."""
    from sqlalchemy import select

    from job_radar.modules.hunt.models import JobDecision

    job = repository.get(db, job_id)
    if job is None:
        return None
    tracked = db.scalars(
        select(JobDecision.id).where(
            JobDecision.employer_id == job.employer_id,
            JobDecision.external_id == job.external_id,
        )
    ).first()
    return job if tracked is not None else None


def get_job(db: Session, job_id: int, role_keywords: Sequence[str] = ()) -> JobOut:
    job = repository.get_live(db, job_id)
    if job is None:
        job = _tracked_job(db, job_id)
    if job is None:  # unknown, closed or expired and not tracked: all look the same
        raise NotFoundError(f"Job {job_id} not found")
    item = JobOut.model_validate(job)
    item.role_match = RoleMatcher(role_keywords).matches(job.title)
    return item


def new_jobs(
    db: Session,
    *,
    since: datetime | None,
    limit: int,
    offset: int,
    region: Region | None = None,
    role_keywords: Sequence[str] = (),
) -> Page[JobOut]:
    """Open jobs first seen at or after `since` (default: the last 24 hours), Kenya first."""
    start = ensure_utc(since) if since else utcnow() - timedelta(hours=24)
    filters = JobFilters(first_seen_from=start, region=region)
    return _page(db, filters, DEFAULT_SORT, limit, offset, True, role_keywords, True)


# --- Freshness logic (write side, called by the ingestion module) -------------------------


@dataclass
class SyncResult:
    found: int = 0
    new: int = 0
    updated: int = 0
    reopened: int = 0
    closed: int = 0
    seen_job_ids: list[int] = field(default_factory=list)
    # Mass-close guard: how many open jobs were NOT closed although the source did not list them.
    close_skipped: int = 0
    open_before: int = 0
    source_listed: int = 0


@dataclass(frozen=True)
class CloseGuard:
    """Suspect a partial response when far fewer jobs come back than are currently open."""

    ratio: float = 0.5
    min_open: int = 5
    grace_days: int = 7


def content_hash(raw: RawJob) -> str:
    """Hash of every field we store, so any change in the posting is detected."""
    return sha256_hex(
        raw.title,
        raw.location or "",
        str(raw.is_remote),
        raw.department or "",
        raw.employment_type or "",
        raw.description_text,
        raw.url,
        raw.posted_at.isoformat() if raw.posted_at else "",
        raw.salary_text or "",
        raw.expires_at.isoformat() if raw.expires_at else "",
    )


def _apply_content(job: Job, raw: RawJob, digest: str) -> None:
    job.title = raw.title
    job.normalized_title = normalize_text(raw.title)
    job.location = raw.location
    job.is_remote = raw.is_remote
    job.department = raw.department
    # Only fill gaps, and only from what the posting itself states.
    job.employment_type = canonical_employment_type(raw.employment_type) or infer_employment_type(
        raw.title, raw.description_text
    )
    job.description_text = raw.description_text
    job.url = raw.url
    job.posted_at = raw.posted_at
    job.salary_text = raw.salary_text or extract_salary(raw.description_text)
    job.expires_at = raw.expires_at
    job.content_hash = digest


def sync_employer_jobs(
    db: Session,
    employer_id: int,
    raw_jobs: Sequence[RawJob],
    now: datetime,
    employer_country: str | None = None,
    *,
    guard: CloseGuard | None = None,
    known_gone: frozenset[str] = frozenset(),
) -> SyncResult:
    """Applies one SUCCESSFUL fetch of an employer's board to the database.

    - every returned job is upserted, `last_seen_at = now`, status open;
    - previously closed jobs that reappear are reopened;
    - changed content (hash) updates the stored fields;
    - open jobs that were NOT returned are closed, except that a suspiciously small response
      (see `CloseGuard`) only closes jobs that have been absent for `grace_days`;
    - `known_gone` ids (listed by the source but dropped upstream, e.g. stale undated postings)
      are always closed.
    Never call this for a failed fetch: absence of data must not close anything.
    The caller owns the transaction (this only flushes).
    """
    existing = repository.by_external_id(db, employer_id)
    # Postings past their application deadline are not live even if a feed still lists them;
    # leaving them out of `returned` closes any open copy.
    returned = {
        raw.external_id: raw for raw in raw_jobs if not is_expired(raw.expires_at, now)
    }  # also de-duplicates by external id
    source_ids = {raw.external_id for raw in raw_jobs} | set(known_gone)
    open_before = sum(1 for job in existing.values() if job.status is JobStatus.open)
    result = SyncResult(found=len(returned), open_before=open_before, source_listed=len(source_ids))
    touched: list[Job] = []

    for external_id, raw in returned.items():
        digest = content_hash(raw)
        job = existing.get(external_id)
        if job is None:
            job = Job(
                employer_id=employer_id,
                external_id=external_id,
                status=JobStatus.open,
                first_seen_at=now,
                last_seen_at=now,
            )
            _apply_content(job, raw, digest)
            job.is_kenya = is_kenya_job(raw.location, employer_country, raw.title)
            repository.add(db, job)
            result.new += 1
        else:
            if job.status is JobStatus.closed:
                job.status = JobStatus.open
                job.closed_at = None
                result.reopened += 1
            if job.content_hash != digest:
                repository.add_revision(db, job, now)
                _apply_content(job, raw, digest)
                result.updated += 1
            job.last_seen_at = now
            # Re-evaluated every run: the employer's country may have been edited.
            job.is_kenya = is_kenya_job(raw.location, employer_country, raw.title)
        touched.append(job)

    suspicious = bool(
        guard and open_before >= guard.min_open and len(source_ids) < guard.ratio * open_before
    )
    for external_id, job in existing.items():
        if external_id in returned or job.status is not JobStatus.open:
            continue
        # Absent from the source (not merely expired/stale-dropped upstream) during a suspicious
        # response: give it time to come back before concluding it is gone.
        absent_from_source = external_id not in source_ids
        if (
            suspicious
            and guard
            and absent_from_source
            and now - job.last_seen_at < timedelta(days=guard.grace_days)
        ):
            result.close_skipped += 1
            continue
        job.status = JobStatus.closed
        job.closed_at = now
        result.closed += 1

    db.flush()  # assigns ids to new jobs
    result.seen_job_ids = [job.id for job in touched]
    return result


def purge_closed_jobs(db: Session, before: date, *, confirm: bool) -> PurgeOut:
    """Retention: permanently deletes closed jobs (and their sightings) closed before `before`."""
    if not confirm:
        raise BadRequestError("Refusing to delete data: pass confirm=true to proceed.")
    cutoff = datetime(before.year, before.month, before.day, tzinfo=UTC)
    jobs_deleted, sightings_deleted = repository.purge_closed_before(db, cutoff)
    db.commit()
    logger.info(
        "jobs_purged",
        extra={
            "before": before.isoformat(),
            "jobs_deleted": jobs_deleted,
            "sightings_deleted": sightings_deleted,
        },
    )
    return PurgeOut(before=before, jobs_deleted=jobs_deleted, sightings_deleted=sightings_deleted)


def reclassify_regions(db: Session) -> tuple[int, int]:
    """Recomputes is_kenya for every job from its stored location and employer country.

    Returns (jobs_examined, jobs_changed). Use after changing regions.py or editing employer
    countries; ingestion also does this per employer on every run.
    """
    examined = changed = 0
    for job, country in repository.iter_jobs_with_country(db):
        examined += 1
        value = is_kenya_job(job.location, country, job.title)
        if job.is_kenya != value:
            job.is_kenya = value
            changed += 1
    db.commit()
    return examined, changed


def list_live_jobs(db: Session, limit: int = 2000) -> list[Job]:
    """ORM objects of every live job (newest first), for modules that analyse them."""
    return repository.list_live(db, limit)


def get_job_entity(db: Session, job_id: int) -> Job:
    job = repository.get(db, job_id)
    if job is None:
        raise NotFoundError(f"Job {job_id} not found")
    return job


def count_selected(db: Session, selector: repository.JobSelector) -> tuple[int, int]:
    return repository.count_selected(db, selector)


def selected_keys(db: Session, selector: repository.JobSelector) -> list[tuple[int, str]]:
    return repository.selected_keys(db, selector)


def delete_selected(db: Session, selector: repository.JobSelector) -> tuple[int, int]:
    return repository.delete_selected(db, selector)


def open_counts_by_employer(db: Session) -> dict[int, int]:
    return repository.open_counts_by_employer(db)


def count_stale_undated(db: Session, max_days: int) -> int:
    return repository.count_stale_undated(db, max_days)


def enrich_existing(db: Session) -> tuple[int, int, int]:
    """Backfills salary_text / employment_type of stored jobs from their descriptions.

    Returns (examined, salaries_filled, employment_types_filled). Only empty fields change.
    """
    examined = salaries = employment = 0
    for job in repository.iter_all(db):
        examined += 1
        if job.salary_text is None and (found := extract_salary(job.description_text)):
            job.salary_text = found
            salaries += 1
        canonical = canonical_employment_type(job.employment_type)
        if canonical != job.employment_type:
            job.employment_type = canonical
            employment += 1
        if job.employment_type is None and (
            inferred := infer_employment_type(job.title, job.description_text)
        ):
            job.employment_type = inferred
            employment += 1
    db.commit()
    return examined, salaries, employment


def privacy(db: Session, job_id: int) -> PrivacyOut:
    """Sensitive personal data this job's advert (or your note on its employer) asks for."""
    job = repository.get_live(db, job_id)
    if job is None:
        raise NotFoundError(f"Job {job_id} not found")
    notes = (job.employer.selector_config or {}).get("sensitive_application")
    flags = privacy_rules.find_flags(
        f"{job.title}\n{job.description_text}", notes if isinstance(notes, list) else None
    )
    return PrivacyOut(
        job_id=job.id,
        flags=[
            PrivacyFlagOut(
                kind=f.kind, label=f.label, severity=f.severity, source=f.source, snippet=f.snippet
            )
            for f in flags
        ],
    )

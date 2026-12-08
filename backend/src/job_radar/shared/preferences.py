"""Runtime preferences editable from the UI (a small key/value table).

Environment variables remain the defaults; a row here overrides one. Read on each use so a
change takes effect in every process (API workers, the ingestion CLI) without a restart.
"""

from datetime import datetime
from pathlib import Path
from typing import Any

from sqlalchemy import DateTime, String, func, select
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, Session, mapped_column

from job_radar.config.settings import get_settings
from job_radar.shared.base import Base

MAX_UNDATED_AGE_DAYS = "max_undated_age_days"
SCAN_STALE_AFTER_HOURS = "scan_stale_after_hours"
CATCH_UP_ON_START = "catch_up_on_start"
ROLE_KEYWORDS = "role_keywords"
HUNT_PROFILE_TOML = "hunt_profile_toml"
LAST_DIGEST_SEEN_AT = "last_digest_seen_at"
NOTIFY_MIN_SCORE = "notify_min_score"
NOTIFY_DESKTOP = "notify_desktop"
NOTIFY_EMAIL = "notify_email"
NOTIFY_EMAIL_TO = "notify_email_to"
SOURCE_ALERT_AFTER_RUNS = "source_alert_after_runs"
SOURCE_ALERT_STATE = "source_alert_state"
CV_TEXT = "cv_text"
MUTED_EMPLOYER_IDS = "muted_employer_ids"
MUTED_TITLE_WORDS = "muted_title_words"
AI_ENABLED = "ai_enabled"
AI_URL = "ai_url"
AI_MODEL = "ai_model"
AI_EMBED_MODEL = "ai_embed_model"
AI_FACTS = "ai_facts"


class AppPreference(Base):
    __tablename__ = "app_preferences"

    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    value: Mapped[Any] = mapped_column(JSONB)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


def get_override(db: Session, key: str) -> Any | None:
    row = db.scalar(select(AppPreference).where(AppPreference.key == key))
    return None if row is None else row.value


def set_override(db: Session, key: str, value: Any | None) -> None:
    """Stores a value; None removes the override (back to the environment default)."""
    row = db.scalar(select(AppPreference).where(AppPreference.key == key))
    if value is None:
        if row is not None:
            db.delete(row)
    elif row is None:
        db.add(AppPreference(key=key, value=value))
    else:
        row.value = value
    db.flush()


def default_max_undated_age_days() -> int:
    return get_settings().max_undated_age_days


def max_undated_age_days(db: Session) -> int:
    """Days after which a posting with no closing date is treated as no longer live (0 = never)."""
    override = get_override(db, MAX_UNDATED_AGE_DAYS)
    return int(override) if override is not None else default_max_undated_age_days()


def default_scan_stale_after_hours() -> int:
    return get_settings().scan_stale_after_hours


def scan_stale_after_hours(db: Session) -> int:
    override = get_override(db, SCAN_STALE_AFTER_HOURS)
    return int(override) if override is not None else default_scan_stale_after_hours()


def default_catch_up_on_start() -> bool:
    return get_settings().catch_up_on_start


def catch_up_on_start(db: Session) -> bool:
    override = get_override(db, CATCH_UP_ON_START)
    return bool(override) if override is not None else default_catch_up_on_start()


def default_role_keywords() -> list[str]:
    return list(get_settings().role_keywords)


def role_keywords(db: Session) -> list[str]:
    override = get_override(db, ROLE_KEYWORDS)
    return [str(k) for k in override] if isinstance(override, list) else default_role_keywords()


def hunt_profile_toml(db: Session) -> str | None:
    """The user's edited hunt profile (TOML text), or None to use the packaged default."""
    override = get_override(db, HUNT_PROFILE_TOML)
    return str(override) if isinstance(override, str) and override.strip() else None


def last_digest_seen_at(db: Session) -> datetime | None:
    """When you last marked the "since your last visit" digest as seen."""
    value = get_override(db, LAST_DIGEST_SEEN_AT)
    if not isinstance(value, str):
        return None
    try:
        return datetime.fromisoformat(value)
    except ValueError:
        return None


def notify_min_score(db: Session) -> int:
    """Hunt score from which a new job triggers a notification after a scan (0 = off)."""
    override = get_override(db, NOTIFY_MIN_SCORE)
    return int(override) if override is not None else get_settings().notify_min_score


def notify_desktop(db: Session) -> bool:
    override = get_override(db, NOTIFY_DESKTOP)
    return bool(override) if override is not None else get_settings().notify_desktop


def notify_email(db: Session) -> bool:
    override = get_override(db, NOTIFY_EMAIL)
    return bool(override) if override is not None else get_settings().notify_email


def source_alert_after_runs(db: Session) -> int:
    """Alert when an employer's source fails (or returns nothing) this many scans in a row."""
    override = get_override(db, SOURCE_ALERT_AFTER_RUNS)
    return int(override) if override is not None else get_settings().source_alert_after_runs


DEFAULT_CV = Path(__file__).with_name("default_cv.txt")


def default_cv_text() -> str | None:
    """The CV that ships with the app (or JOBRADAR_DEFAULT_CV_PATH), None when there is none."""
    path = get_settings().default_cv_path or DEFAULT_CV
    try:
        text = path.read_text(encoding="utf-8").strip()
    except OSError:
        return None
    return text or None


def cv_is_custom(db: Session) -> bool:
    """True when you saved (or cleared) your own CV instead of using the default."""
    return get_override(db, CV_TEXT) is not None


def cv_text(db: Session) -> str | None:
    """The CV used for matching: yours if you saved one, else the default. An empty saved CV
    means "no CV": matching is switched off."""
    value = get_override(db, CV_TEXT)
    if value is None:
        return default_cv_text()
    return value if isinstance(value, str) and value.strip() else None


def muted_employer_ids(db: Session) -> list[int]:
    value = get_override(db, MUTED_EMPLOYER_IDS)
    return [int(v) for v in value] if isinstance(value, list) else []


def muted_title_words(db: Session) -> list[str]:
    value = get_override(db, MUTED_TITLE_WORDS)
    return [str(v) for v in value] if isinstance(value, list) else []


def notify_email_to(db: Session) -> str | None:
    """Where e-mail alerts go: the address set in Settings, else JOBRADAR_NOTIFY_EMAIL_TO, else
    the sender address."""
    override = get_override(db, NOTIFY_EMAIL_TO)
    if isinstance(override, str) and override.strip():
        return override.strip()
    settings = get_settings()
    return settings.notify_email_to or settings.smtp_from


def _text_override(db: Session, key: str, default: str) -> str:
    value = get_override(db, key)
    return value.strip() if isinstance(value, str) and value.strip() else default


def ai_enabled(db: Session) -> bool:
    override = get_override(db, AI_ENABLED)
    return bool(override) if override is not None else get_settings().ai_enabled


def ai_url(db: Session) -> str:
    return _text_override(db, AI_URL, get_settings().ollama_url)


def ai_model(db: Session) -> str:
    return _text_override(db, AI_MODEL, get_settings().ai_model)


def ai_embed_model(db: Session) -> str:
    return _text_override(db, AI_EMBED_MODEL, get_settings().ai_embed_model)


def ai_facts(db: Session) -> dict[str, Any] | None:
    """Your confirmed career facts (see modules/ai/facts.py), None until you save some."""
    value = get_override(db, AI_FACTS)
    return value if isinstance(value, dict) else None

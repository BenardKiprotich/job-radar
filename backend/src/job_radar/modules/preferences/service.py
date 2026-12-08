import logging
from typing import Any

from sqlalchemy.orm import Session

from job_radar.config.settings import get_settings
from job_radar.modules.hunt import service as hunt_service
from job_radar.modules.jobs import service as jobs_service
from job_radar.modules.notifications import service as notifications
from job_radar.modules.preferences.schemas import (
    CvOut,
    CvUpdate,
    HuntProfileOut,
    HuntProfileUpdate,
    PreferencesOut,
    PreferencesUpdate,
)
from job_radar.shared import preferences
from job_radar.shared.exceptions import BadRequestError

logger = logging.getLogger(__name__)

_FIELD_KEYS = {
    "max_undated_age_days": preferences.MAX_UNDATED_AGE_DAYS,
    "scan_stale_after_hours": preferences.SCAN_STALE_AFTER_HOURS,
    "catch_up_on_start": preferences.CATCH_UP_ON_START,
    "role_keywords": preferences.ROLE_KEYWORDS,
    "muted_employer_ids": preferences.MUTED_EMPLOYER_IDS,
    "muted_title_words": preferences.MUTED_TITLE_WORDS,
    "notify_email_to": preferences.NOTIFY_EMAIL_TO,
    "notify_min_score": preferences.NOTIFY_MIN_SCORE,
    "source_alert_after_runs": preferences.SOURCE_ALERT_AFTER_RUNS,
    "notify_desktop": preferences.NOTIFY_DESKTOP,
    "notify_email": preferences.NOTIFY_EMAIL,
}


def get_preferences(db: Session) -> PreferencesOut:
    days = preferences.max_undated_age_days(db)
    return PreferencesOut(
        max_undated_age_days=days,
        default_max_undated_age_days=preferences.default_max_undated_age_days(),
        is_default=preferences.get_override(db, preferences.MAX_UNDATED_AGE_DAYS) is None,
        hidden_jobs=jobs_service.count_stale_undated(db, days),
        scan_stale_after_hours=preferences.scan_stale_after_hours(db),
        default_scan_stale_after_hours=preferences.default_scan_stale_after_hours(),
        catch_up_on_start=preferences.catch_up_on_start(db),
        role_keywords=preferences.role_keywords(db),
        default_role_keywords=preferences.default_role_keywords(),
        role_keywords_is_default=preferences.get_override(db, preferences.ROLE_KEYWORDS) is None,
        muted_employer_ids=preferences.muted_employer_ids(db),
        muted_title_words=preferences.muted_title_words(db),
        notify_min_score=preferences.notify_min_score(db),
        source_alert_after_runs=preferences.source_alert_after_runs(db),
        notify_email_to=preferences.notify_email_to(db),
        notify_desktop=preferences.notify_desktop(db),
        notify_email=preferences.notify_email(db),
        notify_desktop_available=notifications.desktop_available(),
        notify_email_configured=notifications.email_configured(get_settings(), db),
        hunt_profile_is_custom=preferences.hunt_profile_toml(db) is not None,
    )


def update_preferences(db: Session, data: PreferencesUpdate) -> PreferencesOut:
    changed: dict[str, Any] = {}
    for field in data.model_fields_set:
        value = getattr(data, field)
        if field in ("role_keywords", "muted_title_words") and value is not None:
            value = [k.strip() for k in value if k.strip()]
        if field == "muted_employer_ids" and value is not None:
            value = sorted(set(value))
        preferences.set_override(db, _FIELD_KEYS[field], value)  # None resets to the default
        changed[field] = value
    db.commit()
    logger.info("preferences_updated", extra={"changed": changed})
    return get_preferences(db)


def get_cv(db: Session) -> CvOut:
    text = preferences.cv_text(db)
    skills = hunt_service.cv_skill_names(db, get_settings().hunt_profile_path, text) if text else []
    return CvOut(
        text=text,
        is_custom=preferences.cv_is_custom(db),
        words=len(text.split()) if text else 0,
        skills=skills,
    )


def update_cv(db: Session, data: CvUpdate) -> CvOut:
    """null resets to the default CV; an empty text means "no CV"; anything else replaces it."""
    value = None if data.text is None else data.text.strip()
    preferences.set_override(db, preferences.CV_TEXT, value)
    db.commit()
    logger.info("cv_updated", extra={"custom": value is not None, "empty": value == ""})
    return get_cv(db)


def get_hunt_profile(db: Session) -> HuntProfileOut:
    custom = preferences.hunt_profile_toml(db)
    if custom is not None:
        return HuntProfileOut(toml=custom, is_custom=True)
    return HuntProfileOut(
        toml=hunt_service.default_profile_text(get_settings().hunt_profile_path), is_custom=False
    )


def update_hunt_profile(db: Session, data: HuntProfileUpdate) -> HuntProfileOut:
    if data.toml is not None:
        try:
            hunt_service.validate_profile_text(data.toml)
        except ValueError as exc:
            raise BadRequestError(f"Invalid hunt profile: {exc}") from exc
    preferences.set_override(db, preferences.HUNT_PROFILE_TOML, data.toml)
    db.commit()
    logger.info("hunt_profile_updated", extra={"custom": data.toml is not None})
    return get_hunt_profile(db)

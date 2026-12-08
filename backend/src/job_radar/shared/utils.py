"""Small helpers: UTC clock, text normalisation, hashing."""

import hashlib
import re
from datetime import UTC, date, datetime
from zoneinfo import ZoneInfo


def utcnow() -> datetime:
    """Timezone-aware 'now' in UTC. Always use this instead of datetime.now()/utcnow()."""
    return datetime.now(UTC)


_WHITESPACE = re.compile(r"\s+")


def normalize_text(value: str) -> str:
    """Lowercase, collapse whitespace, strip. Used for normalised job titles."""
    return _WHITESPACE.sub(" ", value).strip().lower()


def sha256_hex(*parts: str) -> str:
    """Stable hash of several strings (separator avoids ambiguity between parts)."""
    digest = hashlib.sha256()
    for part in parts:
        digest.update(part.encode("utf-8"))
        digest.update(b"\x1f")
    return digest.hexdigest()


def ensure_utc(value: datetime) -> datetime:
    """Treat naive datetimes from clients as UTC; convert aware ones to UTC."""
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)


def local_today(timezone: str, now: datetime | None = None) -> date:
    """Today's date where the user is (`timezone`, e.g. Africa/Nairobi), not in UTC."""
    return (now or utcnow()).astimezone(ZoneInfo(timezone)).date()

"""Application settings.

Spring analogy: this is `@ConfigurationProperties`. Values come from environment variables
prefixed with JOBRADAR_ (or from a local `.env` file), with the defaults below.
"""

from functools import lru_cache
from pathlib import Path
from typing import Annotated, Literal

from pydantic import field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict


def _split_csv(value: object) -> object:
    """Allow comma-separated env values ("a,b") for list settings."""
    if isinstance(value, str):
        return [part.strip() for part in value.split(",") if part.strip()]
    return value


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="JOBRADAR_", env_file=".env", extra="ignore")

    environment: str = "local"
    database_url: str = "postgresql+psycopg://jobradar:jobradar@localhost:5432/jobradar"

    # Logging
    log_level: str = "INFO"
    log_format: Literal["json", "console"] = "json"
    log_dir: Path = Path("logs")
    log_body_max_bytes: int = 4096

    # Use the app from a phone / another device on the same network: also accept browser origins
    # that are private-network addresses (10.x, 192.168.x, 172.16-31.x) and *.local names.
    cors_allow_lan: bool = False

    # NoDecode: stop pydantic-settings from trying to parse the env value as JSON first.
    cors_origins: Annotated[list[str], NoDecode] = [
        "http://localhost:3000",
        "http://127.0.0.1:3000",
        "http://localhost:5173",
        "http://localhost:8080",
    ]
    api_key: str = ""

    # Scraping
    scrape_concurrency: int = 5
    scrape_timeout_seconds: float = 20.0
    scrape_max_retries: int = 3
    scrape_host_delay_seconds: float = 1.0
    scrape_backoff_seconds: float = 0.5
    # Where "today" is decided for answers to people (the assistant's deadline lists): the
    # database stays in UTC, but at 01:00 in Nairobi it is still yesterday in UTC.
    timezone: str = "Africa/Nairobi"
    scrape_user_agent: str = (
        "JobRadarBot/0.1 (+https://example.com/job-radar; contact: you@example.com)"
    )

    # Optional path to a custom job-hunt profile (defaults to modules/hunt/profile.toml).
    hunt_profile_path: Path | None = None

    skill_keywords: Annotated[list[str], NoDecode] = [
        "java",
        "spring",
        "python",
        "react",
        "postgresql",
        "aws",
        "docker",
        "kubernetes",
    ]

    # Scan freshness (laptop-friendly: no scheduler). The UI warns when the last successful scan is
    # older than this, and, if enabled, the API starts one scan at startup when it is stale.
    scan_stale_after_hours: int = 24
    catch_up_on_start: bool = False

    # CV used for the "CV match" when you have not saved your own (default: the packaged one).
    default_cv_path: Path | None = None

    # Where the web app is served; used for links in e-mails.
    app_url: str = "http://localhost:3000"

    # Notifications after a scan: a new job whose hunt score reaches `notify_min_score` is announced
    # (0 = off). Desktop uses `notify-send`; e-mail needs the SMTP settings below.
    notify_min_score: int = 0
    # Alert when an employer's source fails / returns nothing this many scans in a row (0 = off).
    source_alert_after_runs: int = 2
    notify_desktop: bool = False  # in-app notifications are always on; system pop-ups are opt-in
    notify_email: bool = False
    smtp_host: str | None = None
    smtp_port: int = 587
    smtp_username: str | None = None
    smtp_password: str | None = None
    smtp_from: str | None = None
    notify_email_to: str | None = None

    # Local AI (optional, off by default). Everything stays on this machine: Ollama runs the models.
    ai_enabled: bool = False
    ollama_url: str = "http://localhost:11434"
    ai_model: str = "gemma3:4b"
    ai_embed_model: str = "embeddinggemma"
    ai_timeout_seconds: float = 240.0
    # After a scan, at most this many new role-related jobs are analysed automatically.
    ai_auto_max_jobs: int = 12
    # Cosine similarity between a requirement and the closest CV line. Calibrate with
    # `python -m job_radar.cli ai-benchmark`.
    ai_direct_similarity: float = 0.55
    ai_transferable_similarity: float = 0.40
    # Chat, for a job the user asks about: the floor below which an advert excerpt is not worth
    # showing (this ranks excerpts; it is not an eligibility threshold).
    ai_retrieval_min_similarity: float = 0.30

    # Safety net against partial/failed source responses closing a whole board: when a fetch
    # returns fewer than `ratio` of the employer's open jobs (and at least `min_open` were open),
    # missing jobs are NOT closed until they have been absent for `grace_days`.
    mass_close_guard_ratio: float = 0.5
    mass_close_min_open: int = 5
    mass_close_grace_days: int = 7

    # Postings with NO closing date that were posted more than this many days ago are treated as
    # no longer live (not fetched, not shown). 0 disables. Editable at runtime from the UI.
    max_undated_age_days: int = 60

    # "My role": jobs whose title/description mention one of these words are listed first.
    role_keywords: Annotated[list[str], NoDecode] = [
        "java",
        "spring",
        "spring boot",
        "backend",
        "back-end",
        "back end",
        "software engineer",
        "software developer",
        "python",
        "full stack",
        "full-stack",
        "fullstack",
        "developer",
        "software",
        "architect",
        "devops",
        "platform engineer",
        "data engineer",
        "cloud",
        "api",
    ]

    @field_validator("cors_origins", "skill_keywords", "role_keywords", mode="before")
    @classmethod
    def _parse_csv(cls, value: object) -> object:
        return _split_csv(value)


@lru_cache
def get_settings() -> Settings:
    """Cached singleton. Use as a FastAPI dependency: `Depends(get_settings)`."""
    return Settings()

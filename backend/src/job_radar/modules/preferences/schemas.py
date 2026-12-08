from typing import Self

from pydantic import BaseModel, Field, model_validator


class PreferencesOut(BaseModel):
    max_undated_age_days: int = Field(
        description=(
            "Postings with NO closing date that were posted more than this many days ago are "
            "treated as no longer live: not ingested, not listed, not counted. 0 = keep all."
        ),
        examples=[60],
    )
    default_max_undated_age_days: int = Field(
        description="The server default (JOBRADAR_MAX_UNDATED_AGE_DAYS) used when not overridden.",
        examples=[60],
    )
    is_default: bool = Field(
        description="True when no override is stored for max_undated_age_days.", examples=[True]
    )
    hidden_jobs: int = Field(
        description="Open jobs the stale-posting rule currently hides (0 when the rule is off).",
        examples=[41],
    )
    scan_stale_after_hours: int = Field(
        description="The UI warns when the last successful scan is older than this many hours.",
        examples=[24],
    )
    default_scan_stale_after_hours: int = Field(
        description="Server default for scan_stale_after_hours.", examples=[24]
    )
    catch_up_on_start: bool = Field(
        description="When true, the API runs one scan at startup if the last one is stale.",
        examples=[False],
    )
    role_keywords: list[str] = Field(
        description="Whole words that mark a job as related to your role (listed first)."
    )
    default_role_keywords: list[str] = Field(description="Server default role keywords.")
    role_keywords_is_default: bool = Field(
        description="True when no override is stored for role_keywords.", examples=[True]
    )
    notify_min_score: int = Field(
        description=(
            "After a scan, a new job scoring at least this (My hunt score, 0-100) triggers a "
            "notification. 0 = notifications off."
        ),
        examples=[70],
    )
    source_alert_after_runs: int = Field(
        description=(
            "Notify me when an employer's source fails, or suddenly returns no jobs, this many "
            "scans in a row. 0 = off."
        ),
        examples=[2],
    )
    notify_email_to: str | None = Field(
        description="E-mail address that receives alerts (set in Settings, else the server's "
        "JOBRADAR_NOTIFY_EMAIL_TO, else the sender address).",
        examples=["you@example.com"],
    )
    notify_desktop: bool = Field(
        description="Send notifications as desktop notifications (notify-send).", examples=[True]
    )
    notify_email: bool = Field(
        description="Also send them by e-mail (needs the SMTP settings on the server).",
        examples=[False],
    )
    notify_desktop_available: bool = Field(
        description="True when `notify-send` exists on the server's machine.", examples=[True]
    )
    notify_email_configured: bool = Field(
        description="True when SMTP host and recipient are configured on the server.",
        examples=[False],
    )
    muted_employer_ids: list[int] = Field(
        description="Employers hidden from My hunt (their jobs go to the filtered-out group)."
    )
    muted_title_words: list[str] = Field(
        description="Whole words that hide a job from My hunt when they appear in its title."
    )
    hunt_profile_is_custom: bool = Field(
        description="True when you have saved your own hunt profile (TOML).", examples=[False]
    )


class PreferencesUpdate(BaseModel):
    """Partial update: fields you omit are left alone; a field set to null is reset to default."""

    max_undated_age_days: int | None = Field(
        default=None,
        description="Days (0 disables) after which an undated posting is treated as not live.",
        ge=0,
        le=3650,
        examples=[60],
    )
    scan_stale_after_hours: int | None = Field(
        default=None,
        description="Hours after which the last scan counts as stale.",
        ge=1,
        le=8760,
        examples=[24],
    )
    catch_up_on_start: bool | None = Field(
        default=None,
        description="Run one scan at API startup when the last one is stale.",
        examples=[True],
    )
    role_keywords: list[str] | None = Field(
        default=None,
        description="Role keywords (whole words, case-insensitive). Empty list = none.",
        examples=[["java", "spring boot", "backend"]],
    )

    notify_min_score: int | None = Field(
        default=None,
        description="Minimum hunt score that triggers a notification (0 = off).",
        ge=0,
        le=100,
        examples=[70],
    )
    source_alert_after_runs: int | None = Field(
        default=None,
        description="Alert after this many failing or empty scans in a row (0 = off).",
        ge=0,
        le=20,
        examples=[2],
    )
    notify_email_to: str | None = Field(
        default=None,
        description="Address that receives e-mail alerts; null goes back to the server default.",
        max_length=200,
        pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$",
        examples=["you@example.com"],
    )
    notify_desktop: bool | None = Field(
        default=None, description="Enable desktop notifications.", examples=[True]
    )
    notify_email: bool | None = Field(
        default=None, description="Enable e-mail notifications.", examples=[False]
    )

    muted_employer_ids: list[int] | None = Field(
        default=None,
        description="Employer ids to hide from My hunt (replaces the list; null clears it).",
        examples=[[12, 40]],
    )
    muted_title_words: list[str] | None = Field(
        default=None,
        description="Title words to hide from My hunt (replaces the list; null clears it).",
        examples=[["sales", "teller"]],
    )

    @model_validator(mode="after")
    def _at_least_one_field(self) -> Self:
        if not self.model_fields_set:
            raise ValueError("Send at least one preference to change.")
        return self


class CvOut(BaseModel):
    text: str | None = Field(
        description="The CV text you saved, or null when none is saved.",
        examples=["Java developer with 5 years of Spring Boot experience..."],
    )
    is_custom: bool = Field(
        description="True when you saved your own CV (or cleared it); false when the default "
        "CV is in use.",
        examples=[False],
    )
    words: int = Field(description="Number of words in the CV.", examples=[420])
    skills: list[str] = Field(
        description="Skills of your hunt profile's catalog that the CV mentions.",
        examples=[["Java", "Spring Boot", "PostgreSQL"]],
    )


class CvUpdate(BaseModel):
    text: str | None = Field(
        description="Your CV as plain text; an empty string switches CV matching off; null "
        "resets to the default CV. It stays on this machine and is only used to compare "
        "skills with postings.",
        max_length=60000,
        examples=["Java developer with 5 years of Spring Boot experience..."],
    )


class HuntProfileOut(BaseModel):
    toml: str = Field(
        description="The effective hunt profile as TOML text.", examples=["[location]\n..."]
    )
    is_custom: bool = Field(
        description="False when this is the packaged default.", examples=[False]
    )


class HuntProfileUpdate(BaseModel):
    toml: str | None = Field(
        description="Complete profile TOML to save, or null to restore the packaged default.",
        examples=[None],
    )

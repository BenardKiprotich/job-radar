import enum
from typing import Any

from sqlalchemy import Boolean, Enum, String, Text, true
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from job_radar.shared.base import Base, TimestampMixin


class AtsType(enum.StrEnum):
    greenhouse = "greenhouse"
    lever = "lever"
    ashby = "ashby"
    workable = "workable"
    smartrecruiters = "smartrecruiters"
    generic_html = "generic_html"
    oracle_cloud = "oracle_cloud"  # Oracle Recruiting Cloud (ats_identifier: "<host>/<siteNumber>")
    wordpress = "wordpress"  # WordPress RSS job feed (ats_identifier: the feed URL)
    workday = "workday"  # Workday site (ats_identifier: "<host>/<tenant>/<site>")
    taleo = "taleo"  # Oracle Taleo career section (ats_identifier: "<host>/<careersection>")
    bamboohr = "bamboohr"  # BambooHR careers page (ats_identifier: the subdomain)
    successfactors = "successfactors"  # SAP SuccessFactors career site (ats_identifier: the host)
    cornerstone = "cornerstone"  # Cornerstone OnDemand career site ("<host>/<careerSiteId>")
    postbank = "postbank"  # Postbank Kenya recruitment portal (ats_identifier: the portal host)
    snapstar = "snapstar"  # SnapStar Talent portal (ats_identifier: the company slug, e.g. "vcb")
    peopleshr = "peopleshr"  # hSenid Biz / PeoplesHR job portal (ats_identifier: the portal host)
    wp_rest = (
        "wp_rest"  # WordPress custom post type via its REST API (ats_identifier: collection URL)
    )


def undated_limit(selector_config: dict[str, Any] | None, default: int) -> int:
    """Days after which a posting with no closing date counts as no longer live, for this employer.

    Set `"max_undated_age_days": 120` in an employer's selector_config to give it its own limit
    (`0` = no limit, for a source that lists only open postings); without it the global setting
    applies (Settings > Hunt, default 60). Anything that is not a whole number >= 0 is ignored."""
    value = (selector_config or {}).get("max_undated_age_days")
    if isinstance(value, int) and not isinstance(value, bool) and value >= 0:
        return value
    return default


class Employer(TimestampMixin, Base):
    __tablename__ = "employers"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(200))
    slug: Mapped[str] = mapped_column(String(100), unique=True)
    careers_url: Mapped[str] = mapped_column(Text)
    # native_enum=False stores plain VARCHAR: far easier to evolve than a Postgres ENUM type.
    ats_type: Mapped[AtsType] = mapped_column(
        Enum(AtsType, native_enum=False, length=32, values_callable=lambda e: [m.value for m in e])
    )
    ats_identifier: Mapped[str | None] = mapped_column(String(200))
    selector_config: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    country: Mapped[str | None] = mapped_column(String(100))
    is_active: Mapped[bool] = mapped_column(Boolean, server_default=true())

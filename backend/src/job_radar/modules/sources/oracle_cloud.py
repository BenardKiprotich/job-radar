"""Oracle Recruiting Cloud (candidate experience) public REST API.

Used by e.g. KCB Group. `ats_identifier` is "<host>/<siteNumber>", e.g.
"eoin.fa.em3.oraclecloud.com/CX_3001" (both visible in the careers site URL
https://<host>/hcmUI/CandidateExperience/en/sites/<siteNumber>).

The list endpoint has no description, so one extra detail request is made per posting.
A failing detail request keeps the job (with the short description) rather than failing
the whole employer.
"""

import logging
from datetime import datetime
from typing import Any

from job_radar.modules.employers.models import Employer
from job_radar.modules.sources.base import (
    RawJob,
    SourceError,
    html_to_text,
    parse_datetime,
    require_identifier,
)
from job_radar.modules.sources.http import HttpFetcher

logger = logging.getLogger(__name__)

PAGE_SIZE = 50
MAX_PAGES = 40


def parse_identifier(employer: Employer) -> tuple[str, str]:
    identifier = require_identifier(employer)
    host, _, site = identifier.partition("/")
    if not host or not site or "." not in host:
        raise SourceError(
            f"ats_identifier for oracle_cloud must look like '<host>/<siteNumber>', got '{identifier}'"
        )
    return host, site


class OracleCloudSource:
    def __init__(self, fetcher: HttpFetcher) -> None:
        self._fetcher = fetcher

    async def fetch(self, employer: Employer) -> list[RawJob]:
        host, site = parse_identifier(employer)
        base = f"https://{host}/hcmRestApi/resources/latest"
        requisitions: list[dict[str, Any]] = []
        offset = 0
        for _ in range(MAX_PAGES):
            # The finder syntax uses ';' and ',' literally, so the URL is built by hand.
            finder = f"findReqs;siteNumber={site},limit={PAGE_SIZE},offset={offset},sortBy=POSTING_DATES_DESC"
            data: Any = await self._fetcher.get_json(
                f"{base}/recruitingCEJobRequisitions?onlyData=true"
                f"&expand=requisitionList.secondaryLocations&finder={finder}"
            )
            try:
                outer = data["items"][0]
                page = outer["requisitionList"]
                total = int(outer.get("TotalJobsCount", 0))
            except (KeyError, IndexError, TypeError, ValueError) as exc:
                raise SourceError("Unexpected Oracle recruiting response shape") from exc
            requisitions.extend(page)
            offset += PAGE_SIZE
            if not page or offset >= total:
                break

        jobs: list[RawJob] = []
        for req in requisitions:
            job_id = str(req["Id"])
            description, deadline = await self._detail(base, site, job_id, req)
            workplace = f"{req.get('WorkplaceType') or ''} {req.get('WorkplaceTypeCode') or ''}"
            jobs.append(
                RawJob(
                    external_id=job_id,
                    title=req["Title"].strip(),
                    url=f"https://{host}/hcmUI/CandidateExperience/en/sites/{site}/job/{job_id}",
                    location=req.get("PrimaryLocation") or None,
                    is_remote="remote" in workplace.lower(),
                    department=req.get("JobFamily") or req.get("Department") or None,
                    employment_type=req.get("JobSchedule") or req.get("ContractType") or None,
                    description_text=description,
                    posted_at=parse_datetime(req.get("PostedDate")),
                    expires_at=parse_datetime(req.get("PostingEndDate")) or deadline,
                )
            )
        return jobs

    async def _detail(
        self, base: str, site: str, job_id: str, req: dict[str, Any]
    ) -> tuple[str, datetime | None]:
        """(description text, application deadline) from the detail endpoint."""
        fallback = html_to_text(req.get("ShortDescriptionStr") or "")
        try:
            detail: Any = await self._fetcher.get_json(
                f"{base}/recruitingCEJobRequisitionDetails?expand=all&onlyData=true"
                f'&finder=ById;Id="{job_id}",siteNumber={site}'
            )
            item = detail["items"][0]
        except (SourceError, KeyError, IndexError, TypeError):
            logger.debug("oracle_detail_unavailable", extra={"job_id": job_id})
            return fallback, None
        parts = [item.get("ExternalDescriptionStr"), item.get("ExternalQualificationsStr")]
        text = "\n\n".join(html_to_text(p) for p in parts if p)
        return text or fallback, parse_datetime(item.get("ExternalPostedEndDate"))

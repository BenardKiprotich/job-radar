"""Employers that hire through an hSenid Biz / PeoplesHR job portal (<name>.peopleshr.com).

The portal's vacancy list is drawn by script from a public JSON call, which this reads:

    GET /Home/GetVacanciesToApply            -> {"Vacancys": [{"Vacancy", "BizUnit", "Location",
                                                  "OpenDate", "CloseDate", "ReqId", "AdvId", ...}]}
    GET /Advertisements/ViewAdvertisement?id=<AdvId>
                                             -> the advert (purpose, dates, attached PDF advert)
    GET /Common/DownloadAttachment/<id>      -> the PDF advert (responsibilities, requirements)

`ats_identifier` is the portal host, e.g. "apollogrouprec.peopleshr.com". Applying needs a login on
the portal, so the posting's link is the portal's vacancy page. Dates come as ASP.NET
"/Date(ms)/" values; the closing day is taken from the date the advert page shows (what a
candidate reads), checked against the value in the list.
"""

import re
from datetime import UTC, datetime, timedelta
from typing import Any

from selectolax.lexbor import LexborHTMLParser

from job_radar.modules.employers.models import Employer
from job_radar.modules.sources import pdf
from job_radar.modules.sources.base import RawJob, SourceError, html_to_text, require_identifier
from job_radar.modules.sources.http import HttpFetcher

MAX_DETAILS = 100
_DOTNET_DATE = re.compile(r"/Date\((-?\d+)\)/")


def _dotnet_date(value: Any) -> datetime | None:
    match = _DOTNET_DATE.fullmatch(str(value or ""))
    if match is None:
        return None
    return datetime(1970, 1, 1, tzinfo=UTC) + timedelta(milliseconds=int(match.group(1)))


def _shown_day(advert_html: str, label: str, listed: datetime | None) -> datetime | None:
    """The day the advert page shows for "Opening Date" / "Closing Date" (month/day/year), used
    when it agrees with the list's timestamp to within a day or two; else the timestamp's date."""
    pattern = re.compile(
        rf"{label} Date:\s*<strong>\s*(\d{{1,2}})/(\d{{1,2}})/(\d{{4}})\s*</strong>"
    )
    match = pattern.search(advert_html)
    if match:
        try:
            shown = datetime(
                int(match.group(3)), int(match.group(1)), int(match.group(2)), tzinfo=UTC
            )
        except ValueError:
            shown = None
        if shown is not None and (listed is None or abs((shown - listed).days) <= 2):
            return shown
    return listed.replace(hour=0, minute=0, second=0, microsecond=0) if listed else None


def _title(raw: str) -> str:
    return " ".join(raw.split())  # the portal pads titles with runs of spaces


def _repair_title(title: str, advert: str) -> str:
    """Join two title words the portal split in the middle of a word ("EN GINEER"), but only when
    the advert text itself has the joined word and not the two halves: evidence, not a guess."""
    present = {word.lower() for word in re.findall(r"[A-Za-z]+", advert)}
    words, out, i = title.split(), [], 0
    while i < len(words):
        if i + 1 < len(words):
            joined = (words[i] + words[i + 1]).lower()
            halves_known = words[i].lower() in present and words[i + 1].lower() in present
            if joined in present and not halves_known:
                out.append(words[i] + words[i + 1])
                i += 2
                continue
        out.append(words[i])
        i += 1
    return " ".join(out)


class PeoplesHrSource:
    def __init__(self, fetcher: HttpFetcher) -> None:
        self._fetcher = fetcher

    async def fetch(self, employer: Employer) -> list[RawJob]:
        host = require_identifier(employer)
        if "/" in host or "." not in host:
            raise SourceError(
                "ats_identifier for peopleshr must be the portal host, e.g. "
                "'apollogrouprec.peopleshr.com'"
            )
        base = f"https://{host}"
        data: Any = await self._fetcher.get_json(f"{base}/Home/GetVacanciesToApply")
        if not isinstance(data, dict) or not isinstance(data.get("Vacancys"), list):
            raise SourceError("Unexpected PeoplesHR response (no 'Vacancys' list)")
        jobs: list[RawJob] = []
        for index, item in enumerate(data["Vacancys"]):
            if not isinstance(item, dict) or not item.get("ReqId") or not item.get("Vacancy"):
                continue
            opened, closes = _dotnet_date(item.get("OpenDate")), _dotnet_date(item.get("CloseDate"))
            summary, advert_html, text = "", "", ""
            if index < MAX_DETAILS and item.get("AdvId") is not None:
                advert_html = await self._advert(base, item["AdvId"])
                summary, attachment = self._read_advert(advert_html)
                text = await self._pdf_text(base, attachment) if attachment else ""
            description = text or summary
            req_id = str(item["ReqId"]).strip()
            jobs.append(
                RawJob(
                    external_id=req_id,
                    title=_repair_title(_title(str(item["Vacancy"])), description),
                    url=f"{base}/#vacancy-{req_id}",
                    location=(str(item.get("Location") or "").strip() or pdf.find_location(text)),
                    department=(str(item.get("BizUnit") or "").strip() or None),
                    description_text=description,
                    posted_at=_shown_day(advert_html, "Opening", opened),
                    expires_at=_shown_day(advert_html, "Closing", closes),
                )
            )
        return jobs

    async def _advert(self, base: str, advert_id: Any) -> str:
        try:
            page = await self._fetcher.get(
                f"{base}/Advertisements/ViewAdvertisement?id={advert_id}"
            )
        except SourceError:
            return ""  # keep the job from the list
        return page.text

    @staticmethod
    def _read_advert(advert_html: str) -> tuple[str, str | None]:
        """(the advert's purpose text, path of its first attached PDF)."""
        tree = LexborHTMLParser(advert_html)
        body = tree.css_first("div.modal-body")
        if body is None:
            return "", None
        paragraphs = [html_to_text(p.html or "") for p in body.css("div.col-sm-12 p")]
        attachment = None
        for row in body.css("table tr"):
            link = row.css_first('a[href*="/Common/DownloadAttachment/"]')
            if link is not None and ".pdf" in row.text(strip=True).lower():  # the PDF advert
                attachment = link.attributes.get("href")
                break
        return "\n\n".join(p for p in paragraphs if p), attachment

    async def _pdf_text(self, base: str, path: str) -> str:
        try:
            response = await self._fetcher.get(f"{base}{path}")
        except SourceError:
            return ""
        return pdf.extract_text(response.content)

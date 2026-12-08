"""Text extraction from PDF job adverts (some employers publish vacancies only as PDFs)."""

import io
import logging
import re

from pypdf import PdfReader
from pypdf.errors import PyPdfError

logger = logging.getLogger(__name__)

MAX_BYTES = 8 * 1024 * 1024
MAX_PAGES = 8
MAX_CHARS = 20_000
_LOCATION = re.compile(r"(?im)^\s*(?:job\s+)?location\s*[:\-]\s*(?P<value>[^\n]{2,80})$")


def extract_text(content: bytes) -> str:
    """Plain text of the first pages; empty when the file cannot be read (scanned/encrypted)."""
    if len(content) > MAX_BYTES:
        return ""
    try:
        reader = PdfReader(io.BytesIO(content))
        pages = [(page.extract_text() or "") for page in reader.pages[:MAX_PAGES]]
    except (PyPdfError, ValueError, OSError, KeyError) as exc:
        logger.warning("pdf_unreadable", extra={"error": str(exc)})
        return ""
    text = "\n".join(line.strip() for page in pages for line in page.splitlines())
    return re.sub(r"\n{3,}", "\n\n", text).strip()[:MAX_CHARS]


def find_location(text: str) -> str | None:
    """The value of a "Location:" line in the advert, if there is one."""
    match = _LOCATION.search(text)
    return match.group("value").strip() if match else None

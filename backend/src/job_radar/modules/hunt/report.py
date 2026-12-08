"""The "my applications" report as a PDF: one row per job you applied for.

Landscape A4 so the columns (#, employer, job, location, applied on, closing day, status,
follow-up and note) fit without cramping; the header row repeats on every page and each page is
numbered "Page X of Y". Text is drawn with a TrueType font when one is installed (accents, dashes
and other characters in employer names and job titles then print correctly) and with Helvetica,
after replacing characters it cannot draw, when not.
"""

import io
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path
from typing import Any
from xml.sax.saxutils import escape

from reportlab.lib.colors import Color, HexColor, white
from reportlab.lib.enums import TA_CENTER, TA_LEFT
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas
from reportlab.platypus import (
    HRFlowable,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

INK = HexColor("#1b1f23")
MUTED = HexColor("#5d6670")
ACCENT = HexColor("#1f3864")
STRIPE = HexColor("#f3f6fa")
RULE = HexColor("#d5dbe3")
STATUS_COLOUR = {
    "applied": HexColor("#8a5a00"),
    "interview": HexColor("#0b6b3a"),
    "offer": HexColor("#0b6b3a"),
    "rejected": HexColor("#a12a2a"),
}
STATUS_LABEL = {
    "applied": "Applied",
    "interview": "Interview",
    "offer": "Offer",
    "rejected": "Rejected",
}
# Widths in mm. A4 landscape is 297 wide; 12 mm margins and the 6 pt padding reportlab puts inside
# its page frame leave about 268 mm, so the columns add up to 268 and the table lines up with the title.
COLUMNS = (
    ("#", 9), ("Employer", 43), ("Job title", 72), ("Location", 29), ("Applied on", 25),
    ("Closing day", 29), ("Status", 24), ("Follow-up / note", 37),
)  # fmt: skip
FRAME_PAD = 6  # points

_FONT_CHOICES = (
    ("/usr/share/fonts/truetype/liberation2/LiberationSans-Regular.ttf",
     "/usr/share/fonts/truetype/liberation2/LiberationSans-Bold.ttf"),
    ("/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
     "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf"),
    ("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
     "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"),
)  # fmt: skip
_fonts: tuple[str, str, bool] | None = None


def _font_names() -> tuple[str, str, bool]:
    """(regular, bold, can_draw_unicode). Registered once."""
    global _fonts
    if _fonts is None:
        _fonts = ("Helvetica", "Helvetica-Bold", False)
        for index, (regular, bold) in enumerate(_FONT_CHOICES):
            if Path(regular).exists() and Path(bold).exists():
                pdfmetrics.registerFont(TTFont(f"JR-Regular{index}", regular))
                pdfmetrics.registerFont(TTFont(f"JR-Bold{index}", bold))
                _fonts = (f"JR-Regular{index}", f"JR-Bold{index}", True)
                break
    return _fonts


def _text(value: str | None) -> str:
    """XML-safe text the chosen font can draw."""
    if not value:
        return ""
    if not _font_names()[2]:
        value = value.encode("cp1252", errors="replace").decode("cp1252")
    return escape(value)


@dataclass(frozen=True)
class ApplicationRow:
    employer: str
    title: str
    url: str
    location: str | None
    applied_on: date
    status: str  # applied | interview | offer | rejected
    closing: date | None
    closing_note: str  # "in 2 days", "closes today", "closed" or ""
    follow_up: date | None
    note: str | None


def day(value: date | None) -> str:
    return f"{value:%d %b %Y}" if value else ""


def _styles() -> dict[str, ParagraphStyle]:
    regular, bold, _ = _font_names()
    base = ParagraphStyle("base", fontName=regular, fontSize=8.6, leading=11, textColor=INK)
    return {
        "title": ParagraphStyle("title", parent=base, fontName=bold, fontSize=19, leading=23, textColor=ACCENT),
        "sub": ParagraphStyle("sub", parent=base, fontSize=9.2, leading=12, textColor=MUTED),
        "cell": base,
        "small": ParagraphStyle("small", parent=base, fontSize=7.4, leading=9.4, textColor=MUTED),
        "head": ParagraphStyle("head", parent=base, fontName=bold, fontSize=8.4, textColor=white),
        "num": ParagraphStyle("num", parent=base, textColor=MUTED),
        "bold": ParagraphStyle("bold", parent=base, fontName=bold),
        "stat_n": ParagraphStyle("stat_n", parent=base, fontName=bold, fontSize=17, leading=20, alignment=TA_CENTER, textColor=ACCENT),
        "stat_l": ParagraphStyle("stat_l", parent=base, fontSize=7.6, leading=9.6, alignment=TA_CENTER, textColor=MUTED),
        "empty": ParagraphStyle("empty", parent=base, fontSize=10.5, leading=15, textColor=MUTED, alignment=TA_LEFT),
    }  # fmt: skip


class _NumberedCanvas(canvas.Canvas):  # type: ignore[misc]  # reportlab ships no type hints
    """Draws "Page X of Y" once the page count is known."""

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self._pages: list[dict[str, Any]] = []

    def showPage(self) -> None:
        self._pages.append(dict(self.__dict__))
        self._startPage()

    def save(self) -> None:
        total = len(self._pages)
        for state in self._pages:
            self.__dict__.update(state)
            self._footer(total)
            super().showPage()
        super().save()

    def _footer(self, total: int) -> None:
        regular, _, _ = _font_names()
        width, _ = landscape(A4)
        self.setStrokeColor(RULE)
        self.setLineWidth(0.5)
        left, right = 12 * mm + FRAME_PAD, width - 12 * mm - FRAME_PAD
        self.line(left, 11 * mm, right, 11 * mm)
        self.setFont(regular, 7.6)
        self.setFillColor(MUTED)
        self.drawString(left, 7 * mm, "Job Radar  |  Applications report")
        self.drawRightString(right, 7 * mm, f"Page {self._pageNumber} of {total}")


def _summary(rows: Sequence[ApplicationRow], st: dict[str, ParagraphStyle]) -> Table:
    waiting = sum(r.status == "applied" for r in rows)
    counts = [
        (len(rows), "Applications"),
        (waiting, "Waiting for a reply"),
        (sum(r.status == "interview" for r in rows), "Interview stage"),
        (sum(r.status == "offer" for r in rows), "Offers"),
        (sum(r.status == "rejected" for r in rows), "Rejected"),
    ]
    cells = [
        [Paragraph(str(n), st["stat_n"]) for n, _ in counts],
        [Paragraph(label, st["stat_l"]) for _, label in counts],
    ]
    table = Table(cells, colWidths=[40 * mm] * len(counts), hAlign="LEFT")
    table.setStyle(
        TableStyle(
            [
                ("BOX", (0, 0), (-1, -1), 0.6, RULE),
                ("LINEAFTER", (0, 0), (-2, -1), 0.6, RULE),
                ("BACKGROUND", (0, 0), (-1, -1), STRIPE),
                ("TOPPADDING", (0, 0), (-1, 0), 6),
                ("BOTTOMPADDING", (0, 0), (-1, 0), 0),
                ("TOPPADDING", (0, 1), (-1, 1), 0),
                ("BOTTOMPADDING", (0, 1), (-1, 1), 6),
            ]
        )
    )
    return table


def _row_cells(number: int, row: ApplicationRow, st: dict[str, ParagraphStyle]) -> list[Paragraph]:
    colour = STATUS_COLOUR.get(row.status, INK)
    status = Paragraph(
        f'<font color="{_hex(colour)}"><b>{_text(STATUS_LABEL.get(row.status, row.status.title()))}</b></font>',
        st["cell"],
    )
    closing = (
        Paragraph(
            f"{day(row.closing)}<br/>"
            + (
                f'<font size="7.4" color="{_hex(MUTED)}">{_text(row.closing_note)}</font>'
                if row.closing_note
                else ""
            ),
            st["cell"],
        )
        if row.closing
        else Paragraph(f'<font color="{_hex(MUTED)}">No closing day listed</font>', st["cell"])
    )
    extra = []
    if row.follow_up:
        extra.append(f"<b>Follow up:</b> {day(row.follow_up)}")
    if row.note:
        extra.append(_text(row.note[:240]))
    title = Paragraph(
        f'<link href="{escape(row.url, {chr(34): "&quot;"})}" color="{_hex(ACCENT)}">{_text(row.title)}</link>',
        st["bold"],
    )
    return [
        Paragraph(str(number), st["num"]),
        Paragraph(_text(row.employer), st["cell"]),
        title,
        Paragraph(_text(row.location) or f'<font color="{_hex(MUTED)}">-</font>', st["cell"]),
        Paragraph(day(row.applied_on), st["cell"]),
        closing,
        status,
        Paragraph("<br/>".join(extra) or f'<font color="{_hex(MUTED)}">-</font>', st["small"]),
    ]


def _hex(colour: Color) -> str:
    red, green, blue = (round(c * 255) for c in (colour.red, colour.green, colour.blue))
    return f"#{red:02x}{green:02x}{blue:02x}"


def build_pdf(
    rows: Sequence[ApplicationRow],
    *,
    generated_at: datetime,
    timezone_name: str,
    person: str | None = None,
    scope: str = "All jobs you applied for",
) -> bytes:
    """The report. Rows are numbered 1..n in the order given."""
    st = _styles()
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(
        buffer, pagesize=landscape(A4), leftMargin=12 * mm, rightMargin=12 * mm,
        topMargin=12 * mm, bottomMargin=16 * mm,
        title="Job applications", author=person or "Job Radar", subject="Applications report",
    )  # fmt: skip
    stamp = f"{generated_at:%d %b %Y, %H:%M} ({timezone_name})"
    sub = (
        f"{_text(scope)}  |  {len(rows)} application{'s' * (len(rows) != 1)}  |  Generated {stamp}"
    )
    story: list[Any] = [Paragraph("Job applications", st["title"])]
    story.append(Paragraph(f"Prepared for {_text(person)}  |  {sub}" if person else sub, st["sub"]))
    story += [Spacer(1, 4), HRFlowable(width="100%", thickness=1.2, color=ACCENT, spaceAfter=8)]
    if not rows:
        story.append(Spacer(1, 10))
        story.append(
            Paragraph(
                "No applications yet. Mark a job as applied in the tracker and it will be listed here.",
                st["empty"],
            )
        )
    else:
        story += [_summary(rows, st), Spacer(1, 10)]
        data = [[Paragraph(_text(name), st["head"]) for name, _ in COLUMNS]]
        data += [_row_cells(number, row, st) for number, row in enumerate(rows, start=1)]
        table = Table(data, colWidths=[w * mm for _, w in COLUMNS], repeatRows=1, hAlign="LEFT")
        style = [
            ("BACKGROUND", (0, 0), (-1, 0), ACCENT),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("TOPPADDING", (0, 0), (-1, -1), 5),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
            ("LEFTPADDING", (0, 0), (-1, -1), 5),
            ("RIGHTPADDING", (0, 0), (-1, -1), 5),
            ("LINEBELOW", (0, 1), (-1, -1), 0.4, RULE),
            ("BOX", (0, 0), (-1, -1), 0.6, RULE),
        ]
        style += [("BACKGROUND", (0, i), (-1, i), STRIPE) for i in range(2, len(data), 2)]
        table.setStyle(TableStyle(style))
        story.append(table)
    doc.build(story, canvasmaker=_NumberedCanvas)
    return buffer.getvalue()

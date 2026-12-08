"""Draws the tailored CV and the cover letter as PDFs (reportlab)."""

import io
from typing import Any
from xml.sax.saxutils import escape

from reportlab.lib.colors import HexColor
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import HRFlowable, KeepTogether, Paragraph, SimpleDocTemplate, Spacer

from job_radar.modules.apply.cvdoc import CvDoc

INK = HexColor("#1b1f23")
MUTED = HexColor("#555b61")
ACCENT = HexColor("#1f4e79")

_BASE = ParagraphStyle("base", fontName="Helvetica", fontSize=9.4, leading=12.4, textColor=INK)
NAME = ParagraphStyle("name", parent=_BASE, fontName="Helvetica-Bold", fontSize=18, leading=21)
HEADLINE = ParagraphStyle("headline", parent=_BASE, fontSize=10.5, leading=13, textColor=ACCENT)
CONTACT = ParagraphStyle("contact", parent=_BASE, fontSize=8.8, textColor=MUTED)
HEADING = ParagraphStyle(
    "heading", parent=_BASE, fontName="Helvetica-Bold", fontSize=10, leading=13,
    textColor=ACCENT, spaceBefore=8, spaceAfter=2,
)  # fmt: skip
ROLE = ParagraphStyle("role", parent=_BASE, fontName="Helvetica-Bold", spaceBefore=4)
DATES = ParagraphStyle("dates", parent=_BASE, textColor=MUTED, fontSize=8.8)
BULLET = ParagraphStyle("bullet", parent=_BASE, leftIndent=11, bulletIndent=1, spaceAfter=1.6)
BODY = ParagraphStyle("body", parent=_BASE, fontSize=10.2, leading=14.4, spaceAfter=7)


def _p(text: str, style: ParagraphStyle, **kw: str) -> Paragraph:
    return Paragraph(escape(text), style, **kw)


def _document(buffer: io.BytesIO, title: str, author: str) -> SimpleDocTemplate:
    return SimpleDocTemplate(
        buffer, pagesize=A4, title=title, author=author,
        leftMargin=17 * mm, rightMargin=17 * mm, topMargin=14 * mm, bottomMargin=13 * mm,
    )  # fmt: skip


def _rule() -> HRFlowable:
    return HRFlowable(width="100%", thickness=0.6, color=ACCENT, spaceBefore=1, spaceAfter=3)


def render_cv(doc: CvDoc, headline: str | None = None) -> bytes:
    buffer = io.BytesIO()
    story: list[Any] = [
        _p(doc.name, NAME),
        _p(headline or doc.headline, HEADLINE),
        _p(doc.contact, CONTACT),
        _rule(),
    ]
    if doc.profile:
        story += [_p("PROFILE", HEADING), _p(doc.profile, _BASE)]
    if doc.skills:
        story.append(_p("TECHNICAL SKILLS", HEADING))
        story += [_p(s, BULLET, bulletText="•") for s in doc.skills]
    story.append(_p("PROFESSIONAL EXPERIENCE", HEADING))
    for role in doc.roles:
        head = [_p(role.title, ROLE), _p(role.dates, DATES)]
        first, rest = role.bullets[:1], role.bullets[1:]
        story.append(KeepTogether(head + [_p(b, BULLET, bulletText="•") for b in first]))
        story += [_p(b, BULLET, bulletText="•") for b in rest]
    if doc.education:
        story.append(_p("EDUCATION", HEADING))
        for line, dates in doc.education:
            story += [_p(line, ROLE), _p(dates, DATES)] if dates else [_p(line, ROLE)]
    if doc.certifications:
        story.append(_p("CERTIFICATIONS", HEADING))
        story += [_p(c, BULLET, bulletText="•") for c in doc.certifications]
    _document(buffer, f"{doc.name} - CV", doc.name).build(story)
    return buffer.getvalue()


def render_letter(
    doc: CvDoc, date_text: str, employer: str, job_title: str, paragraphs: list[str]
) -> bytes:
    buffer = io.BytesIO()
    story: list[Any] = [
        _p(doc.name, NAME),
        _p(doc.contact, CONTACT),
        _rule(),
        Spacer(1, 6),
        _p(date_text, BODY),
        _p(f"Application for {job_title}, {employer}", ROLE),
        Spacer(1, 8),
        _p("Dear Hiring Team,", BODY),
    ]
    for text in paragraphs:
        if text.startswith("•"):
            story.append(_p(text.lstrip("• "), BULLET, bulletText="•"))
        else:
            story.append(_p(text, BODY))
    story += [Spacer(1, 4), _p("Yours sincerely,", BODY), Spacer(1, 14), _p(doc.name, ROLE)]
    _document(buffer, f"{doc.name} - cover letter", doc.name).build(story)
    return buffer.getvalue()

"""The e-mails Job Radar sends: a plain-text part and an HTML part (table layout and inline
styles, which is what mail clients render reliably). Pure functions."""

from html import escape

from job_radar.modules.hunt.schemas import HuntJob

ACCENT = "#1f8a3b"
INK = "#1d2521"
MUTED = "#66726b"
PAPER = "#f3f6f4"
WARN = "#a15c00"


def _closes(job: HuntJob) -> tuple[str, bool]:
    """(text, is it soon / unknown)."""
    d = job.days_left
    if d is None:
        return "No closing date published: check the employer's page", True
    if d < 0:
        return "Closed", True
    if d == 0:
        return "Closes today", True
    if d == 1:
        return "Closes tomorrow", True
    return f"Closes in {d} days", d <= 7


def _score_color(score: int) -> str:
    return ACCENT if score >= 70 else "#b7791f" if score >= 55 else MUTED


def _chips(job: HuntJob) -> list[str]:
    chips = []
    if job.category_name:
        chips.append(job.category_name)
    if job.cv_match and job.cv_match.score is not None:
        chips.append(f"CV match {job.cv_match.score}%")
    if job.experience_years:
        chips.append(f"{job.experience_years}+ years asked")
    elif job.seniority != "not stated":
        chips.append(job.seniority.capitalize() + " level")
    if job.arrangement != "not stated":
        chips.append(job.arrangement)
    if job.employment_class != "not stated":
        chips.append(job.employment_class)
    if job.salary:
        chips.append(job.salary)
    return chips


# Reasons the card already shows elsewhere (location, deadline line, chips).
_SHOWN_ELSEWHERE = ("Nairobi", "Kenya", "Closes", "Permanent", "Hybrid", "On-site", "Remote")


def _why(job: HuntJob, limit: int = 3) -> list[str]:
    return [r for r in job.reasons if not r.startswith(_SHOWN_ELSEWHERE)][:limit]


def _location(job: HuntJob) -> str:
    return job.location or job.location_tier


def matches_email(
    matches: list[HuntJob], *, heading: str, intro: str, app_url: str
) -> tuple[str, str]:
    """(plain text, html) for a list of matching jobs."""
    hunt_url = f"{app_url.rstrip('/')}/hunt"
    text_parts = [heading, "=" * len(heading), "", intro, ""]
    cards = []
    for job in matches:
        closes, urgent = _closes(job)
        why = _why(job)
        text_parts += [
            f"{job.score}  {job.title}",
            f"   {job.employer_name} · {_location(job)}",
            f"   {closes}",
            *[f"   - {w}" for w in why],
            f"   Apply: {job.apply_url}",
            "",
        ]
        chips = "".join(
            f'<span style="display:inline-block;margin:0 6px 6px 0;padding:2px 9px;'
            f'border:1px solid #d5ddd8;border-radius:11px;font-size:12px;color:{INK}">'
            f"{escape(c)}</span>"
            for c in _chips(job)
        )
        bullets = "".join(f'<li style="margin:2px 0">{escape(w)}</li>' for w in why)
        cards.append(
            f"""
<tr><td style="padding:0 0 14px 0">
 <table role="presentation" width="100%" cellpadding="0" cellspacing="0"
        style="background:#ffffff;border:1px solid #dfe6e1;border-radius:10px">
  <tr>
   <td width="64" valign="top" style="padding:16px 0 16px 16px">
    <div style="width:48px;height:48px;line-height:48px;border-radius:24px;text-align:center;
                color:#fff;font-weight:700;font-size:17px;background:{_score_color(job.score)}">
     {job.score}</div>
    <div style="text-align:center;font-size:10px;color:{MUTED};margin-top:3px">FIT</div>
   </td>
   <td valign="top" style="padding:16px 16px 16px 12px">
    <a href="{escape(job.apply_url, quote=True)}"
       style="font-size:16px;font-weight:700;color:{INK};text-decoration:none">
     {escape(job.title)}</a>
    <div style="font-size:13px;color:{MUTED};margin:3px 0 8px">
     {escape(job.employer_name)} &middot; {escape(_location(job))}</div>
    <div>{chips}</div>
    {f'<ul style="margin:6px 0 8px 18px;padding:0;font-size:13px;color:{INK}">{bullets}</ul>' if bullets else ""}
    <div style="font-size:13px;margin:6px 0 12px;color:{WARN if urgent else MUTED}">
     {escape(closes)}</div>
    <a href="{escape(job.apply_url, quote=True)}"
       style="display:inline-block;background:{ACCENT};color:#ffffff;text-decoration:none;
              font-weight:600;font-size:13px;padding:8px 16px;border-radius:6px">
     View &amp; apply</a>
   </td>
  </tr>
 </table>
</td></tr>"""
        )
    text_parts += [
        f"Open My hunt: {hunt_url}",
        "",
        "You get these because alerts are on in Job Radar → Settings.",
    ]
    html = _shell(heading, intro, "".join(cards), hunt_url, "Open My hunt")
    return "\n".join(text_parts), html


def message_email(
    heading: str,
    lines: list[str],
    *,
    app_url: str,
    link_path: str = "/",
    link_label: str = "Open Job Radar",
) -> tuple[str, str]:
    """(plain text, html) for a short message such as a broken-source alert."""
    url = f"{app_url.rstrip('/')}{link_path}"
    body = "".join(
        f'<tr><td style="padding:0 0 10px 0;font-size:14px;color:{INK}">{escape(line)}</td></tr>'
        for line in lines
    )
    text = "\n".join([heading, "=" * len(heading), "", *lines, "", f"{link_label}: {url}"])
    return text, _shell(heading, "", body, url, link_label)


def _shell(heading: str, intro: str, rows: str, url: str, label: str) -> str:
    intro_html = (
        f'<tr><td style="padding:0 0 18px 0;font-size:14px;color:{MUTED}">{escape(intro)}</td></tr>'
        if intro
        else ""
    )
    return f"""<!doctype html>
<html><body style="margin:0;padding:0;background:{PAPER}">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="background:{PAPER}">
 <tr><td align="center" style="padding:24px 12px">
  <table role="presentation" width="600" cellpadding="0" cellspacing="0"
         style="max-width:600px;width:100%;font-family:-apple-system,Segoe UI,Roboto,Arial,sans-serif">
   <tr><td style="padding:0 0 16px 0">
    <span style="display:inline-block;width:10px;height:10px;border-radius:5px;background:{ACCENT}"></span>
    <span style="font-size:15px;font-weight:700;color:{INK};margin-left:6px">Job Radar</span>
   </td></tr>
   <tr><td style="padding:0 0 6px 0;font-size:22px;font-weight:700;color:{INK}">{escape(heading)}</td></tr>
   {intro_html}
   {rows}
   <tr><td align="center" style="padding:6px 0 18px 0">
    <a href="{escape(url, quote=True)}" style="font-size:14px;font-weight:600;color:{ACCENT};text-decoration:none">
     {escape(label)} &rarr;</a>
   </td></tr>
   <tr><td style="padding:12px 0 0 0;border-top:1px solid #dfe6e1;font-size:12px;color:{MUTED}">
    You receive this because alerts are switched on in Job Radar (Settings &rarr; Scans &amp; alerts).
    Pop-ups and e-mail can be turned off there at any time.
   </td></tr>
  </table>
 </td></tr>
</table></body></html>"""

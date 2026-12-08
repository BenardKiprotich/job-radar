"""Finds the "how to apply" details a posting states in its text: the e-mail address to send the
application to, and the reference to put in the subject line. Pure text matching, no network."""

import re

_EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}")
# A reference such as "AI Application, E/IID/2026", "HR/2026/014" or "JLIL 413".
_REF = r"(?P<ref>[A-Za-z0-9][^\n\"“”]{1,78}?)"
_SUBJECT_PATTERNS = (
    # "... indicating the job reference number X as the subject of your email"
    re.compile(
        rf"\b(?:reference|ref)\.?\s*(?:number|no\.?|code)?\s*[:\-]?\s*{_REF}\s+as\s+the\s+subject",
        re.IGNORECASE,
    ),
    # "... enclosing a CV to jobs@x.ke, indicating the job reference number X, by 9 November"
    re.compile(
        rf"\b(?:indicat|quot|cit|stat|includ)(?:e|ing)\s+(?:the\s+)?(?:job\s+)?(?:reference|ref)\.?\s*"
        rf"(?:number|no\.?|code)?\s*[:\-]?\s*{_REF}(?=\s*[,.;]|\s+by\s)",
        re.IGNORECASE,
    ),
    # "Subject: X" / "subject line - X" / 'with the subject "X"'
    re.compile(
        rf"\bsubject(?:\s+line)?\s*(?:of\s+(?:the\s+)?(?:e-?mail|message))?\s*[:\-]\s*[\"“]?{_REF}"
        r"(?=[\"”.\n]|$)",
        re.IGNORECASE,
    ),
    # "quote the reference number X" / "quoting job ref: X"
    re.compile(
        rf"\bquot(?:e|ing)\s+(?:the\s+)?(?:job\s+)?(?:reference|ref)\.?\s*(?:number|no\.?)?\s*[:\-]?\s*{_REF}"
        r"(?=[.,;\n]|$)",
        re.IGNORECASE,
    ),
)


def _tidy(text: str) -> str:
    # Some pages split an address across two lines ("j" / "obs@bank.co.ke"): glue it back.
    glued = re.sub(r"\n(\w)\n(?=[\w.+-]*@)", r"\n\1", text)
    return re.sub(r"[ \t]+", " ", glued)


_APPLY_CUE = re.compile(
    r"(?i)how to apply|to apply|must apply|apply online|apply (?:via|through|by|to)\b|"
    r"forward your|send your|submit your|e-?mail your|e-?mail\s*:|"
    r"applications? (?:should|must|can) be (?:sent|submitted|e-?mailed)|send (?:a|an|the) "
    r"(?:cv|application|resume)"
)
# An address next to these words is for reporting or questions, not for applying.
_NOT_APPLY = re.compile(
    r"(?i)hotline|report|suspicious|whistle|complain|ethic|queries|enquir|question|contact us"
)


def apply_email(text: str) -> str | None:
    """The address the posting says to send the application to; None when it names none.

    Only an address that follows an "apply" cue counts, and one placed next to words such as
    "report" or "hotline" is skipped: a wrong address is worse than none."""
    text = _tidy(text)
    for cue in _APPLY_CUE.finditer(text):
        found = _EMAIL.search(text[cue.end() : cue.end() + 250])
        if found is None:
            continue
        start = cue.end() + found.start()
        sentence = re.split(r"\.\s|\n\n", text[max(0, start - 160) : start])[-1]
        if _NOT_APPLY.search(sentence):
            continue
        return found.group(0).lower()
    return None


def apply_subject(text: str) -> str | None:
    """The reference the posting asks you to put in the e-mail subject, if it names one."""
    flat = re.sub(r"[ \t]*\n[ \t]*", " ", _tidy(text))
    for pattern in _SUBJECT_PATTERNS:
        match = pattern.search(flat)
        if match:
            ref = re.sub(r"\s+", " ", match.group("ref")).strip(" .,:;-")
            if len(ref) >= 3 and any(ch.isalnum() for ch in ref):
                return ref
    return None

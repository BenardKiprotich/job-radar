"""Fills gaps the source left, using only what the posting itself says.

Nothing is guessed: a value is produced only when the text states it, otherwise None.
"""

import re

# a salary-sized figure: 4+ digits or comma-grouped thousands (so "USD 8 billion" is not a salary)
_NUMBER = r"(?:\d{1,3}(?:,\d{3})+|\d{4,})(?:\.\d+)?"
_DASH = "\u2013"  # en dash, written as an escape on purpose
_CURRENCY = r"(?:kes|ksh\.?s?|k\.?sh\.?s?|usd|us\$|eur|gbp)"
_PERIOD = (
    r"(?:\s?(?:per month|monthly|per annum|annually|per year|p\.?m\.?|p\.?a\.?|gross|net|basic))*"
)
SALARY = re.compile(
    rf"(?i)\b{_CURRENCY}\s?{_NUMBER}(?:\s?(?:-|{_DASH}|to)\s?(?:{_CURRENCY}\s?)?{_NUMBER})?{_PERIOD}"
)

_EMPLOYMENT_RULES: list[tuple[str, re.Pattern[str]]] = [
    (
        "Internship",
        re.compile(
            r"(?i)\b(intern(ship)?|industrial attachment|attachment (programme|opportunity))\b"
        ),
    ),
    (
        "Fixed-term contract",
        re.compile(
            r"(?i)(fixed[- ]?term( contract)?|\d+[- ]?(months?|years?)( fixed[- ]term)?( contract)?\b(?=.*contract)"
            r"|contract (position|role|basis|of employment|appointment)|temporary (position|role|basis))"
        ),
    ),
    (
        "Permanent",
        re.compile(r"(?i)\bpermanent (and pensionable|position|role|basis|employment|terms)\b"),
    ),
    ("Part-time", re.compile(r"(?i)\bpart[- ]time\b")),
    ("Full-time", re.compile(r"(?i)\bfull[- ]time\b")),
]


def extract_salary(text: str) -> str | None:
    """The first salary figure the text states (e.g. 'KES 250,000 - 350,000 gross per month')."""
    match = SALARY.search(text)
    return match.group(0).strip() if match else None


def infer_employment_type(title: str, description: str) -> str | None:
    """A normalised employment type when the title or description states one explicitly.

    The title is checked first (a 'Fixed Term' title beats boilerplate in the description).
    """
    for text in (title, description):
        for label, pattern in _EMPLOYMENT_RULES:
            if pattern.search(text):
                return label
    return None


_CANONICAL_TYPES: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"(?i)full[\s-]?time"), "Full-time"),
    (re.compile(r"(?i)part[\s-]?time"), "Part-time"),
    (re.compile(r"(?i)permanent"), "Permanent"),
    (re.compile(r"(?i)contract(or)?"), "Contract"),
    (re.compile(r"(?i)intern(ship)?"), "Internship"),
    (re.compile(r"(?i)temporary"), "Temporary"),
]


def canonical_employment_type(label: str | None) -> str | None:
    """One spelling for the plain labels sources use ('FullTime', 'Full Time' -> 'Full-time').

    Labels carrying extra information (e.g. 'Full-Time Employee (FTE)- Hybrid') are left as
    published, because that extra information is read elsewhere.
    """
    if label is None:
        return None
    text = label.strip()
    for pattern, canonical in _CANONICAL_TYPES:
        if pattern.fullmatch(text):
            return canonical
    return text or None


# --- city of a Kenyan posting ------------------------------------------------------------------

KENYAN_CITIES = (
    "Nairobi", "Mombasa", "Kisumu", "Nakuru", "Eldoret", "Thika", "Nyeri", "Machakos", "Kisii",
    "Meru", "Kakamega", "Naivasha", "Malindi", "Kitale", "Garissa", "Embu", "Kericho", "Nanyuki",
)  # fmt: skip
# Well-known places inside Nairobi that postings use instead of the city name.
NAIROBI_AREAS = (
    "Westlands", "Upper Hill", "Kilimani", "Karen", "Lavington", "Parklands", "Gigiri", "Kasarani",
    "Embakasi", "Industrial Area", "Ngong Road", "Waiyaki Way", "Thika Road", "Mombasa Road",
    "Langata", "Ruaraka", "Muthaiga", "Bishops Gate", "Queensway House", "Gitanga Road", "CBD",
)  # fmt: skip
_CITY_RE = re.compile(r"(?i)\b(?P<city>" + "|".join(re.escape(c) for c in KENYAN_CITIES) + r")\b")
_AREA_RE = re.compile(r"(?i)\b(?:" + "|".join(re.escape(a) for a in NAIROBI_AREAS) + r")\b")
_STATED_LOCATION = re.compile(
    r"(?i)\b(?:job location|work location|duty station|place of (?:work|posting)|location|"
    r"based (?:in|at)|located (?:in|at)|stationed (?:in|at))\b\s*[:\-\u2013]?\s*"
    r"(?P<tail>[^\n.;]{0,80})"
)


def _cities_in(text: str) -> list[str]:
    found = {m.group("city").title() for m in _CITY_RE.finditer(text)}
    if _AREA_RE.search(text):
        found.add("Nairobi")
    return sorted(found)


def infer_city(location: str | None, description: str, title: str = "") -> str | None:
    """The Kenyan city a posting says it is in, or None when it does not say (or says several).

    Only explicit statements count: the title, the location field itself, or a labelled statement in the
    text such as "Location: Nairobi" / "based in Mombasa". A bare mention (for example the
    "Nairobi Securities Exchange") is not a location.
    """
    in_title = _cities_in(title)  # "Underwriter - Eldoret Branch": the role says where it is
    if len(in_title) == 1:
        return in_title[0]
    if in_title:
        return None
    in_field = _cities_in(location or "")
    if len(in_field) == 1:
        return in_field[0]
    if in_field:
        return None
    for match in _STATED_LOCATION.finditer(description):
        cities = _cities_in(match.group("tail"))
        if len(cities) == 1:
            return cities[0]
    return None

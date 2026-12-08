"""Decides whether a job is in Kenya ("primary" in the product) or elsewhere ("secondary").

A deliberately simple, explainable heuristic over free-text locations:
1. location mentions Kenya or a Kenyan town            -> Kenya
2. location mentions another known country/city        -> not Kenya
3. location empty/unknown: the employer's country decides (a Kenyan bank's "Remote" or
   untagged posting is treated as Kenyan; a US company's is not).
"""

import re

KENYA_TERMS = (
    "kenya", "nairobi", "mombasa", "kisumu", "nakuru", "eldoret", "thika", "nyeri",
    "machakos", "kisii", "kitale", "malindi", "naivasha", "kakamega", "garissa", "meru",
    "embu", "nanyuki", "kericho", "bungoma", "busia", "voi", "lamu", "narok", "kajiado",
    "ruiru", "kiambu", "kilifi", "westlands", "upper hill", "karen", "kilimani",
)  # fmt: skip

# Countries/cities that are clearly not Kenya. Not exhaustive: unknown places fall through
# to the employer-country rule.
OTHER_TERMS = (
    "uganda", "kampala", "tanzania", "dar es salaam", "arusha", "dodoma", "zanzibar",
    "rwanda", "kigali", "burundi", "bujumbura", "south sudan", "juba", "ethiopia", "addis",
    "somalia", "mogadishu", "drc", "congo", "kinshasa", "zambia", "lusaka", "malawi",
    "mozambique", "zimbabwe", "botswana", "namibia", "south africa", "johannesburg",
    "cape town", "nigeria", "lagos", "ghana", "accra", "egypt", "cairo", "morocco",
    "united states", "usa", "new york", "san francisco", "seattle", "austin", "boston",
    "united kingdom", "london", "ireland", "dublin", "germany", "berlin", "france", "paris",
    "netherlands", "amsterdam", "spain", "sweden", "stockholm", "poland", "canada",
    "toronto", "vancouver", "australia", "sydney", "india", "bangalore", "singapore",
    "dubai", "uae", "united arab emirates", "philippines", "brazil", "mexico", "latam",
    "emea", "apac", "europe", "european union",
)  # fmt: skip


def _pattern(terms: tuple[str, ...]) -> re.Pattern[str]:
    # \b keeps "voi" from matching "avoid" and "usa" from matching "thousand".
    return re.compile(r"\b(?:" + "|".join(re.escape(t) for t in terms) + r")\b", re.IGNORECASE)


_KENYA = _pattern(KENYA_TERMS)
_OTHER = _pattern(OTHER_TERMS)


def is_kenya_job(location: str | None, employer_country: str | None, title: str = "") -> bool:
    text = (location or "").strip()
    if text:
        if _KENYA.search(text):
            return True
        if _OTHER.search(text):
            return False
    else:
        # No location at all: titles like "Manager, Rwanda" still tell us something.
        if _KENYA.search(title):
            return True
        if _OTHER.search(title):
            return False
    return (employer_country or "").strip().lower() == "kenya"

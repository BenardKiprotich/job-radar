"""Questions about your data: the model plans the lookup, code runs it.

The model reads the conversation and fills in a small plan made of fixed choices (which data,
which stages, filters, a period, which fields to show, how to sort). It writes no free text and
no dates. Code validates the plan against whitelists, resolves the period to real dates, runs the
query on the database and prints the rows, so every id, name and date in an answer comes from the
data. A question that is not a data lookup (fit with your CV, advice, "what did I ask?") is
labelled as such and goes to the normal chat.

If the model is unavailable or returns something unusable, the caller falls back to the older
rule-based handlers, so nothing gets worse when the planner fails.
"""

import re
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from job_radar.modules.ai import service
from job_radar.modules.ai.provider import AiProvider, AiUnavailableError
from job_radar.modules.ai.schemas import ChatMessage
from job_radar.modules.hunt import service as hunt_service
from job_radar.modules.hunt.models import DecisionType
from job_radar.modules.jobs.models import Job, live_filter
from job_radar.shared import preferences as prefs
from job_radar.shared.utils import utcnow

INTENTS = ("query", "conversation", "other")
SOURCES = ("tracker", "jobs")
AGGREGATES = ("list", "count", "count_by_status", "count_by_employer")
STAGES = ("applied_ever", "waiting", "saved", "interview", "offer", "rejected", "ruled_out", "all")
PERIOD_FOR = ("none", "deadline", "applied", "posted")
PERIOD_KINDS = (
    "none", "today", "tomorrow", "this_week", "next_week", "last_week", "this_month", "next_month",
    "last_month", "days", "weeks", "days_ago", "weekday", "date_range", "yesterday",
)  # fmt: skip
FIELDS = (
    "employer",
    "title",
    "applied_on",
    "status",
    "deadline",
    "location",
    "follow_up",
    "note",
    "posted_on",
    "salary",
    "score",
    "url",
)
FIELDS_FOR = {
    "tracker": ("employer", "title", "applied_on", "status", "deadline", "location", "follow_up", "note", "url"),
    "jobs": ("employer", "title", "deadline", "posted_on", "location", "salary", "score", "url"),
}  # fmt: skip
DEFAULT_FIELDS = {
    "tracker": ("employer", "title", "applied_on", "status", "deadline"),
    "jobs": ("employer", "title", "deadline"),
}
REFS = ("previous_question", "previous_answer", "summary")
STATES = ("any", "open", "closed")
SORTS = ("none", "applied_on", "deadline", "posted_on", "employer", "title", "score")
LABEL = {
    "employer": "company", "title": "job title", "applied_on": "date of application",
    "status": "status", "deadline": "closing day", "location": "location",
    "follow_up": "follow-up day", "note": "note", "posted_on": "date posted",
    "salary": "salary", "score": "fit score", "url": "link",
}  # fmt: skip
MAX_ROWS = 50
DEFAULT_ROWS = 25

PLAN_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "intent": {"type": "string", "enum": list(INTENTS)},
        "ref": {"type": "string", "enum": list(REFS)},
        "state": {"type": "string", "enum": list(STATES)},
        "source": {"type": "string", "enum": list(SOURCES)},
        "aggregate": {"type": "string", "enum": list(AGGREGATES)},
        "stages": {"type": "array", "items": {"type": "string", "enum": list(STAGES)}},
        "employer": {"type": ["string", "null"]},
        "title_contains": {"type": ["string", "null"]},
        "keywords": {"type": "array", "items": {"type": "string"}},
        "role_only": {"type": "boolean"},
        "fields": {"type": "array", "items": {"type": "string", "enum": list(FIELDS)}},
        "sort": {"type": "string", "enum": list(SORTS)},
        "descending": {"type": "boolean"},
        "limit": {"type": "integer"},
        "period_for": {"type": "string", "enum": list(PERIOD_FOR)},
        "period": {"type": "string", "enum": list(PERIOD_KINDS)},
        "count": {"type": ["integer", "null"]},
        "weekday": {"type": ["string", "null"]},
        "start": {"type": ["string", "null"]},
        "end": {"type": ["string", "null"]},
    },
    "required": ["intent"],  # the model writes only the keys it needs: a short answer is a fast one
}

PLAN_SYSTEM = """Turn the user's message about their job hunt into a JSON plan. Include only the keys \
you need.
intent: query = rows or counts from their data; conversation = about this chat itself, with ref: \
previous_question, previous_answer or summary; other = anything else (fit with CV, advice, \
explaining a job).
source: tracker = their own jobs by stage with date applied, closing day, follow-up, note; \
jobs = all open postings.
stages: applied_ever = every job they applied for; waiting = applied, no reply yet; saved, \
interview, offer, rejected, ruled_out, all.
fields: only what they ask to see (employer, title, applied_on, status, deadline, location, \
follow_up, note, posted_on, salary, score, url).
period_for (deadline, applied or posted) and period (today, tomorrow, this_week, next_week, \
last_week, this_month, next_month, last_month, days, weeks, days_ago, weekday, date_range) only \
when a time phrase is said; never work out dates. A follow-up keeps the earlier settings.
Examples:
"applied jobs i.e company, job title, date of application" {"intent":"query","source":"tracker","stages":["applied_ever"],"fields":["employer","title","applied_on"]}
"how many jobs have I applied for" {"intent":"query","source":"tracker","aggregate":"count","stages":["applied_ever"]}
"which jobs close this week" {"intent":"query","source":"jobs","fields":["employer","title","deadline"],"period_for":"deadline","period":"this_week","sort":"deadline"}
"open jobs mentioning kafka" {"intent":"query","source":"jobs","keywords":["kafka"]}
"Postbank jobs I saved" {"intent":"query","source":"tracker","stages":["saved"],"employer":"Postbank"}
"applications by employer" {"intent":"query","source":"tracker","aggregate":"count_by_employer","stages":["applied_ever"]}
"what did I ask?" {"intent":"conversation","ref":"previous_question"}
"what did you say?" {"intent":"conversation","ref":"previous_answer"}
"summarise our chat" {"intent":"conversation","ref":"summary"}
"how well do I fit job 3437?" {"intent":"other"}
"how many years of experience do I have?" {"intent":"other"}
"what does this job say about testing?" {"intent":"other"}
"does my CV match the Postbank job?" {"intent":"other"}
"""


@dataclass
class Plan:
    intent: str = "other"
    state: str = "any"  # tracker only: whether the posting is still open
    ref: str = "summary"  # for a question about the chat
    source: str = "tracker"
    aggregate: str = "list"
    stages: list[str] = field(default_factory=list)
    employer: str | None = None
    title_contains: str | None = None
    keywords: list[str] = field(default_factory=list)
    role_only: bool = False
    fields: list[str] = field(default_factory=list)
    sort: str = "none"
    descending: bool = False
    limit: int = DEFAULT_ROWS
    period_for: str = "none"
    window: tuple[date, date, str] | None = None  # resolved dates and a label


# ---- planning --------------------------------------------------------------------------------


def _clean_text(value: Any, limit: int = 60) -> str | None:
    text = re.sub(r"[^\w &.,'/+#&-]", " ", str(value or ""))
    text = " ".join(text.split())[:limit]
    return text or None


def _choice(value: Any, allowed: Sequence[str], default: str) -> str:
    return value if isinstance(value, str) and value in allowed else default


def resolve_period(plan: dict[str, Any], today: date) -> tuple[date, date, str] | None:
    """The plan's period as real dates (code, not the model, does the calendar)."""
    kind = _choice(plan.get("period"), PERIOD_KINDS, "none")
    count = plan.get("count") if isinstance(plan.get("count"), int) else None
    monday = today - timedelta(days=today.weekday())
    if kind == "none":
        return None
    if kind == "yesterday":
        return today - timedelta(days=1), today - timedelta(days=1), "yesterday"
    if kind == "last_week":
        return monday - timedelta(days=7), monday - timedelta(days=1), "last week"
    if kind == "last_month":
        first = today.replace(day=1)
        previous_last = first - timedelta(days=1)
        return previous_last.replace(day=1), previous_last, "last month"
    if kind == "days_ago":
        if count is None or not 1 <= count <= 366:
            return None
        return today - timedelta(days=count), today, f"in the last {count} day{'s' * (count != 1)}"
    window = service.window_from_plan({**plan, "period": kind}, today)
    return (window.start, window.end, window.label) if window else None


_TIME_CUE = re.compile(
    r"(?i)\b(today|tonight|tomorrow|yesterday|weeks?|weekend|months?|days?|fortnight|next|last|this|"
    r"past|coming|upcoming|before|after|since|until|by|monday|tuesday|wednesday|thursday|friday|"
    r"saturday|sunday|january|february|march|april|may|june|july|august|september|october|"
    r"november|december|jan|feb|mar|apr|jun|jul|aug|sept?|oct|nov|dec)\b|\d{1,2}[/-]\d{1,2}"
)
_ORDER_CUE = re.compile(
    r"(?i)\b(latest|newest|most recent|last|descending|reverse|furthest|farthest|longest)\b"
)
_ALL_CUE = re.compile(r"(?i)\b(all|every|everything|each)\b")
_COUNT_CUE = re.compile(
    r"(?i)\b(?:top|first|last|latest|newest|oldest)\s+(\d{1,3})\b|\b(\d{1,3})\s+(?:jobs|results|rows|applications)\b"
)


def validate(raw: dict[str, Any], today: date, said: str = "") -> Plan | None:
    """A plan the code is willing to run, or None.

    `said` is what the user wrote. The model is small, so a setting it fills in without any basis
    in the user's words (a period, a sort direction, a row limit) is ignored: asking *when* jobs
    close shows the closing day, it does not limit the list to jobs closing today."""
    intent = _choice(raw.get("intent"), INTENTS, "")
    if not intent:
        return None
    if intent != "query":
        return Plan(intent=intent, ref=_choice(raw.get("ref"), REFS, "summary"))
    source = _choice(raw.get("source"), SOURCES, "tracker")
    stages = [s for s in raw.get("stages", []) if isinstance(s, str) and s in STAGES]
    fields = [f for f in dict.fromkeys(raw.get("fields", [])) if f in FIELDS_FOR[source]]
    keywords = [
        w
        for w in (
            " ".join(re.sub(r"[^\w+#. -]", "", str(k).lower()).split())
            for k in raw.get("keywords", [])[:4]
        )
        if len(w) >= 2
    ]
    count_cue = _COUNT_CUE.search(said)
    limit = (
        int(next(g for g in count_cue.groups() if g))
        if count_cue
        else (MAX_ROWS if _ALL_CUE.search(said) else DEFAULT_ROWS)
    )
    period_for = _choice(raw.get("period_for"), PERIOD_FOR, "none")
    window = resolve_period(raw, today) if period_for != "none" and _TIME_CUE.search(said) else None
    # The calendar rules are exact for the phrases they know ("in the next 3 days", "tomorrow",
    # "this week"); the model's guess is used only for wording they do not know.
    if re.search(r"(?i)\byesterday\b", said) and window is None:
        window = resolve_period({"period": "yesterday"}, today)
        if period_for == "none":
            period_for = "applied" if source == "tracker" else "posted"
    known = service._recognised_window(said, today)
    if known is not None:
        window = (known.start, known.end, known.label)
        if period_for == "none":
            period_for = "deadline" if _CLOSING.search(said) else "none"
    if period_for == "posted" and source == "tracker":
        period_for, window = "none", None  # the tracker has no posted date
    sort = _choice(raw.get("sort"), SORTS, "none")
    if sort not in {"none", "employer", "title"} and sort not in FIELDS_FOR[source]:
        sort = "none"
    return Plan(
        intent="query",
        source=source,
        state=_choice(raw.get("state"), STATES, "any"),
        aggregate=_choice(raw.get("aggregate"), AGGREGATES, "list"),
        stages=stages,
        employer=_clean_text(raw.get("employer")),
        title_contains=_clean_text(raw.get("title_contains")),
        keywords=keywords,
        role_only=bool(raw.get("role_only")),
        fields=fields or list(DEFAULT_FIELDS[source]),
        sort=sort,
        descending=bool(raw.get("descending")) and bool(_ORDER_CUE.search(said)),
        limit=max(1, min(limit, MAX_ROWS)),
        period_for=period_for if window else "none",
        window=window,
    )


_CHAT_CUE = re.compile(
    r"(?i)\b(ask|asked|asking|said|say|earlier|previous|previously|conversation|chat|discussed|"
    r"repeat|before|last time|so far|summar\w*|you (?:tell|told|showed|listed|gave|said)|did i|we)\b"
)
_LEGAL = {
    "kenya",
    "bank",
    "group",
    "ltd",
    "limited",
    "insurance",
    "of",
    "the",
    "and",
    "plc",
    "co",
    "company",
    "holdings",
    "africa",
    "financial",
    "services",
    "&",
}  # words that do not tell one employer from another
_WORDS = re.compile(r"[a-z0-9][a-z0-9&+#.-]*")
_SOONEST = re.compile(
    r"(?i)\b(soonest|earliest|closing soon|closes? soon|next to close|nearest|due first|expiring soon)\b"
)
_LATEST = re.compile(r"(?i)\b(latest|newest|most recent|recent(?:ly)?)\b")
_OLDEST = re.compile(r"(?i)\b(oldest|first ever)\b")
_BEST = re.compile(r"(?i)\b(best fit|best match|top fit|highest (?:score|fit))\b")
_SINGULAR = re.compile(
    r"(?i)\b(?:the|my|which|what(?:'s| is))\s+(?:latest|newest|most recent|oldest|soonest|earliest|best|nearest)\b[^?.!]*\b(?:job|application|one|role|posting)\b"
)
_HOW_MANY = re.compile(r"(?i)\b(how many|number of|count of|total number)\b")
_BY_EMPLOYER = re.compile(
    r"(?i)\b(?:by|per|grouped by|group by|for each|each)\s+(?:company|employer|organi[sz]ation)\b"
)
_BY_STAGE = re.compile(r"(?i)\b(?:by|per|grouped by|group by|for each|each)\s+(?:stage|status)\b")
_CLOSING = re.compile(r"(?i)\b(clos\w*|deadlines?|expir\w*|due)\b")
_CLOSED = re.compile(
    r"(?i)\b(already closed|closed|expired|passed|no longer (?:open|available)|gone)\b"
)
_STILL_OPEN = re.compile(
    r"(?i)\b(still open|still live|still available|not (?:yet )?closed|haven'?t closed|open ones)\b"
)
_IN_TITLE = re.compile(r"(?i)\b(?:in|with|having)\s+(?:the\s+)?(?:job\s+)?titles?\b")
_EXPLICIT_STAGE = (
    ("interview", re.compile(r"(?i)\binterviews?\b")),
    ("offer", re.compile(r"(?i)\boffers?\b")),
    ("saved", re.compile(r"(?i)\b(saved|bookmarked?)\b")),
    ("rejected", re.compile(r"(?i)\b(rejected|rejections?|turned (?:me )?down)\b")),
    ("ruled_out", re.compile(r"(?i)\bruled[- ]out\b")),
    ("waiting", re.compile(r"(?i)\b(waiting|no reply|pending|not heard|haven'?t heard|no response|awaiting)\b")),
)  # fmt: skip
_FIELD_CUES = {
    "employer": r"company|companies|employer|organi[sz]ation|bank|who",
    "title": r"title|role|position|job name|which job|what job|jobs? (?:i|are|were)",
    "applied_on": r"date of application|applied (?:on|date)|when (?:did i|i) appl|application date|date applied|when",
    "status": r"status|stage|where .* stand",
    "deadline": r"deadline|clos(?:e|es|ing)|due|expir\w*|last day",
    "location": r"location|where|city|town|based",
    "follow_up": r"follow[- ]?up",
    "note": r"notes?",
    "posted_on": r"posted|date posted|when .* posted|published",
    "salary": r"salary|pay|paid|remuneration|compensation",
    "score": r"fit|score|match",
    "url": r"link|url|website|page|apply (?:at|here)",
}
_MINE = re.compile(
    r"(?i)\b(my|mine|i've|ive|applied|applications?|saved|bookmarked?|interviews?|offers?|rejected)\b"
)
_STAGE_WORDS = (
    ("waiting", re.compile(r"(?i)\b(waiting|no reply|pending|not heard|haven'?t heard|no response|awaiting)\b")),
    ("saved", re.compile(r"(?i)\b(saved|bookmarked?)\b")),
    ("interview", re.compile(r"(?i)\binterviews?\b")),
    ("offer", re.compile(r"(?i)\boffers?\b")),
    ("rejected", re.compile(r"(?i)\b(rejected|rejections?|turned (?:me )?down|declined)\b")),
    ("ruled_out", re.compile(r"(?i)\bruled[- ]out\b")),
    ("applied_ever", re.compile(r"(?i)\b(applied|applications?)\b")),
)  # fmt: skip


def _key_words(name: str) -> set[str]:
    return {w for w in _WORDS.findall(name.lower()) if w not in _LEGAL and len(w) >= 2}


def link_employer(said: str, employers: Sequence[str]) -> str | None:
    """The employer the user named, found in their own employer list (not in a fixed list of names):
    every distinguishing word of the employer's name must appear in the message."""
    words = set(_WORDS.findall(said.lower()))
    best: tuple[int, str] | None = None
    for name in employers:
        key = _key_words(name)
        if key and key <= words and (best is None or len(key) > best[0]):
            best = (len(key), name)
    return best[1] if best else None


_DATA_NOUN = re.compile(
    r"(?i)\b(jobs?|roles?|postings?|vacanc\w*|positions?|applications?|applied|apply|saved|bookmarked?|"
    r"interviews?|offers?|rejected|rejections?|ruled|employers?|compan(?:y|ies)|deadlines?|closing|"
    r"closes?|closed|expir\w*|tracker|pipeline|listings?|adverts?|openings?)\b"
)
_ABOUT_ONE_JOB = re.compile(
    r"(?i)\b(this|that|the)\s+(job|role|advert|posting|position)\b.*\b(say|says|require\w*|ask\w*|involve\w*|"
    r"mean\w*|expect\w*|about|responsibilit\w*|details?|explain\w*|describe\w*|summari\w*)\b"
    r"|\b(explain|describe|summari[sz]e|what does|what do)\b.*\b(this|that|the)\s+(job|role|advert|posting|position)\b"
)


def refine(plan: Plan, said: str, last: str, employers: Sequence[str]) -> Plan:
    """Fill what the small model left out, from the user's words and their own data. It never
    overrides a choice the model made: it adds a missing employer, keywords, stage, sort, grouping
    or limit, and corrects a question about the chat that has no sign of being one."""
    if plan.intent == "conversation" and plan.ref == "summary":
        # what kind of chat question it is, from the verb, when the model did not say
        if re.search(r"(?i)\b(ask|asked|asking)\b", last):
            plan.ref = "previous_question"
        elif re.search(
            r"(?i)\b(said|say|tell|answer(?:ed)?|repl(?:y|ied)|told|showed|listed|gave)\b", last
        ):
            plan.ref = "previous_answer"
    if plan.intent == "conversation" and not _CHAT_CUE.search(last):
        # "any offers yet?" is about the data, not about the chat: look it up when a stage is named
        stages = [name for name, pattern in _STAGE_WORDS if pattern.search(last)][:1]
        if stages:
            plan = Plan(
                intent="query",
                source="tracker",
                stages=stages,
                fields=list(DEFAULT_FIELDS["tracker"]),
            )
        else:
            return Plan(intent="other")
    if plan.intent != "query":
        return plan
    # A lookup must be about the user's data: "how many years of experience do I have?" and "what
    # does this job say about testing?" are questions for the chat, whatever the model said.
    if not _DATA_NOUN.search(said) or _ABOUT_ONE_JOB.search(last):
        return Plan(intent="other")
    if plan.employer is None:
        plan.employer = link_employer(said, employers)
    # only the fields the user asks for (or the usual few): a model that lists all of them for
    # "show me jobs at Absa" buries the answer
    asked = {f for f, cue in _FIELD_CUES.items() if re.search(cue, last, re.IGNORECASE)}
    usual = set(DEFAULT_FIELDS[plan.source])
    kept = [f for f in plan.fields if f in usual or f in asked]
    plan.fields = kept or list(DEFAULT_FIELDS[plan.source])
    # a stage the user names beats a different one the model picked
    explicit = [name for name, pattern in _EXPLICIT_STAGE if pattern.search(last)]
    if plan.source == "tracker" and explicit and not set(explicit) & set(plan.stages):
        plan.stages = explicit
    if plan.source == "tracker" and plan.state == "any":
        if _STILL_OPEN.search(last):
            plan.state = "open"
        elif _CLOSED.search(last):
            plan.state = "closed"
    if plan.source == "jobs" and not plan.keywords:
        named = _key_words(plan.employer or "")
        plan.keywords = [t for t in service._search_terms(said) if t not in named][:4]
    if _CLOSING.search(last) and not _MINE.search(last) and plan.source == "tracker":
        plan.source = "jobs"  # "jobs closing soonest" is about open postings, not your tracker
        plan.fields = [f for f in plan.fields if f in FIELDS_FOR["jobs"]] or list(
            DEFAULT_FIELDS["jobs"]
        )
    if plan.source == "tracker" and not plan.stages:
        plan.stages = [name for name, pattern in _STAGE_WORDS if pattern.search(last)][:1] or [
            "all"
        ]
    if _IN_TITLE.search(last) and plan.keywords:
        plan.title_contains = plan.title_contains or " ".join(
            plan.keywords
        )  # "with cloud in the title"
        plan.keywords = []
    if plan.aggregate == "list":
        if _BY_EMPLOYER.search(last):
            plan.aggregate = "count_by_employer"
        elif _BY_STAGE.search(last):
            plan.aggregate = "count_by_status"
        elif _HOW_MANY.search(last):
            plan.aggregate = "count"
    if plan.sort == "none" and plan.aggregate == "list":
        if _SOONEST.search(last):
            plan.sort, plan.descending = "deadline", False
        elif _LATEST.search(last):
            plan.sort, plan.descending = (
                ("applied_on" if plan.source == "tracker" else "posted_on"),
                True,
            )
        elif _OLDEST.search(last):
            plan.sort, plan.descending = (
                ("applied_on" if plan.source == "tracker" else "posted_on"),
                False,
            )
        elif _BEST.search(last) and plan.source == "jobs":
            plan.sort, plan.descending = "score", False
            if "score" not in plan.fields:
                plan.fields.append("score")
    if plan.aggregate == "list" and plan.sort in {"applied_on", "posted_on"}:
        if _LATEST.search(last):  # "newest first" reverses a date order the model already chose
            plan.descending = True
        elif _OLDEST.search(last):
            plan.descending = False
    if (
        plan.aggregate == "list"
        and plan.sort != "none"
        and _SINGULAR.search(last)
        and plan.limit == DEFAULT_ROWS
        and not _ALL_CUE.search(said)
    ):
        plan.limit = 1
    return plan


def conversation_excerpt(messages: Sequence[ChatMessage], turns: int = 6, width: int = 280) -> str:
    return "\n".join(f"{m.role.upper()}: {m.content[:width]}" for m in messages[-turns:])


def plan_for(
    provider: AiProvider,
    messages: Sequence[ChatMessage],
    today: date,
    employers: Sequence[str] = (),
) -> Plan | None:
    """Ask the local model what the last message wants, then check and complete its answer in code;
    None when the model cannot say."""
    prompt = f"Today is {today:%A %d %B %Y}.\nConversation:\n{conversation_excerpt(messages)}\n\nPlan for the last USER message:"
    try:
        raw = provider.generate_json(PLAN_SYSTEM, prompt, PLAN_SCHEMA)
    except AiUnavailableError:
        return None
    said = " ".join(m.content for m in messages[-6:] if m.role == "user")
    plan = validate(raw, today, said)
    return refine(plan, said, messages[-1].content, employers) if plan else None


# ---- running a plan --------------------------------------------------------------------------


@dataclass
class Row:
    job_id: int
    values: dict[str, str]
    sort_key: dict[str, Any]
    status: str = ""
    employer: str = ""


def _day(value: date | None) -> str:
    return f"{value:%d %b %Y}" if value else ""


def _deadline_text(expires: date | None, live: bool, today: date) -> str:
    if expires is None:
        return "no deadline listed"
    left = (expires - today).days
    if not live or left < 0:
        return f"closed ({_day(expires)})"
    when = "today" if left == 0 else f"in {left} day{'s' * (left != 1)}"
    return f"closes {_day(expires)} ({when})"


def _in_window(day: date | None, window: tuple[date, date, str] | None) -> bool:
    return window is None or (day is not None and window[0] <= day <= window[1])


def _tracker_rows(db: Session, plan: Plan, today: date, tz_name: str) -> list[Row]:
    from zoneinfo import ZoneInfo

    zone = ZoneInfo(tz_name)
    stages = set(plan.stages) or {"all"}
    rows: list[Row] = []
    for item in hunt_service.tracker(db, include_ruled_out=True).items:
        decision = item.decision.value
        applied_events = [e.at for e in item.history if e.stage == DecisionType.applied]
        applied_at = min(applied_events) if applied_events else None
        went_through_applied = applied_at is not None or item.decision in (
            DecisionType.applied, DecisionType.interview, DecisionType.offer, DecisionType.rejected,
        )  # fmt: skip
        match = (
            (("applied_ever" in stages) and went_through_applied and decision != "ruled_out")
            or (("waiting" in stages) and decision == "applied")
            or (decision in stages)
            or (("all" in stages) and decision != "ruled_out")
        )
        if not match:
            continue
        if plan.state == "open" and not item.is_live:
            continue
        if plan.state == "closed" and item.is_live:
            continue
        if plan.employer and plan.employer.lower() not in item.employer_name.lower():
            continue
        if plan.title_contains and plan.title_contains.lower() not in item.title.lower():
            continue
        if plan.keywords and not all(
            service._contains(k).search(f"{item.title} {item.employer_name}".lower())
            for k in plan.keywords
        ):
            continue
        applied_on = (
            (applied_at or item.stage_changed_at).astimezone(zone).date()
            if (applied_at or went_through_applied)
            else None
        )
        expires = item.expires_at.date() if item.expires_at else None
        if plan.period_for == "deadline" and not _in_window(expires, plan.window):
            continue
        if plan.period_for == "applied" and not _in_window(applied_on, plan.window):
            continue
        values = {
            "employer": item.employer_name,
            "title": item.title,
            "applied_on": f"applied {_day(applied_on)}" if applied_on else "not applied",
            "status": decision.replace("_", " ").title(),
            "deadline": _deadline_text(expires, item.is_live, today),
            "location": item.location or "no location listed",
            "follow_up": f"follow up {_day(item.follow_up_on)}"
            if item.follow_up_on
            else "no follow-up set",
            "note": item.note or "no note",
            "url": item.url,
        }
        rows.append(
            Row(
                item.job_id,
                values,
                {
                    "applied_on": applied_on or date.max,
                    "deadline": expires or date.max,
                    "employer": item.employer_name.lower(),
                    "title": item.title.lower(),
                },
                status=decision.replace("_", " ").title(),
                employer=item.employer_name,
            )
        )
    return rows


def _job_rows(db: Session, plan: Plan, today: date) -> list[Row]:
    now = utcnow()
    keywords = prefs.role_keywords(db) if plan.role_only else []
    scores: dict[int, int] = {}
    if "score" in plan.fields or plan.sort == "score":
        from job_radar.config.settings import get_settings

        hunt = hunt_service.build_hunt(db, get_settings().hunt_profile_path)
        scores = {j.job_id: j.score for j in hunt.items}
    patterns = [service._contains(k) for k in plan.keywords]
    rows: list[Row] = []
    for job in db.scalars(select(Job).where(live_filter(now, prefs.max_undated_age_days(db)))):
        if plan.employer and plan.employer.lower() not in job.employer_name.lower():
            continue
        if plan.title_contains and plan.title_contains.lower() not in job.title.lower():
            continue
        if keywords and not service.role_related(job.title, keywords):
            continue
        if patterns:
            text = f"{job.title}\n{job.employer_name}\n{job.description_text}".lower()
            if not all(p.search(text) for p in patterns):
                continue
        expires = job.expires_at.date() if job.expires_at else None
        posted = (job.posted_at or job.first_seen_at).date()
        if plan.period_for == "deadline" and not _in_window(expires, plan.window):
            continue
        if plan.period_for == "posted" and not _in_window(posted, plan.window):
            continue
        values = {
            "employer": job.employer_name,
            "title": job.title,
            "deadline": _deadline_text(expires, True, today),
            "posted_on": f"posted {_day(posted)}",
            "location": job.location or "no location listed",
            "salary": job.salary_text or "no salary listed",
            "score": f"fit {scores[job.id]}" if job.id in scores else "fit n/a",
            "url": job.url,
        }
        rows.append(
            Row(
                job.id,
                values,
                {
                    "deadline": expires or date.max,
                    "posted_on": posted,
                    "employer": job.employer_name.lower(),
                    "title": job.title.lower(),
                    "score": -scores.get(job.id, -1),
                },
                employer=job.employer_name,
            )
        )
    return rows


def describe(plan: Plan) -> str:
    """What the question was understood as, in words, for the first line of the answer."""
    subject = {
        "applied_ever": "jobs you applied for", "waiting": "applications waiting for a reply",
        "saved": "saved jobs", "interview": "jobs at interview stage", "offer": "offers",
        "rejected": "rejected applications", "ruled_out": "jobs you ruled out", "all": "tracked jobs",
    }  # fmt: skip
    if plan.source == "jobs":
        text = "open jobs"
    else:
        text = " and ".join(subject.get(s, s) for s in plan.stages) or "tracked jobs"
    parts = [
        {"closed": "closed", "open": "still open"}.get(plan.state, "")
        + (" " if plan.state in {"closed", "open"} else "")
        + text
    ]
    if plan.employer:
        parts.append(f"at {plan.employer}")
    if plan.title_contains:
        parts.append(f'with "{plan.title_contains}" in the title')
    if plan.keywords:
        parts.append(f"mentioning {', '.join(plan.keywords)}")
    if plan.role_only:
        parts.append("matching your role keywords")
    if plan.window:
        what = {"deadline": "closing", "applied": "applied", "posted": "posted"}[plan.period_for]
        if plan.period_for == "applied" and "applied" in text:
            what = ""  # "jobs you applied for last week", not "...applied for applied last week"
        parts.append(
            " ".join(x for x in (what, plan.window[2]) if x)
            + f" ({_day(plan.window[0])} to {_day(plan.window[1])})"
        )
    return " ".join(parts)


def _singular(text: str, n: int) -> str:
    """ "1 open jobs" reads wrong: use the singular noun for a count of one."""
    if n != 1:
        return text
    for plural, single in (("applications", "application"), ("jobs", "job"), ("offers", "offer")):
        text = re.sub(rf"\b{plural}\b", single, text, count=1)
    return text


def run(db: Session, plan: Plan, today: date, tz_name: str) -> str:
    """Execute a validated query plan and print the answer."""
    rows = (
        _tracker_rows(db, plan, today, tz_name)
        if plan.source == "tracker"
        else _job_rows(db, plan, today)
    )
    said = describe(plan)
    said_n = _singular(said, len(rows))
    if not rows:
        return f"Nothing found for: {said}.\n\n(Read straight from your {'tracker' if plan.source == 'tracker' else 'job list'}.)"
    if plan.aggregate == "count":
        return f"{len(rows)} {said_n}.\n\n(Counted straight from your {'tracker' if plan.source == 'tracker' else 'job list'}.)"
    if plan.aggregate in {"count_by_status", "count_by_employer"}:
        by_status = plan.aggregate == "count_by_status"
        counts: dict[str, int] = {}
        for row in rows:
            name = row.status if by_status else row.employer
            counts[name] = counts.get(name, 0) + 1
        lines = [
            f"  {name}: {n}" for name, n in sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))
        ]
        return (
            f"{len(rows)} {said_n}, by {'stage' if plan.aggregate == 'count_by_status' else 'employer'}:\n"
            + "\n".join(lines)
            + "\n\n(Counted straight from your data.)"
        )
    if plan.sort != "none":
        rows.sort(key=lambda r: r.sort_key.get(plan.sort, 0), reverse=plan.descending)
    elif plan.source == "tracker":
        rows.sort(key=lambda r: r.sort_key["applied_on"])
    else:
        rows.sort(key=lambda r: r.sort_key["deadline"])
    shown = rows[: plan.limit]
    lines = [f"  #{r.job_id} " + " | ".join(r.values[f] for f in plan.fields) for r in shown]
    more = f"\n  ...and {len(rows) - len(shown)} more" if len(rows) > len(shown) else ""
    names = ", ".join(LABEL[f] for f in plan.fields)
    cut = f"; first {len(shown)} of {len(rows)}" if len(rows) > len(shown) else ""
    return (
        f"{len(rows)} {said_n} (showing {names}{cut}):\n"
        + "\n".join(lines)
        + more
        + f"\n\n(Read straight from your {'tracker' if plan.source == 'tracker' else 'job list'}.)"
    )


def answer_about_chat(plan: Plan, messages: Sequence[ChatMessage]) -> str | None:
    """ "What did I ask?" / "what did you say?" answered by quoting the messages exactly; None for
    a summary, which needs the model."""
    earlier = list(messages[:-1])
    asked = [m.content for m in earlier if m.role == "user"]
    said = [m.content for m in earlier if m.role == "assistant"]
    if plan.ref == "previous_question":
        if not asked:
            return "You have not asked anything before this."
        text = f"You asked: \u201c{asked[-1]}\u201d"
        if len(asked) > 1:
            text += "\nBefore that: " + "; ".join(
                f"\u201c{q}\u201d" for q in reversed(asked[-3:-1])
            )
        return text
    if plan.ref == "previous_answer":
        return f"I answered:\n{said[-1]}" if said else "I have not answered anything yet."
    return None

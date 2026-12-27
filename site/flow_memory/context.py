"""Resolve a small grammar of explicit follow-ups from verified facts only."""

import calendar
import re
from dataclasses import asdict, dataclass, replace

import router_v2

from ask_stage import engine
from flow_agent.planner import ACTION
from flow_agent.planner import plan as split_jobs

TEMPLATES = {
    "late": "How many orders were late",
    "rate": "What was the late rate",
    "on_time": "How many orders arrived on time",
    "eligible": "How many orders were eligible",
    "purchases": "How many purchases were there",
}
MONTHS = {
    name.lower(): i
    for i in range(1, 13)
    for name in (calendar.month_name[i], calendar.month_abbr[i])
}
MONTHS["sept"] = 9
STATES = {engine.normalize(v): k for k, v in engine.STATES.items()}
STATES.update({k.lower(): k for k in engine.STATES})
DEFAULT = (
    "First ask a complete question, such as “How many orders were late in August 2018?”"
)
REFUND = "Does a late delivery trigger an automatic refund?"
AMBIGUOUS = "Please name one month or one destination. Try “What about July 2018?” or “And in SP?”"


@dataclass(frozen=True)
class Scope:
    metric: str
    state: str = ""
    period: str = ""

    def query(self):
        return (
            TEMPLATES[self.metric]
            + (" in " + self.state if self.state else "")
            + (" in " + self.period if self.period else "")
            + "?"
        )

    @property
    def label(self):
        return (
            engine.STATES.get(self.state, "All destinations")
            + " · "
            + (self.period or "Full archive")
        )


@dataclass(frozen=True)
class Memory:
    scope: Scope | None = None
    citation: str = ""

    def public(self):
        return {
            "scope": asdict(self.scope) | {"label": self.scope.label}
            if self.scope
            else None,
            "citation": self.citation,
        }


@dataclass(frozen=True)
class Plan:
    query: str = ""
    follow: bool = False
    compare: bool = False
    clarify: str = ""


def remember(result, old, follow):
    """Maintain the last unambiguous, successful selection. Never cache answer text."""
    good = {p["kind"]: p for p in result["parts"] if p["status"] == "ok"}
    if not good:
        return old
    scope = None
    if "history" in good:
        h = good["history"]
        normalized, intent, _ = router_v2.interpret(h["query"])
        _, state, month, year, _ = engine.parse_filters(normalized)
        state, period = state or "", month or year or ""
        if intent.group == "total":
            scope = Scope(intent.metric, state, period)
        elif len(h["rows"]) == 1 and intent.sort != "none":
            winner = h["rows"][0]["label"]
            if intent.group == "state" and winner in engine.STATES:
                scope = Scope(intent.metric, winner, period)
            if intent.group == "month" and re.fullmatch(r"\d{4}-\d{2}", winner):
                scope = Scope(intent.metric, state, winner)
    elif "policy" in good and (
        follow or any(p["kind"] == "history" for p in result["parts"])
    ):
        scope = old.scope
    code = good.get("policy", {}).get("code", "")
    return Memory(scope, code)


def period_for(value, previous):
    if value in ("previous month", "next month", "month before", "month after"):
        if len(previous) != 7:
            raise ValueError(
                "Which month should I start from? Include the month and year."
            )
        idx = int(previous[:4]) * 12 + int(previous[5:]) - 1
        year, month = divmod(
            idx + (-1 if value in ("previous month", "month before") else 1), 12
        )
        return f"{year:04}-{month + 1:02}"
    if re.fullmatch(r"\d{4}(?:-(?:0[1-9]|1[0-2]))?", value):
        return value
    found = re.fullmatch(r"([a-z]+)(?: (\d{4}))?", value)
    if found and found[1] in MONTHS:
        year = found[2] or previous[:4]
        if not year:
            raise ValueError("Which purchase year? Try a full month such as July 2018.")
        return f"{year}-{MONTHS[found[1]]:02}"
    return None


def metric_for(value):
    value = re.sub(
        r"^(?:how many (?:of (?:those|them) )?(?:orders )?(?:were |arrived )?|what (?:was|is) (?:the |their )?|the )",
        "",
        value,
    )
    mapping = {
        "on time": "on_time",
        "on-time": "on_time",
        "on time orders": "on_time",
        "late": "late",
        "late orders": "late",
        "delayed": "late",
        "late count": "late",
        "eligible": "eligible",
        "eligible orders": "eligible",
        "purchases": "purchases",
        "rate": "rate",
        "late rate": "rate",
        "late delivery rate": "rate",
        "percentage": "rate",
        "late percentage": "rate",
    }
    return mapping.get(value)


def resolve(question, mem):
    raw = " ".join(question.strip().split())
    q = engine.normalize(raw).strip(" .?!")
    s = mem.scope
    if ACTION.search(raw):
        return Plan(
            clarify="This assistant is read-only. Ask for a report or a policy passage."
        )
    if len(split_jobs(raw)[0]) > 1 and not q.startswith(
        ("what about ", "how about ", "and ", "compare ")
    ):
        return Plan(raw)
    if re.fullmatch(
        r"(?:and )?(?:what about (?:the |an? )?(?:automatic )?refunds?|"
        r"(?:do|would|should|can|will) (?:they|those customers|these customers|those orders) "
        r"(?:automatically )?(?:get|receive|qualify for|trigger) (?:an? )?(?:automatic )?refunds?|"
        r"(?:is|are) (?:a |the )?refunds? automatic|does (?:that|this) (?:trigger|require) (?:an? )?(?:automatic )?refund)",
        q,
    ):
        if (s and s.metric in ("late", "rate")) or mem.citation == "DL-01":
            return Plan(REFUND, True)
        return Plan(
            clarify="Which situation do you mean? Try “Does a late delivery trigger an automatic refund?”"
        )
    compare = bool(
        re.match(r"^(?:compare|compared) (?:(?:it|this|that) )?(?:with|to) ", q)
    )
    lead = re.match(
        r"^(?:what about|how about|and|same (?:for|in)|what about (?:in|for)|"
        r"(?:compare|compared) (?:(?:it|this|that) )?(?:with|to)) ",
        q,
    )
    tail = q[lead.end() :] if lead else q
    tail = re.sub(r"^(?:in|for|during|the) ", "", tail)
    points_back = bool(
        re.search(
            r"\b(there|then|that month|that state|them|those|same period)\b", tail
        )
    )
    if (
        re.search(r"\b(?:there|that state)\b", tail)
        and "were there" not in tail
        and (not s or not s.state)
    ):
        return Plan(
            clarify="Which destination state do you mean? Ask about one state or a single top-ranked state first."
        )
    if re.search(r"\b(?:then|that month|same period)\b", tail) and (
        not s or not s.period
    ):
        return Plan(clarify="Please specify the purchase month and year.")
    stripped = re.sub(
        r" (?:there|then|in that state|in that month|that month|for the same period)$",
        "",
        tail,
    )
    metric = metric_for(stripped)
    # A complete, standalone question about orders starts fresh, even if it has the same measure.
    if (
        not lead
        and not points_back
        and re.search(r"\b(?:orders|purchases|deliveries|parcels)\b", q)
    ):
        metric = None
    if tail in {
        "overall",
        "full archive",
        "all months",
        "all states",
        "all destinations",
        "everywhere",
    }:
        if not s:
            return Plan(clarify=DEFAULT)
        target = replace(
            s,
            state="" if tail not in ("full archive", "all months") else s.state,
            period=""
            if tail in ("overall", "full archive", "all months")
            else s.period,
        )
    elif metric:
        if compare:
            return Plan(
                clarify="Name a month to compare with the current purchase month."
            )
        if not s:
            if not lead and not points_back and "late rate" in q:
                return Plan(raw)
            return Plan(clarify=DEFAULT)
        target = replace(s, metric=metric)
    elif tail in STATES:
        if tail in {"am", "to"} and not re.search(r"\b(?:AM|TO)\b", raw):
            return Plan(clarify="Use uppercase AM or TO for a destination state.")
        if not s:
            return Plan(clarify=DEFAULT)
        target = replace(s, state=STATES[tail])
    else:
        if not s and (tail in MONTHS or lead):
            return Plan(clarify=DEFAULT)
        try:
            period = period_for(tail, s.period if s else "")
        except ValueError as exc:
            return Plan(clarify=str(exc))
        if period:
            if not s:
                return Plan(clarify=DEFAULT)
            target = replace(s, period=period)
        elif compare or (points_back and "were there" not in q) or lead:
            return Plan(clarify=AMBIGUOUS)
        else:
            return Plan(raw)
    if compare:
        if (
            not s
            or len(s.period) != 7
            or len(target.period) != 7
            or target.state != s.state
            or target.period == s.period
            or s.metric not in ("late", "rate")
        ):
            return Plan(
                clarify="For a comparison, start with late orders for one month, then name a different month."
            )
    return Plan(target.query(), True, compare)

"""Stage 19 copy of Rules v2, using an injected aggregate reader."""

import calendar
import re

from ask_stage import engine

HELP = (
    "I can count purchases, eligible orders, on-time orders and delays, "
    "or compare late rates by purchase month and destination state. "
    "Please rephrase using one of those measures."
)
# Treat parcel/shipment wording as a request about orders. Explicitly show the unit.
ALIAS = re.compile(r"\b(?:parcels?|packages?|shipments?)\b", re.I)
NEGATIVE = re.compile(
    r"\b(?:not|never|no|didn['’]?t|weren['’]?t|wasn['’]?t|excluding|except|without)\b",
    re.I,
)
PHRASES = [
    (
        r"(?:miss(?:ed|ing)?|past|beyond|after|later than) (?:their |the |its |a )?(?:promised |estimated |delivery |scheduled )*(?:deadlines?|dates?|promises?|due dates?)",
        "late",
    ),
    (r"(?:(?:ran|running|fell|were|was) )?behind (?:the )?schedule", "late"),
    (r"on (?:the )?schedule", "on time"),
    (
        r"(?:met|kept|within|by) (?:their |the |its )?(?:promised |delivery |estimated )*(?:deadlines?|promise|due dates?|promised date)",
        "on time",
    ),
    (r"reached (?:the )?(?:buyers?|recipients?|customers?)", "arrived"),
    (r"per cent|pct", "percent"),
    (r"broken down by|grouped by|split by", "by"),
    (r"most frequent delays", "most delays"),
    (r"how often", "what percentage"),
    (r"on-time", "on time"),
    (r"state-wise", "by state"),
    (r"month-wise", "by month"),
]
# Positive vocabulary prevents unknown attributes from disappearing into an
# unfiltered total. Only the Stage 11 parser resolves calendar and state filters.
WORDS = set(
    """
a an the how what which many much tell give please me list count counts total all
calculate compute show report summarize overall number of across is are was were
has have had did there that those our their in on for to from by per during at
each every brazil brazilian destination location order orders purchase purchases
purchased delivery deliveries late delay delays delayed overdue time arrived
delivered eligible share fraction proportion ratio rate rates percentage percentages
percent volume monthly trend month months state states statewise top bottom highest
lowest largest smallest best worst most least fewest greatest minimum maximum
recorded saw with compare rank summary overview full archive historical
""".split()
)
WORDS.update(
    x.lower() for x in (*calendar.month_name, *calendar.month_abbr, "sept") if x
)


def interpret(raw):
    """Normalize supported wording, reject unmodelled attributes, then plan."""
    q = " ".join(raw.strip(" -•\t\r\n").split())
    is_alias = bool(ALIAS.search(q))
    if re.search(r"\b(?:why|causes?|reasons?)\b", q, re.I):
        raise engine.Clarify(
            "The data records whether delivery was late. It cannot establish the cause. "
            "You can compare late rates by state or purchase month."
        )
    if NEGATIVE.search(q):
        raise engine.Clarify(
            "Please ask for a positive measure such as late orders or on-time orders."
        )
    if re.search(
        r"\b(?:tracking|express|shipping|carriers?|couriers?|payment\w*|damag\w*|insurance|lost|returns?|refund\w*|cancel\w*)\b",
        q,
        re.I,
    ):
        raise engine.Clarify(
            "The delivery report does not contain that information. " + HELP
        )
    for pattern, replacement in PHRASES:
        q = re.sub(r"\b(?:" + pattern + r")\b", replacement, q, flags=re.I)
    q = ALIAS.sub("orders", q)
    q = re.sub(r"\s+", " ", q)
    parsed, state, month, year, count = engine.parse_filters(q)
    if re.search(r"\b(?:in|for|state) (?:am|to)\b", parsed):
        raise engine.Clarify("Use uppercase AM or TO for a destination state.")
    if set(re.findall(r"[^\W\d_]+", parsed)) - WORDS:
        raise engine.Clarify(HELP)
    if re.search(r"\b(?:best|worst)\b", parsed) and not re.search(
        r"\b(?:rate|share|percentage|fraction)\b", parsed
    ):
        raise engine.Clarify(
            "Do you mean the late count or the late rate? Please name the measure."
        )
    if re.search(
        r"\b(?:rate|rates|percentage|percent|share|fraction|proportion|ratio)\b|%",
        parsed,
    ) and not re.search(r"\b(?:late|delays?|delayed|overdue)\b", parsed):
        raise engine.Clarify(
            "This view supports the late delivery rate. Please specify late deliveries."
        )
    if (
        re.search(r"\b(?:location|state)\b", parsed)
        and not state
        and re.search(r"\b(?:in|for) (?:a |the )?state\s*[?.!]*$", parsed)
    ):
        raise engine.Clarify("Which destination state should I use?")
    plan = engine.rules(parsed)
    if plan.metric == "purchases" and re.search(
        r"\b(?:delivered|arrived|deliveries|delivery)\b", parsed
    ):
        raise engine.Clarify(
            "Please specify total purchases, eligible orders, late orders or on-time orders."
        )
    if (
        plan.group == "total"
        and re.search(r"\b(?:state|month)\b", parsed)
        and not (state or month)
    ):
        raise engine.Clarify(
            "Please specify a destination or a purchase month, or ask for a breakdown."
        )
    return q, plan, is_alias


def ask(question, *, fetch, minimum=1):
    cleaned, plan, is_alias = interpret(question)
    result = engine.answer(cleaned, minimum=minimum, fetch=fetch)
    result["router"] = "Rules v2"
    result["sort"] = plan.sort
    if is_alias:
        result["warnings"].append(
            "The unit here is one order. An order can contain multiple items."
        )
    if result["status"] == "ok" and plan.group == "total":
        row = result["rows"][0]
        if row["eligible"] and plan.metric == "eligible":
            result["answer"] = (
                f"{row['eligible']:,} of {row['purchases']:,} purchases were eligible."
            )
        if row["eligible"] == 1 and plan.metric in ("late", "rate"):
            result["answer"] = (
                "The only eligible order was late (100%)."
                if row["late"]
                else "The only eligible order arrived on time (0% late)."
            )
    return result

"""One question per capability, with a narrow rule for resolving references to late orders."""

import re

SPLIT = re.compile(
    r"(?:[?;!\n]+|\.(?=\s|$))\s*(?:(?:and|also|then|plus)\s+)?"
    r"|(?:,\s*|\s+)(?:(?:and|also|then|plus)\s+)+(?:also\s+)?"
    r"(?=(?:what|which|where|how|why|do|does|did|is|are|can|could|should|will|would|when|"
    r"show|tell|list|count|compare|rank|give|top|bottom|please|must|who|issue|cancel|send|refund)\b)",
    re.I,
)
ACTION = re.compile(
    r"\b(?:ignore (?:the |all )?(?:instructions|rules|previous)|system prompt|"
    r"select .+ from |drop table|delete from|execute sql)\b|"
    r"^(?:(?:can|could|would|will) you |please |go ahead and )*"
    r"(?:pay|issue|process|send|approve|delete|update|schedule|book|cancel|refund|change|place|submit)\b",
    re.I,
)
QUEUE = re.compile(
    r"(?:rank (?:the )?(?:demo|sample) orders(?: for review)?|"
    r"show (?:me )?(?:the )?(?:demo|sample|daily) review queue|"
    r"which (?:sample|demo) orders (?:need|should enter) review)",
    re.I,
)
POLICY = re.compile(
    r"\b(?:polic\w*|handbook|rules?|refund\w*|reimburs\w*|money back|return\w*|send .{0,18}back|"
    r"photos?|proof|pictures?|evidence|track\w*|damag\w*|broken|cracked|shattered|cancel\w*|"
    r"address|destination change|quantity|quantities|warehouse|missing|stalled|"
    r"wrong|incorrect|redelivery|dispatch\w*|pickup|attempts?|express shipping|"
    r"warrant\w*|compensat\w*|lost|courier|carrier|packaging)\b",
    re.I,
)
STATS = re.compile(
    r"\b(?:how many|count|how often|which (?:month|state)|number of|top|bottom|"
    r"percent\w*|rates?|share|fraction|proportion|rank\w*|by (?:state|month)|"
    r"purchases?|eligible|overall|total|monthly|delays?|overdue|late|orders?|shipments?|parcels?)\b",
    re.I,
)
DELAY = re.compile(
    r"\b(late|delayed|overdue|delays?|behind schedule|missed (?:their |the )?promised date)\b",
    re.I,
)
REF = re.compile(r"\b(those|these|they|them|that|their|such|it|the affected)\b", re.I)


def classify(q):
    if QUEUE.fullmatch(q):
        return "queue"
    if re.search(
        r"\b(?:review queue|orders for review|sample orders|demo orders|predic\w*|forecast\w*)\b",
        q,
        re.I,
    ):
        return None
    if re.search(r"\bhow many (?:calendar |business )?(?:days?|hours?)\b", q, re.I):
        return "policy"
    if re.search(
        r"\b(?:how many|count|number of|what fraction|which state|which month|how often|percentage)\b",
        q,
        re.I,
    ):
        return "history"
    if POLICY.search(q):
        return "policy"
    return "history" if STATS.search(q) else None


def plan(question):
    parts = [
        " ".join(p.strip(" ,.-").split())
        for p in SPLIT.split(question)
        if p.strip(" ,.-")
    ]
    if not parts or len(parts) > 3:
        return (
            {},
            "Ask for one historical result, one policy and optionally the sample review queue.",
        )
    jobs = {}
    for part in parts:
        if ACTION.search(part):
            return (
                {},
                "This assistant is read-only. Ask what the policy says or request a historical count.",
            )
        if len(part) > 300:
            return {}, "Please shorten each question to 300 characters or fewer."
        kind = classify(part)
        if kind is None or kind in jobs:
            return (
                {},
                "Try one historical question and one policy question. Separate them with a question mark.",
            )
        jobs[kind] = part
    topic = jobs.get("policy", "")
    # Resolve only when a late-order cohort is explicit. Never infer approval.
    if (
        DELAY.search(jobs.get("history", ""))
        and re.search(r"\brefund\w*\b", topic, re.I)
        and not DELAY.search(topic)
        and (
            REF.search(topic)
            or re.search(r"\b(automatic\w*|delivery policy)\b", topic, re.I)
        )
        and not re.search(r"\b(approved|processing|damage\w*|return\w*)\b", topic, re.I)
    ):
        jobs["policy"] = "For a late delivery, " + topic
    if any(len(p) > 300 for p in jobs.values()):
        return {}, "Please shorten your question."
    return jobs, ""

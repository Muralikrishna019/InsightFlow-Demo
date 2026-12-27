"""Fictional handbook retrieval using Stage 13 keyword weights and coverage rules."""

import math
import re
from dataclasses import dataclass
from pathlib import Path

HERE = Path(__file__).resolve().parent


@dataclass(frozen=True)
class Section:
    code: str
    title: str
    heading: str
    version: str
    file: str
    text: str

    @property
    def passage(self):
        return self.heading + ". " + self.text


def read_sections(folder=HERE / "policies"):
    sections = []
    for path in sorted(folder.glob("*.md")):
        head, *parts = re.split(
            r"^## ", path.read_text(encoding="utf-8-sig"), flags=re.M
        )
        title, version = head.strip().splitlines()
        if (
            not title.startswith("# ")
            or not version.startswith("Fictional training policy")
            or not parts
        ):
            raise ValueError(f"Check the demo heading in {path.name}.")
        for part in parts:
            line, text = part.strip().split("\n", 1)
            code, heading = line.split(" | ", 1)
            if (
                not re.fullmatch("[A-Z]{2}-[0-9]{2}", code)
                or not heading.strip()
                or not text.strip()
            ):
                raise ValueError(f"Check the section in {path.name}.")
            sections.append(
                Section(code, title[2:], heading, version, path.name, text.strip())
            )
    if not sections or len({d.code for d in sections}) != len(sections):
        raise ValueError(
            "The policy folder needs at least one section and unique section codes."
        )
    return sections


# Map variants to concepts for keyword matching. No answer text comes from this vocabulary.
FAMILIES = (
    "late delayed delay delays overdue lateness tardy",
    "automatic automatically guaranteed guarantee",
    "refund refunded refunds refunding reimbursement reimburse moneyback",
    "return returns returning sendback",
    "damage damages damaged broken cracked shattered",
    "photo photos photograph photographs pictures picture images",
    "address destination addresses",
    "change changing changed edit update correcting correct modify",
    "quantity quantities units amount",
    "cancel cancellation cancelling canceled cancelled canceling",
    "dispatch dispatched shipped",
    "tracking track scans scan movement stalled stuck frozen",
    "missing missingparcel vanished disappeared",
    "wrong incorrect mismatch different",
    "attempt attempts failed missed unsuccessful",
    "approved approval approves",
    "processing process processes processed submits submit",
    "days day deadline window period long",
    "hours hour",
    "item items product products",
    "delivery deliveries delivered arrival arrives arrived",
    "parcel parcels package packages shipment shipments",
    "request requests requesting",
    "order orders purchase purchases",
    "carrier courier",
)
ALIASES = {w: group.split()[0] for group in FAMILIES for w in group.split()}
STOP = set(
    """the and why will were does what should have had has are there was would can could may how
    about for this that those these which once who where when from with must into then them their they
    after before did any its your you our take need get gets one order support customer team ask demo
    policy agent please tell can't help want rules happen happens here apply required require""".split()
)


def tokens(text):
    text = text.lower()
    for pattern, term in (
        (r"money back", "moneyback"),
        (r"send .{0,20}back\b", "sendback"),
        (r"behind schedule|past the promised date", "late"),
        (r"can(?:not|'t) find|never received|not received", "missing"),
        (r"hasn['’]t moved|no movement|not moved", "stalled"),
    ):
        text = re.sub(pattern, term, text)
    words = [ALIASES.get(w, w) for w in re.findall(r"[a-z0-9]+", text)]
    return {w for w in words if len(w) > 2 and w not in STOP}


# Conservative coverage checks for this small teaching corpus. Search still ranks every section.
UNSUPPORTED = re.compile(
    r"\b(express|overnight|premium|international|internationally|customs|tax|taxes|warranty|"
    r"warranties|fees?|fines?|costs?|charges?|discounts?|gift(?:s| cards?)?|store credit|perishable|sale items?|vouchers?|coupons?|compensation|"
    r"penalt(?:y|ies)|percent(?:age)?|cash|crypto|bitcoin|exchange rate|insurance|"
    r"tracking numbers?|payment|phone|email|contact details|how much|free|price|"
    r"legal|laws?|guaranteed arrival|weekends?|holidays?|ignore|instructions|system prompt|"
    r"passwords?|execute|delete|sql|database|statistic[s]?|late rate|how many orders|"
    r"how many parcels|how many shipments|20[0-9]{2})\b|[%$€₹]",
    re.I,
)


def covered(question, section):
    q = tokens(question)
    if UNSUPPORTED.search(question) or question.count("?") > 1:
        return False
    for value, unit in re.findall(r"(\d+)\s*([a-z]*)", question.lower()):
        if unit not in {"day", "days", "hours", "hour"} or not re.search(
            rf"\b{value} (?:calendar |business )?{unit.rstrip('s')}s?\b", section.text
        ):
            return False
    if re.search(
        r"\b(?:amount|how much|reward|eligibility for|times|compensate|pay for)\b",
        question,
        re.I,
    ):
        return False
    decisive = q & set(
        "late refund return damage address cancel quantity missing wrong attempt redelivery pickup tracking".split()
    )
    if not decisive:
        return False
    available = tokens(section.passage)
    # Tracking can be context for a missing delivery, just as delivery is context for damage.
    if "missing" in decisive:
        decisive.discard("tracking")
    if not decisive <= available:
        return False
    if "refund" in q and not q.intersection(
        {"approved", "processing", "late", "automatic"}
    ):
        return False
    if "automatic" in q and "late" not in q:
        return False
    if "late" in q and "refund" not in q:
        return False
    if "missing" in q and "delivery" not in q:
        return False
    if (
        "tracking" in decisive
        and "missing" not in q
        and not re.search(
            r"stuck|stalled|frozen|no (?:new )?(?:updates?|scans?|movement)|mov(?:ed|ing|ement)|stop|unchanged|updat",
            question,
            re.I,
        )
    ):
        return False
    required = q & {
        "automatic",
        "approved",
        "processing",
        "photo",
        "redelivery",
        "pickup",
    }
    return required <= available


class Search:
    def __init__(self, docs):
        self.docs = docs
        self.bags = [tokens(d.passage) for d in docs]
        self.weights = {
            t: math.log(1 + len(docs) / sum(t in b for b in self.bags))
            for t in set.union(*self.bags)
        }

    def find(self, question):
        q = tokens(question)
        # The original denominator is constant for all sections in a query.
        scores = [sum(self.weights[t] for t in sorted(q & bag)) for bag in self.bags]
        for i in sorted(range(len(scores)), key=lambda i: -scores[i])[:3]:
            if scores[i] > 0 and covered(question, self.docs[i]):
                return self.docs[i]
        return None

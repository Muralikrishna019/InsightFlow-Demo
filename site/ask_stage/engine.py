"""Interpret a limited question, call one approved tool and compute the answer."""

import calendar
import re
import unicodedata
from fractions import Fraction
from typing import Literal
from urllib.parse import urlencode

from pydantic import BaseModel, ConfigDict, Field, model_validator

STATES = dict(
    zip(
        [
            "AC",
            "AL",
            "AP",
            "AM",
            "BA",
            "CE",
            "DF",
            "ES",
            "GO",
            "MA",
            "MT",
            "MS",
            "MG",
            "PA",
            "PB",
            "PR",
            "PE",
            "PI",
            "RJ",
            "RN",
            "RS",
            "RO",
            "RR",
            "SC",
            "SP",
            "SE",
            "TO",
        ],
        [
            "Acre",
            "Alagoas",
            "Amapá",
            "Amazonas",
            "Bahia",
            "Ceará",
            "Distrito Federal",
            "Espírito Santo",
            "Goiás",
            "Maranhão",
            "Mato Grosso",
            "Mato Grosso do Sul",
            "Minas Gerais",
            "Pará",
            "Paraíba",
            "Paraná",
            "Pernambuco",
            "Piauí",
            "Rio de Janeiro",
            "Rio Grande do Norte",
            "Rio Grande do Sul",
            "Rondônia",
            "Roraima",
            "Santa Catarina",
            "São Paulo",
            "Sergipe",
            "Tocantins",
        ],
    )
)
HELP = "Ask about historical purchases, eligible orders or late deliveries. Try “How many orders were late in August 2018?”"


class Clarify(ValueError):
    pass


class Row(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")
    purchases: int = Field(ge=0)
    eligible: int = Field(ge=0)
    late: int = Field(ge=0)
    late_pct: float | None
    state: str | None = Field(default=None, pattern="^[A-Z]{2}$")
    month: str | None = Field(default=None, pattern=r"^[0-9]{4}-(?:0[1-9]|1[012])$")
    source: str | None = None

    @model_validator(mode="after")
    def validate_counts(self):
        if self.late > self.eligible or self.eligible > self.purchases:
            raise ValueError("Inconsistent counts")
        pct = round(100 * self.late / self.eligible, 3) if self.eligible else None
        if self.late_pct != pct:
            raise ValueError("Inconsistent percentage")
        return self


class Intent(BaseModel):
    model_config = ConfigDict(extra="forbid")
    group: Literal["total", "state", "month", "unsupported"]
    metric: Literal["late", "rate", "purchases", "eligible", "on_time"]
    sort: Literal["high", "low", "none"]


def normalize(q):
    return "".join(
        c
        for c in unicodedata.normalize("NFKD", q.lower())
        if not unicodedata.combining(c)
    )


def parse_filters(raw):
    q = normalize(raw)
    if re.search(
        r"\b(why|reason|cause|refund\w*|polic\w*|revenue|cost\w*|price|freight|profit|cancel\w*|predict\w*|forecast\w*|tomorrow|today|yesterday|last|next|week\w*|daily|quarter\w*|seller\w*|customer\w*|product\w*|cit(?:y|ies)|sql|delete|update|drop|before|after|since|between|until|excluding|except|without|average delivery|hours?|days?|yoy|growth|median|shipping time|latest|recent|this year|this month|by delivery date|delivered in|arrived in)\b",
        q,
    ):
        raise Clarify(
            "I can report historical delivery outcomes by purchase month and destination state. "
            + HELP
        )
    if re.search(r"\b(?:state|for|in|from)\s+[A-Z]{2}\b", raw):
        for code in re.findall(r"\b(?:state|for|in|from)\s+([A-Z]{2})\b", raw):
            if code not in STATES:
                raise Clarify(
                    "Please use a Brazilian state name or a valid two-letter state code."
                )
    # Strip names in descending length to avoid reading Mato Grosso do Sul as Mato Grosso.
    states = []
    for code, name in sorted(STATES.items(), key=lambda t: -len(t[1])):
        pat = r"\b" + normalize(name) + r"\b"
        if re.search(pat, q):
            states.append(code)
            q = re.sub(pat, " location ", q)
    for code in STATES:
        if code in ("AM", "TO") and not re.search(
            r"(?i:\b(?:in|for|state|to)\s+)" + code + r"\b", raw
        ):
            continue
        if re.search(r"\b" + code.lower() + r"\b", q):
            states.append(code)
            q = re.sub(r"\b" + code.lower() + r"\b", " location ", q)
    if len(set(states)) > 1:
        raise Clarify(
            "Use one state at a time, or ask for a ranking across all states."
        )
    state = states[0] if states else None
    dates = re.findall(r"\b(\d{4})-(\d{1,2})\b", q)
    years = re.findall(r"\b\d{4}\b", q)
    names = [
        i
        for i in range(1, 13)
        if re.search(
            r"\b(?:"
            + calendar.month_name[i].lower()
            + "|"
            + calendar.month_abbr[i].lower()
            + ("|sept" if i == 9 else "")
            + r")\b",
            q,
        )
    ]
    if (
        len(years) > 1
        or len(dates) + len(names) > 1
        or re.search(r"\d{4}-\d{1,2}-|\d/\d", q)
    ):
        raise Clarify("Use one purchase month such as August 2018, or one year.")
    if re.search(
        r"\b(?:except|excluding|exclude|outside|only if|at least|no less|more than|under|versus|vs|excluding|excluding all)\b",
        q,
    ):
        raise Clarify(
            "Use one state or month. For rate rankings, set the minimum eligible count in the selector."
        )
    if names and not years:
        raise Clarify(
            "Which purchase year? Include the month and year together, for example August 2018."
        )
    month = None
    year = years[0] if years else None
    if dates or names:
        n = int(dates[0][1]) if dates else names[0]
        if not 1 <= n <= 12:
            raise Clarify("Use a month from 01 through 12.")
        month = f"{year}-{n:02}"
    top = re.search(r"\b(?:top|bottom)\s+(\d+)\b", q)
    count = int(top[1]) if top else None
    if count is not None and not 1 <= count <= 50:
        raise Clarify("Choose a ranking size from 1 to 50.")
    residual = re.sub(r"\b(?:\d{4}(?:-\d{1,2})?|(?:top|bottom)\s+\d+)\b", " period ", q)
    if re.search(r"\d", residual):
        raise Clarify(
            "Use only a year, a purchase month or a top-N ranking as numeric filters."
        )
    for word in re.findall(r"\b(?:in|for|from|during|to)\s+([a-z]+)", residual):
        if word not in {
            "location",
            "period",
            "the",
            "all",
            "each",
            "every",
            "brazil",
            "total",
            "state",
            "states",
            "our",
            "this",
            "a",
            "late",
            "delayed",
            "orders",
            "eligible",
            "purchases",
            "delivery",
            "on",
            "month",
            "months",
            "which",
            "what",
        } and word not in [
            x.lower() for x in (*calendar.month_name, *calendar.month_abbr, "sept")
        ]:
            raise Clarify(
                "I could not identify that filter. Use a Brazilian state such as SP or a purchase month such as 2018-08."
            )
    return q, state, month, year, count


def rules(q):
    rate = bool(
        re.search(
            r"\b(rates?|percent\w*|share|proportion|fraction|ratio|worst|best)\b|%", q
        )
    )
    late = bool(re.search(r"\b(late\w*|delay\w*|overdue)\b", q))
    on = bool(re.search(r"\bon[ -]time\b", q))
    if rate and not late and not re.search(r"\b(deliveries|delivery)\b", q):
        raise Clarify("Please specify the late delivery rate.")
    if not (
        late
        or on
        or re.search(
            r"\b(orders?|purchases?|deliveries|delivery|summary|overview|eligible|volume)\b",
            q,
        )
    ):
        raise Clarify(HELP)
    if on and (rate or late):
        raise Clarify("Ask for the on-time count or the late rate separately.")
    metric = (
        "on_time"
        if on
        else "rate"
        if rate
        else "late"
        if late
        else "eligible"
        if "eligible" in q
        else "purchases"
    )
    high = bool(re.search(r"\b(top|highest|most|largest|worst|maximum|greatest)\b", q))
    low = bool(re.search(r"\b(bottom|lowest|least|fewest|smallest|best|minimum)\b", q))
    if high and low:
        raise Clarify("Ask for one ranking direction at a time.")
    s = bool(
        re.search(
            r"\b(states|by state|per state|each state|which state|what state|state-wise|statewise|every state)\b",
            q,
        )
    )
    m = bool(
        re.search(
            r"\b(months|by month|per month|each month|which month|what month|monthly|trend|month-wise|every month)\b",
            q,
        )
    )
    if s and m or ((high or low) and not (s or m)):
        raise Clarify("Choose one grouping for the ranking, either states or months.")
    return Intent(
        group="state" if s else "month" if m else "total",
        metric=metric,
        sort="high" if high else "low" if low else "none",
    )


def fact(label, rows):
    purchases, eligible, late = [
        sum(getattr(r, k) for r in rows) for k in ("purchases", "eligible", "late")
    ]
    return {
        "label": label,
        "purchases": purchases,
        "eligible": eligible,
        "late": late,
        "on_time": eligible - late,
        "rate": round(100 * late / eligible, 3) if eligible else None,
    }


def answer(question, *, fetch, minimum=1):
    q, state, month, year, count = parse_filters(question)
    plan = rules(q)
    group, metric, sort = plan.group, plan.metric, plan.sort
    if group == "unsupported":
        raise Clarify(HELP)
    if group == "total" and sort != "none" or (count and sort == "none"):
        raise Clarify("Ask for a ranking by state or month.")
    if group == "state" and state or group == "month" and month:
        raise Clarify("Use a single filter or a breakdown across that dimension.")
    if group == "state" and year and not month:
        raise Clarify(
            "State comparisons support one purchase month or the whole archive. Specify a month with the year."
        )
    if group == "state" or (state and not year and group == "total"):
        key = "state"
        params = {"month": month} if month else {}
        path = "/analytics/states"
    elif year or group == "month":
        key = "month"
        params = {"state": state} if state else {}
        path = "/analytics/monthly"
    else:
        key = None
        params = {}
        path = "/analytics/summary"
    if params:
        path += "?" + urlencode(params)
    rows = fetch(path)
    if key == "state" and state:
        rows = [r for r in rows if r.state == state]
    if key == "month" and year:
        rows = [
            r
            for r in rows
            if r.month.startswith(year + "-") and (not month or r.month == month)
        ]
    scope = " · ".join(
        x
        for x in [
            STATES.get(state, "All destinations"),
            month or year or "Full archive",
        ]
        if x
    )
    result = {
        "source": path,
        "scope": scope,
        "metric": metric,
        "group": group,
        "router": "Rules",
        "warnings": [],
        "rows": [],
        "status": "ok",
    }
    if not rows:
        return dict(
            result, status="empty", answer=f"No matching purchases for {scope}."
        )
    if group == "total":
        facts = [fact(scope, rows)]
    else:
        facts = [fact(getattr(row, key), [row]) for row in rows]
    if sort != "none":
        threshold = (
            minimum if metric == "rate" else 1 if metric in ("late", "on_time") else 0
        )
        filtered = [f for f in facts if f["eligible"] >= threshold]
        if len(filtered) < len(facts):
            result["warnings"].append(
                f"Excluded {len(facts) - len(filtered)} groups with fewer than {threshold:,} eligible orders."
            )
        if not filtered:
            return dict(
                result, status="empty", answer="No group met the eligibility threshold."
            )

        def measure(f):
            return Fraction(f["late"], f["eligible"]) if metric == "rate" else f[metric]

        filtered.sort(key=measure, reverse=sort == "high")
        n = min(count or (5 if re.search(r"\b(top|bottom)\b", q) else 1), len(filtered))
        while n < len(filtered) and measure(filtered[n]) == measure(filtered[n - 1]):
            n += 1
        facts = filtered[:n]
    result["rows"] = facts
    if any(0 < f["eligible"] < 30 for f in facts):
        result["warnings"].append(
            "At least one group has fewer than 30 eligible orders. A few outcomes can change its rate substantially."
        )
    if any(f["eligible"] == 0 for f in facts):
        result["warnings"].append(
            "No eligible outcomes means the late rate is unavailable."
        )
    if year and not month and key == "month" and len(rows) < 12:
        result["warnings"].append(
            f"Only {len(rows)} purchase months appear for {year}. Missing months are not counted as zero."
        )
    f = facts[0]
    pct = f"{f['rate']:.3f}%" if f["eligible"] else "unavailable"
    if sort != "none":
        direction = "highest" if sort == "high" else "lowest"
        label = {
            "late": "late count",
            "rate": "late rate",
            "eligible": "eligible order count",
            "purchases": "purchase count",
            "on_time": "on-time count",
        }[metric]
        value = pct if metric == "rate" else f"{f[metric]:,}"
        tied = [x["label"] for x in facts if measure(x) == measure(f)]
        names = ", ".join(tied[:4]) + (
            f" and {len(tied) - 4} more" if len(tied) > 4 else ""
        )
        text = f"{names} {'share' if len(tied) > 1 else 'has'} the {direction} {label} ({value})."
        if metric == "rate":
            text += f" For {f['label']}, {f['late']:,} of {f['eligible']:,} eligible orders were late."
    elif group != "total":
        total = fact(scope, rows)
        text = f"Across {len(facts)} {'states' if group == 'state' else 'months'}, {total['eligible']:,} orders were eligible out of {total['purchases']:,} purchases."
        if total["eligible"]:
            text += f" {total['late']:,} were late ({total['rate']:.3f}%)."
    elif not f["eligible"]:
        text = f"Of {f['purchases']:,} purchases, none had an eligible outcome. The late rate is unavailable."
    else:
        text = f"{f['late']:,} of {f['eligible']:,} eligible orders were late ({pct})."
        if metric == "on_time":
            text = f"{f['on_time']:,} of {f['eligible']:,} eligible orders arrived on time."
        elif metric in ("purchases", "eligible"):
            text = f"There were {f['purchases']:,} purchases. " + text
    return dict(result, answer=text)

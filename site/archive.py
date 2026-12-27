"""A compact snapshot. Only month, state and three counts can enter the archive."""

import json
import math
import re
from collections import defaultdict
from pathlib import Path

from ask_stage.engine import STATES, Row

HERE = Path(__file__).resolve().parent
FILE = HERE / "snapshot.json"
TOTALS = (99441, 96470, 6534)
KEYS = ("purchases", "eligible", "late")


def require(ok, message):
    if not ok:
        raise ValueError(message)


def metric(counts):
    p, e, d = counts
    return dict(
        purchases=p, eligible=e, late=d, late_pct=round(100 * d / e, 3) if e else None
    )


def queue_from(sample, result):
    refs = {row["reference"] for row in sample["orders"]}
    n = len(refs)
    order = [r["reference"] for r in result["queue"]]
    slots = math.ceil(n / 10)
    require(
        0 < n == len(sample["orders"]) == len(order) == result["orders"] <= 5000
        and set(order) == refs
        and result["slots"] == slots
        and result["purchased"] == sample["purchased"]
        and all(
            r["rank"] == i and r["decision"] == ("review" if i <= slots else "skip")
            for i, r in enumerate(result["queue"], 1)
        ),
        "The local demo ranking did not pass validation.",
    )
    return order


class Archive:
    def __init__(self, payload):
        require(
            set(payload) == {"groups", "ranking", "version"}
            and payload["version"] == 19,
            "Unexpected snapshot format.",
        )
        groups = payload["groups"]
        require(len(groups) == 565, "Expected 565 groups in the Stage 18 snapshot.")
        agg = defaultdict(lambda: defaultdict(lambda: [0, 0, 0]))
        seen = set()
        for m, s, p, e, d in groups:
            require(
                s in STATES
                and re.fullmatch(r"201[678]-(?:0[1-9]|1[0-2])", m)
                and (m, s) not in seen
                and all(type(n) is int for n in (p, e, d))
                and 0 <= d <= e <= p
                and p > 0,
                "Invalid or duplicate group.",
            )
            seen.add((m, s))
            for key, name in (
                (("month", s), m),
                (("month", ""), m),
                (("state", m), s),
                (("state", ""), s),
            ):
                vals = agg[key][name]
                for i, n in enumerate((p, e, d)):
                    vals[i] += n
        require(
            len(agg["month", ""]) == 25 and set(agg["state", ""]) == set(STATES),
            "Missing states or months.",
        )
        totals = tuple(map(sum, zip(*agg["state", ""].values())))
        require(totals == TOTALS, "Unexpected archive totals.")
        self.summary = {"source": "Stage 18 PostgreSQL snapshot", **metric(totals)}
        self.rows = {
            (kind, scope): [
                {kind: k, **metric(values)} for k, values in sorted(series.items())
            ]
            for (kind, scope), series in agg.items()
        }
        self.paths = {"/analytics/summary": [Row.model_validate(self.summary)]}
        for (kind, scope), rows in self.rows.items():
            base, param = (
                ("monthly", "state") if kind == "month" else ("states", "month")
            )
            path = "/analytics/" + base + ("?" + param + "=" + scope if scope else "")
            self.paths[path] = [Row.model_validate(row) for row in rows]
        order = payload["ranking"]
        require(
            isinstance(order, list)
            and 0 < len(order) <= 5000
            and len(order) == len(set(order))
            and all(re.fullmatch(r"DEMO-[0-9]{1,8}", ref) for ref in order),
            "Expected invented DEMO references.",
        )
        self.queue = {
            "mode": "Saved sample ranking",
            "orders": len(order),
            "slots": math.ceil(len(order) / 10),
            "ranked_references": order,
        }

    def facts(self, path):
        return self.paths.get(path, [])

    @classmethod
    def read(cls):
        return cls(json.loads(FILE.read_text(encoding="utf-8")))

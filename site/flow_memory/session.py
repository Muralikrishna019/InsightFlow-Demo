"""In-process per-page context. Store selections, never a user's messages or model replies."""

import secrets
import threading
import time
from contextlib import contextmanager
from dataclasses import dataclass, field

from flow_agent.graph import ask

from .context import Memory, remember, resolve

TTL = 30 * 60


def history(result):
    return next(
        (p for p in result["parts"] if p["kind"] == "history" and p["status"] == "ok"),
        None,
    )


def compare(previous, current):
    a, b = history(previous), history(current)
    if not a or not b or len(a["rows"]) != 1 or len(b["rows"]) != 1:
        return None
    x, y = a["rows"][0], b["rows"][0]
    if not x["eligible"] or not y["eligible"]:
        return None
    delta = round(100 * (y["late"] / y["eligible"] - x["late"] / x["eligible"]), 3)
    return {
        "baseline": x,
        "target": y,
        "change_pp": delta if delta else 0.0,
        "change_late": y["late"] - x["late"],
        "baseline_source": a["source"],
        "target_source": b["source"],
        "warnings": a.get("warnings", []),
        "baseline_query": a["query"],
        "baseline_check": a["check"],
        "baseline_ms": a["ms"],
    }


@dataclass
class Conversation:
    memory: Memory = field(default_factory=Memory)
    revision: int = 0

    def send(self, graph, question, draft=False):
        plan = resolve(question, self.memory)
        if plan.clarify:
            result = {
                "status": "clarify",
                "parts": [],
                "answer": plan.clarify,
                "route": [],
            }
        else:
            result = ask(graph, plan.query, draft)
            if plan.compare:
                # Pull both months again. Never subtract rounded percentages or reuse stale counts.
                previous = ask(graph, self.memory.scope.query(), False)
                delta = compare(previous, result)
                if not delta:
                    result = {
                        "status": "clarify",
                        "parts": [],
                        "route": [],
                        "answer": "I need eligible orders in both months and two working source checks to compare rates. The previous filters are unchanged.",
                    }
                else:
                    result["comparison"] = delta
                    result["answer"] += (
                        f" Compared with {delta['baseline']['label']}, the change was "
                        f"{delta['change_late']:+,} late orders and {delta['change_pp']:+.3f} percentage points."
                    )
            self.memory = remember(result, self.memory, plan.follow)
        self.revision += 1
        return dict(
            result,
            question=question,
            resolved=plan.query or None,
            follow_up=plan.follow,
            memory=self.memory.public(),
            revision=self.revision,
        )


class Expired(Exception):
    pass


class Busy(Exception):
    pass


@dataclass
class Slot:
    touched: float
    chat: Conversation = field(default_factory=Conversation)
    busy: bool = False


class Sessions:
    def __init__(self, ttl=TTL, capacity=64, clock=time.monotonic):
        self.ttl, self.capacity, self.clock = ttl, capacity, clock
        self.slots = {}
        self.lock = threading.Lock()

    def prune(self):
        now = self.clock()
        for key, item in list(self.slots.items()):
            if not item.busy and now - item.touched >= self.ttl:
                del self.slots[key]

    def new(self):
        with self.lock:
            self.prune()
            if len(self.slots) >= self.capacity:
                idle = [k for k, v in self.slots.items() if not v.busy]
                if not idle:
                    raise Busy
                del self.slots[min(idle, key=lambda k: self.slots[k].touched)]
            key = secrets.token_urlsafe(32)
            self.slots[key] = Slot(self.clock())
            return key

    def clear(self, key):
        with self.lock:
            if key in self.slots and self.slots[key].busy:
                raise Busy
            self.slots.pop(key, None)

    @contextmanager
    def open(self, key, revision):
        with self.lock:
            self.prune()
            item = self.slots.get(key)
            if not item:
                raise Expired
            if item.busy or item.chat.revision != revision:
                raise Busy
            item.busy = True
        try:
            yield item.chat
        finally:
            with self.lock:
                item.touched = self.clock()
                item.busy = False

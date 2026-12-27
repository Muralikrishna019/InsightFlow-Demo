"""LangGraph tools with in-process data access and portable source links."""

import time
from dataclasses import asdict

import router_v2

from ask_stage import engine
from policy_rag import core


class Tools:
    def __init__(self, archive):
        self.archive = archive
        sections = core.read_sections()
        if len(sections) != 11:
            raise ValueError("Expected all 11 handbook sections.")
        self.search = core.Search(sections)
        self.docs = {d.code: asdict(d) for d in sections}

    def history(self, q):
        try:
            result = router_v2.ask(q, fetch=self.archive.facts)
        except engine.Clarify as error:
            return dict(status="clarify", text=str(error))
        path = result["source"]
        return dict(
            status=result["status"],
            text=result["answer"],
            scope=result["scope"],
            rows=result["rows"],
            warnings=result["warnings"],
            source="/api" + path,
            label="Snapshot · " + path,
            check="Calculated from the archived counts",
        )

    def policy(self, q):
        section = self.search.find(q)
        if not section or self.docs.get(section.code) != asdict(section):
            return dict(
                status="abstain",
                text="The fictional handbook has no verified passage for this question.",
            )
        return dict(
            status="ok",
            text=section.text,
            code=section.code,
            mode="keyword",
            scope=section.title + " · " + section.version,
            source="/api/policies/" + section.code,
            label=section.code + " · " + section.heading,
            check="Exact handbook passage",
        )

    def queue(self, q):
        batch = self.archive.queue
        refs = batch["ranked_references"][: batch["slots"]]
        return dict(
            status="ok",
            text=f"Review {len(refs)} of {batch['orders']} sample orders in this order — "
            + ", ".join(refs)
            + ".",
            scope="Invented orders · Saved model output",
            source="/api/sample-ranking",
            label="View the saved ranking",
            check="Top 10% rounded up",
            warnings=[
                "This demo replays the exported review order. It does not run a new prediction."
            ],
        )

    def run(self, kind, q, draft=False):
        t = time.perf_counter()
        try:
            part = {
                "history": self.history,
                "policy": self.policy,
                "queue": self.queue,
            }[kind](q)
        except (KeyError, ValueError, TypeError, IndexError):
            part = dict(
                status="unverified",
                text="The source check failed. Try another question.",
            )
        return dict(
            part, kind=kind, query=q, ms=round((time.perf_counter() - t) * 1000)
        )

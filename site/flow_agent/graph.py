"""Deterministic planning, parallel tool calls, then one synthesis step."""

import os
from typing import TypedDict

# Keep the demo local even on a development machine with tracing enabled elsewhere.
for key in ("LANGSMITH_TRACING", "LANGCHAIN_TRACING_V2", "LANGCHAIN_TRACING"):
    os.environ[key] = "false"

from langgraph.graph import END, START, StateGraph

from .planner import plan


class State(TypedDict, total=False):
    question: str
    draft: bool
    jobs: dict
    message: str
    history: dict
    policy: dict
    queue: dict
    result: dict


def route(state):
    jobs, message = plan(state["question"])
    return {"jobs": jobs, "message": message}


def dispatch(state):
    return list(state["jobs"]) or ["compose"]


def compose(state):
    parts = [state[k] for k in ("history", "policy", "queue") if k in state["jobs"]]
    ok = [p for p in parts if p["status"] == "ok"]
    if not parts:
        status, text = "clarify", state["message"]
    elif not ok:
        status = (
            "unavailable"
            if any(p["status"] in ("unavailable", "unverified") for p in parts)
            else "abstain"
        )
        text = " ".join(p["text"] for p in parts)
    else:
        status = "ok" if len(ok) == len(parts) else "partial"
        text = " ".join(
            (
                "The fictional handbook says “" + p["text"] + "”"
                if p["kind"] == "policy"
                else p["text"]
            )
            for p in ok
        )
    return {
        "result": dict(
            status=status,
            question=state["question"],
            answer=text,
            parts=parts,
            route=[p["kind"] for p in parts],
        )
    }


def build(client):
    graph = StateGraph(State)
    graph.add_node("plan", route)
    graph.add_node("compose", compose)
    graph.add_edge(START, "plan")
    paths = {"compose": "compose"}
    for kind in ("history", "policy", "queue"):

        def execute(state, name=kind):
            return {
                name: client.run(name, state["jobs"][name], state.get("draft", False))
            }

        node = "fetch_" + kind
        paths[kind] = node
        graph.add_node(node, execute)
        graph.add_edge(node, "compose")
    graph.add_conditional_edges("plan", dispatch, paths)
    graph.add_edge("compose", END)
    return graph.compile()


def ask(graph, question, draft=False):
    return graph.invoke({"question": question, "draft": draft})["result"]

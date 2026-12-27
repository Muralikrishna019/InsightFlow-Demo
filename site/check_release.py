"""Development checks for the Stage 19 runtime over its HTTP interface."""

import re


def verify(client):
    checks = []

    def passed(ok, name):
        if not ok:
            raise ValueError("Failed check: " + name)
        checks.append(name)
        print("PASS", name, flush=True)

    def get(path):
        return client.get("/api/" + path).raise_for_status().json()

    html = client.get("/").raise_for_status().text
    js = re.search('src="(/assets/[^"]+\\.js)"', html)
    passed(
        js and "127.0.0.1:" not in client.get(js[1]).raise_for_status().text,
        "React bundle and relative links",
    )
    h = get("health")
    passed(
        h["stage"] == 19 and h["policy"] == "keyword" and h["drafts"] is False,
        "Independent demo API",
    )
    summary = get("analytics/summary")
    keys = ("purchases", "eligible", "late")
    passed(
        tuple(summary[k] for k in keys) == (99441, 96470, 6534)
        and summary["late_pct"] == 6.773,
        "Archive totals",
    )
    for path, key, n in [("monthly", "month", 25), ("states", "state", 27)]:
        rows = get("analytics/" + path)
        passed(
            len(rows) == len({r[key] for r in rows}) == n
            and all(sum(r[k] for r in rows) == summary[k] for k in keys)
            and all(
                r["late_pct"]
                == (
                    round(100 * r["late"] / r["eligible"], 3) if r["eligible"] else None
                )
                for r in rows
            ),
            key + " totals and rates",
        )
    for state, expected in [("MG", (879, 856, 175)), ("GO", (146, 141, 28))]:
        march = [
            tuple(x[k] for k in keys)
            for x in get("analytics/monthly?state=" + state)
            if x["month"] == "2018-03"
        ]
        passed(march == [expected], state + " filter")
    docs = get("policies")
    passed(
        len(docs) == 11 and "14 calendar days" in get("policies/RT-01")["text"],
        "Handbook and RT-01",
    )
    tokens = []

    def new():
        token = client.post("/api/session").raise_for_status().json()["session"]
        tokens.append(token)
        return {"X-Conversation": token}

    headers = new()
    rev = 0

    def post(q, revision, head=headers, draft=False):
        return client.post(
            "/api/ask",
            headers=head,
            json={"revision": revision, "question": q, "draft": draft},
        )

    def ask(q):
        nonlocal rev
        data = post(q, rev).raise_for_status().json()
        rev += 1
        if data.get("revision") != rev:
            raise ValueError("Revision did not advance")
        return data

    try:
        rank = ask("Which state had the highest late rate?")
        passed(
            rank["memory"]["scope"]["state"] == "AL"
            and ask("How many were on time?")["parts"][0]["rows"][0]["on_time"] == 312,
            "Alagoas follow-up",
        )
        passed(
            post("How many were on time?", 0, new()).raise_for_status().json()["status"]
            == "clarify",
            "Separate conversations",
        )
        both = ask(
            "How many orders were late in August 2018, and should those customers automatically receive a refund?"
        )
        hist, pol = both["parts"]
        passed(
            hist["rows"][0]["late"] == 393
            and pol["code"] == "DL-01"
            and pol["text"] == get("policies/DL-01")["text"]
            and pol["source"] == "/api/policies/DL-01",
            "Combined analytics and policy",
        )
        delta = ask("Compare with July")["comparison"]
        passed(
            (delta["change_late"], delta["change_pp"]) == (-185, -2.809),
            "Month comparison",
        )
        passed(
            ask("Does the policy cover express shipping?")["status"] == "abstain",
            "Unsupported policy",
        )
        result = ask("Rank the sample orders for review.")
        passed(
            result["route"] == ["queue"]
            and result["status"] == "ok"
            and get("sample-ranking")["ranked_references"][0] in result["answer"],
            "Saved sample ranking",
        )
        passed(
            post("What about July?", 0).status_code == 409
            and post("What about July?", rev, draft=True).status_code == 422,
            "Stale revision and disabled drafts",
        )
        client.delete("/api/session", headers=headers).raise_for_status()
        passed(post("What about July?", rev).status_code == 410, "Session deletion")
    finally:
        for token in tokens:
            client.delete("/api/session", headers={"X-Conversation": token})
    print(f"Stage 19 checks: {len(checks)}/16")


def check_local():
    from fastapi.testclient import TestClient
    from server import create

    with TestClient(create()) as client:
        verify(client)
        for path in (
            "/snapshot.json",
            "/api/snapshot.json",
            "/server.py",
            "/.env",
            "/.git/config",
        ):
            if client.get(path).status_code != 404:
                raise ValueError("A private path is being served.")
        if (
            client.post(
                "/api/session", headers={"sec-fetch-site": "cross-site"}
            ).status_code
            != 403
        ):
            raise ValueError("Unexpected cross-site behavior.")
        if (
            client.post(
                "/api/ask", content=b"{}", headers={"Content-Type": "text/plain"}
            ).status_code
            != 415
        ):
            raise ValueError("Content check failed.")
        print("PASS static file boundary and request checks")


if __name__ == "__main__":
    check_local()

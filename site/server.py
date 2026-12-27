"""One process and one port for the public, read-only portfolio demo."""

from collections import deque
from time import monotonic

from archive import HERE, Archive
from fastapi import FastAPI, Header, HTTPException, Query, Request, Response
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from ops import Tools
from pydantic import BaseModel, ConfigDict, Field

from flow_agent.graph import build
from flow_memory.session import Busy, Expired, Sessions


class Turn(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    question: str = Field(min_length=2, max_length=700)
    revision: int = Field(ge=0, strict=True)
    draft: bool = Field(default=False, strict=True)


class Budget:
    """In-process ceilings on chat requests. Single event loop and worker."""

    def __init__(self):
        self.recent = deque()

    def allow(self, ip):
        now = monotonic()
        while self.recent and now - self.recent[0][0] >= 60:
            self.recent.popleft()
        if len(self.recent) >= 180 or sum(addr == ip for _, addr in self.recent) >= 45:
            return False
        self.recent.append((now, ip))
        return True


def create():
    archive = Archive.read()
    tools = Tools(archive)
    graph = build(tools)
    sessions = Sessions()
    budget = Budget()
    app = FastAPI(
        title="InsightFlow AI · Read-only demo",
        version="19.0",
        docs_url=None,
        redoc_url=None,
        openapi_url="/api/openapi.json",
    )

    @app.middleware("http")
    async def limits(request: Request, call_next):
        if request.method in ("POST", "DELETE"):
            peer = request.client.host if request.client else "unknown"
            if not budget.allow(peer):
                return JSONResponse(
                    {"detail": "Please wait one minute before trying again."},
                    429,
                    headers={"Retry-After": "60"},
                )
            if request.headers.get("sec-fetch-site") == "cross-site":
                return Response(status_code=403)
            if request.url.path.rstrip("/") == "/api/ask":
                if (
                    request.headers.get("content-type", "")
                    .split(";")[0]
                    .strip()
                    .lower()
                    != "application/json"
                ):
                    return Response(status_code=415)
                length = request.headers.get("content-length", "")
                if not (
                    length.isascii()
                    and length.isdigit()
                    and len(length) <= 6
                    and int(length) <= 16384
                ):
                    return Response(status_code=413)
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; base-uri 'none'; object-src 'none'; frame-ancestors 'none'; style-src 'self' 'unsafe-inline'; img-src 'self' data:"
        )
        if request.url.path.startswith("/api/"):
            response.headers["Cache-Control"] = "no-store"
        return response

    @app.exception_handler(Expired)
    async def expired(request, exc):
        return JSONResponse(
            {"detail": "This chat expired. Ask a full question to start again."}, 410
        )

    @app.exception_handler(Busy)
    async def busy(request, exc):
        return JSONResponse(
            {"detail": "This chat is busy or out of sync. Start a new chat."}, 409
        )

    @app.get("/api/health")
    def health():
        return dict(
            status="ok",
            stage=19,
            analytics="snapshot",
            policy="keyword",
            drafts=False,
            queue="saved",
            memory="in process",
            idle_seconds=sessions.ttl,
        )

    @app.get("/api/analytics/summary")
    def summary():
        return archive.summary

    @app.get("/api/analytics/monthly")
    def monthly(state: str = Query(default="", pattern="^(?:[A-Z]{2})?$")):
        return archive.rows.get(("month", state), [])

    @app.get("/api/analytics/states")
    def states(
        month: str = Query(default="", pattern="^(?:[0-9]{4}-(0[1-9]|1[0-2]))?$"),
    ):
        return archive.rows.get(("state", month), [])

    @app.get("/api/policies")
    def policies():
        return list(tools.docs.values())

    @app.get("/api/policies/{code}")
    def policy(code: str):
        if code not in tools.docs:
            raise HTTPException(404, "No such handbook section.")
        return tools.docs[code]

    @app.get("/api/sample-ranking")
    def queue():
        return archive.queue

    @app.post("/api/session")
    def new():
        return {"session": sessions.new(), "revision": 0, "idle_seconds": sessions.ttl}

    @app.delete("/api/session", status_code=204)
    def clear(x_conversation: str = Header(max_length=64)):
        sessions.clear(x_conversation)
        return Response(status_code=204)

    @app.post("/api/ask")
    def ask(payload: Turn, x_conversation: str = Header(max_length=64)):
        if payload.draft:
            raise HTTPException(422, "This demo serves exact passages only.")
        with sessions.open(x_conversation, payload.revision) as chat:
            return chat.send(graph, payload.question, False)

    app.mount("/", StaticFiles(directory=HERE / "dist", html=True), name="site")
    return app

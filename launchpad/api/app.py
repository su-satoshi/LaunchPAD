"""
FastAPI app. No login: it only answers the dashboard on this Mac. The request guard
(ported from v1) blocks the two ways a web page you visit could still reach it:
DNS rebinding (Host check) and cross-site form/fetch POSTs (Origin / Sec-Fetch-Site).
"""
from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from launchpad import __version__
from launchpad.ai import AIBudgetExceeded, AIUnavailable
from launchpad.config import get_settings

logger = logging.getLogger(__name__)


class LocalRequestGuard:
    UNSAFE = {"POST", "PUT", "PATCH", "DELETE"}

    def __init__(self, app, allowed_origins: list[str], allowed_hosts: set[str]):
        self.app = app
        self.allowed_origins = set(allowed_origins)
        self.allowed_hosts = allowed_hosts

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        headers = {k.decode("latin-1").lower(): v.decode("latin-1") for k, v in scope["headers"]}
        host = headers.get("host", "")
        host = host[1:host.index("]")] if host.startswith("[") else host.rsplit(":", 1)[0]
        reason = None
        if host.lower() not in self.allowed_hosts:
            reason = "Host not allowed"
        elif scope["method"] in self.UNSAFE:
            origin = headers.get("origin")
            if origin and origin not in self.allowed_origins:
                reason = "Cross-origin request blocked"
            elif headers.get("sec-fetch-site") == "cross-site":
                reason = "Cross-site request blocked"
        if reason:
            logger.warning(f"Blocked {scope['method']} {scope['path']}: {reason}")
            await send({"type": "http.response.start", "status": 403,
                        "headers": [(b"content-type", b"application/json")]})
            await send({"type": "http.response.body", "body": b'{"detail":"%s"}' % reason.encode()})
            return
        await self.app(scope, receive, send)


@asynccontextmanager
async def lifespan(app: FastAPI):
    from launchpad import scheduler
    from launchpad.db import SessionLocal, init_db
    from launchpad.discovery.directories import seed_directories
    s = get_settings()
    s.ensure_dirs()
    init_db()
    db = SessionLocal()
    try:
        seed_directories(db)
    finally:
        db.close()
    scheduler.start()
    yield
    scheduler.stop()


def create_app() -> FastAPI:
    s = get_settings()
    app = FastAPI(title="LaunchPAD", version=__version__, lifespan=lifespan)
    app.add_middleware(CORSMiddleware, allow_origins=s.origins, allow_credentials=False,
                       allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"], allow_headers=["Content-Type"])
    app.add_middleware(LocalRequestGuard, allowed_origins=s.origins, allowed_hosts=s.hosts)

    @app.exception_handler(AIBudgetExceeded)
    async def _budget(_: Request, exc: AIBudgetExceeded):
        return JSONResponse(status_code=429, content={"detail": str(exc)})

    @app.exception_handler(AIUnavailable)
    async def _ai(_: Request, exc: AIUnavailable):
        return JSONResponse(status_code=503, content={"detail": str(exc)})

    from launchpad.api import routes_coach, routes_core, routes_runner, routes_settings
    for r in (routes_core.router, routes_runner.router, routes_coach.router, routes_settings.router):
        app.include_router(r, prefix="/api")
    return app


app = create_app()

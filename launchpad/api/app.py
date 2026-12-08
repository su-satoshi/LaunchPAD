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


def _host_only(raw: str) -> str:
    raw = raw.split(",")[0].strip()
    if raw.startswith("[") and "]" in raw:
        return raw[1:raw.index("]")].lower()
    return raw.rsplit(":", 1)[0].lower() if raw.count(":") == 1 else raw.lower()


class LocalRequestGuard:
    """Blocks requests a web page on another site could make to this Mac:
      - DNS rebinding: Host (and the original Host the website's proxy forwards) must be this machine
      - cross-site writes: Origin must be the dashboard, Sec-Fetch-Site must not be cross-site, and every
        write must carry the X-LaunchPAD header (a page on another site can't add it without CORS approval,
        which this API never gives)."""
    UNSAFE = {"POST", "PUT", "PATCH", "DELETE"}
    HEADER = "x-launchpad"

    def __init__(self, app, allowed_origins: list[str], allowed_hosts: set[str]):
        self.app = app
        self.allowed_origins = set(allowed_origins)
        self.allowed_hosts = allowed_hosts

    def check(self, method: str, headers: dict[str, str]) -> str | None:
        if _host_only(headers.get("host", "")) not in self.allowed_hosts:
            return "Host not allowed"
        fwd = headers.get("x-forwarded-host")
        if fwd and _host_only(fwd) not in self.allowed_hosts:
            return "Host not allowed"
        if method in self.UNSAFE:
            origin = headers.get("origin")
            if origin and origin not in self.allowed_origins:
                return "Cross-origin request blocked"
            if headers.get("sec-fetch-site") == "cross-site":
                return "Cross-site request blocked"
            if headers.get(self.HEADER) != "1":
                return "Missing X-LaunchPAD header"
        return None

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        headers = {k.decode("latin-1").lower(): v.decode("latin-1") for k, v in scope["headers"]}
        reason = self.check(scope["method"], headers)
        if reason:
            logger.warning(f"Blocked {scope['method']} {scope['path']}: {reason}")
            await send({"type": "http.response.start", "status": 403,
                        "headers": [(b"content-type", b"application/json"), (b"cache-control", b"no-store")]})
            await send({"type": "http.response.body", "body": b'{"detail":"%s"}' % reason.encode()})
            return
        await self.app(scope, receive, send)


class AuthGuard:
    """When sign-in is switched on (Settings > Security), every /api call needs a valid session cookie,
    except the few that sign you in. Also marks every API response no-store (no personal data in caches)."""
    OPEN = ("/api/health", "/api/auth/status", "/api/auth/login")

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        path = scope["path"]
        if path.startswith("/api") and path not in self.OPEN:
            from http.cookies import SimpleCookie

            from launchpad.db import SessionLocal
            from launchpad.security import auth as A
            headers = {k.decode("latin-1").lower(): v.decode("latin-1") for k, v in scope["headers"]}
            jar = SimpleCookie()
            try:
                jar.load(headers.get("cookie", ""))
            except Exception:
                pass
            token = jar[A.COOKIE].value if A.COOKIE in jar else None
            db = SessionLocal()
            try:
                blocked = A.enabled(db) and not A.session_valid(db, token)
            finally:
                db.close()
            if blocked:
                await send({"type": "http.response.start", "status": 401,
                            "headers": [(b"content-type", b"application/json"), (b"cache-control", b"no-store")]})
                await send({"type": "http.response.body", "body": b'{"detail":"Sign in first"}'})
                return

        async def send_no_store(message):
            if message["type"] == "http.response.start" and path.startswith("/api"):
                message.setdefault("headers", [])
                message["headers"] = [*message["headers"], (b"cache-control", b"no-store")]
            await send(message)
        await self.app(scope, receive, send_no_store)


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
        from launchpad.coach import agencies, grads
        grads.seed(db)
        agencies.seed(db)
        from launchpad.pipeline.run import recheck_filtered
        recheck_filtered(db)                 # upgrades job groups, then gives left-out jobs another look
    finally:
        db.close()
    scheduler.start()
    yield
    scheduler.stop()


def create_app() -> FastAPI:
    s = get_settings()
    app = FastAPI(title="LaunchPAD", version=__version__, lifespan=lifespan)
    app.add_middleware(CORSMiddleware, allow_origins=s.origins, allow_credentials=False,
                       allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
                       allow_headers=["Content-Type", "X-LaunchPAD"])
    app.add_middleware(AuthGuard)
    app.add_middleware(LocalRequestGuard, allowed_origins=s.origins, allowed_hosts=s.hosts)   # runs first

    @app.exception_handler(AIBudgetExceeded)
    async def _budget(_: Request, exc: AIBudgetExceeded):
        return JSONResponse(status_code=429, content={"detail": str(exc)})

    @app.exception_handler(AIUnavailable)
    async def _ai(_: Request, exc: AIUnavailable):
        return JSONResponse(status_code=503, content={"detail": str(exc)})

    from launchpad.api import routes_auth, routes_coach, routes_core, routes_opps, routes_runner, routes_settings
    for r in (routes_auth.router, routes_core.router, routes_runner.router, routes_coach.router,
              routes_settings.router, routes_opps.router):
        app.include_router(r, prefix="/api")
    return app


app = create_app()

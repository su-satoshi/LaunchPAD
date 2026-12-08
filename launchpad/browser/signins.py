"""
Signing in to job sites and social sites, once, in the LaunchPAD Chrome profile.

How it works:
- One sign-in window at a time. Asking for another site while it's open adds a tab to the same
  window instead of saying "busy".
- While the window is open, LaunchPAD checks every few seconds whether the site's sign-in cookie
  has appeared. When every site you asked for is signed in, it says so and closes the window by
  itself, so the browser is free again straight away.
- Closing the window yourself also ends it (Chrome on a Mac keeps running when the last window
  closes, so LaunchPAD watches for "no pages left" rather than for Chrome to quit).
- Later, status is read from the profile's cookie list (names and expiry only, never values, which
  Chrome keeps encrypted), so it stays right after a restart and notices when a sign-in expires.
"""
from __future__ import annotations

import asyncio
import logging
import shutil
import sqlite3
import tempfile
import time
from pathlib import Path

from launchpad.config import get_settings
from launchpad.db import SessionLocal, kv_get, kv_set
from launchpad.util import utcnow

logger = logging.getLogger(__name__)

# key: (name, sign-in page, cookie that only exists when signed in, or None if no reliable one)
SITES: dict[str, tuple[str, str, tuple[str, str] | None]] = {
    "linkedin": ("LinkedIn", "https://www.linkedin.com/login", ("linkedin.com", "li_at")),
    "seek": ("Seek", "https://www.seek.com.au/oauth/login", None),
    "indeed": ("Indeed", "https://secure.indeed.com/auth", None),
    "reddit": ("Reddit", "https://www.reddit.com/login", ("reddit.com", "reddit_session")),
    "x": ("X", "https://x.com/i/flow/login", ("x.com", "auth_token")),
    "glassdoor": ("Glassdoor", "https://www.glassdoor.com.au/profile/login_input.htm", None),
}
POLL_SECONDS = 2
MAX_MINUTES = 15
CLOSE_AFTER_SUCCESS = 4


class _Session:
    def __init__(self):
        self.agent = None
        self.wanted: set[str] = set()
        self.done: set[str] = set()
        self.task: asyncio.Task | None = None


_session: _Session | None = None


def window_open() -> bool:
    return _session is not None


def _record(site: str, **fields) -> None:
    db = SessionLocal()
    try:
        state = kv_get(db, "signins")
        state[site] = {**state.get(site, {}), **fields}
        kv_set(db, "signins", state)
        db.commit()
    finally:
        db.close()


def _cookie_rows() -> list[tuple[str, str, int]] | None:
    """(host, name, expires) from the profile's cookie list; None if there is none yet."""
    prof = get_settings().profile_dir
    for rel in ("Default/Network/Cookies", "Default/Cookies"):
        src = prof / rel
        if src.exists():
            with tempfile.TemporaryDirectory() as d:           # copy: Chrome may hold the file open
                dst = Path(d) / "c.db"
                shutil.copy2(src, dst)
                con = sqlite3.connect(f"file:{dst}?mode=ro", uri=True)
                try:
                    return con.execute("SELECT host_key, name, expires_utc FROM cookies").fetchall()
                except sqlite3.Error:
                    return None
                finally:
                    con.close()
    return None


def _chrome_now() -> int:
    return int((time.time() + 11644473600) * 1_000_000)      # microseconds since 1601


def _has(rows, cookie: tuple[str, str]) -> bool:
    domain, name = cookie
    now = _chrome_now()
    return any(n == name and (h.lstrip(".") == domain or h.endswith("." + domain)) and (e == 0 or e > now)
               for h, n, e in rows)


def status() -> dict:
    """Every site: signed in (checked), marked by you, or not yet."""
    db = SessionLocal()
    try:
        state = kv_get(db, "signins")
    finally:
        db.close()
    rows = None
    try:
        rows = _cookie_rows()
    except Exception as e:  # noqa: BLE001 - status is best effort
        logger.debug(f"cookie read: {e}")
    out = []
    for key, (name, _url, cookie) in SITES.items():
        rec = state.get(key, {})
        if cookie and rows is not None:
            signed = _has(rows, cookie)
            how = "checked"
        else:
            signed = bool(rec.get("marked"))
            how = "you" if signed else ("checked" if cookie else "unchecked")
        out.append({"key": key, "name": name, "signed_in": signed, "how": how, "checkable": cookie is not None,
                    "at": rec.get("at"), "pending": bool(_session and key in _session.wanted - _session.done)})
    return {"sites": out, "window_open": window_open()}


def mark(site: str, signed_in: bool) -> None:
    if site not in SITES:
        raise KeyError(site)
    _record(site, marked=signed_in, at=utcnow().isoformat() if signed_in else None)


async def open_site(site: str) -> str:
    """Open (or add a tab to) the sign-in window. Returns a sentence for the website."""
    global _session
    from launchpad.browser.agent import BrowserAgentError, profile_lock
    if site not in SITES:
        raise KeyError(site)
    name, url, _ = SITES[site]
    if _session is not None:
        _session.wanted.add(site)
        if _session.agent and _session.agent.context:
            page = await _session.agent.context.new_page()
            await page.goto(url)
            await page.bring_to_front()
        return f"Opened {name} in the sign-in window."
    if profile_lock.locked():
        raise BrowserAgentError("LaunchPAD is applying to a job in its browser right now. Try again in a minute.")
    s = _session = _Session()
    s.wanted.add(site)
    ready = asyncio.Event()
    s.task = asyncio.create_task(_run(url, ready))
    await asyncio.wait_for(ready.wait(), timeout=90)
    if s.agent is None or s.agent.context is None:
        raise BrowserAgentError("Couldn't open Chrome. Check Google Chrome is installed, then try again.")
    return f"A Chrome window opened on {name}. Sign in there. LaunchPAD notices and closes it for you."


async def close_window() -> None:
    s = _session
    if s and s.agent:
        try:
            await s.agent.close()
        except Exception:  # noqa: BLE001
            pass


async def _run(url: str, ready: asyncio.Event) -> None:
    global _session
    from launchpad.browser.agent import BrowserAgent
    from launchpad.notify import notify
    s = _session
    try:
        async with BrowserAgent(headless=False, wait_for_lock=False) as agent:
            s.agent = agent
            await agent.goto(url)
            ready.set()
            deadline = time.monotonic() + MAX_MINUTES * 60
            while time.monotonic() < deadline:
                await asyncio.sleep(POLL_SECONDS)
                ctx = agent.context
                if ctx is None or not ctx.pages:            # you closed the window
                    break
                try:
                    cookies = await ctx.cookies()
                except Exception:                            # noqa: BLE001 - browser went away
                    break
                rows = [(c.get("domain", ""), c.get("name", ""), 0) for c in cookies]
                for key in list(s.wanted - s.done):
                    cookie = SITES[key][2]
                    if cookie and _has(rows, cookie):
                        s.done.add(key)
                        _record(key, at=utcnow().isoformat(), marked=True)
                        notify("Signed in", f"{SITES[key][0]} is connected to LaunchPAD.", priority="low", tags="white_check_mark")
                checkable = {k for k in s.wanted if SITES[k][2]}
                if checkable and checkable <= s.done and s.wanted == checkable:
                    await asyncio.sleep(CLOSE_AFTER_SUCCESS)
                    break
    except Exception as e:  # noqa: BLE001
        logger.warning(f"sign-in window: {e}")
    finally:
        ready.set()
        _session = None

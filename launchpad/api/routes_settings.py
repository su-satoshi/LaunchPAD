"""Profile, answer bank, preferences, directories, integrations, sign-ins."""
from __future__ import annotations

import asyncio

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from sqlalchemy import select
from sqlalchemy.orm import Session

from launchpad.api import serialize as S
from launchpad.config import get_settings
from launchpad.db import Directory, get_db
from launchpad.security.urls import safe_http_url
from launchpad.util import spawn

router = APIRouter(prefix="/settings")
MAX_RESUME_BYTES = 5_000_000


@router.get("/profile")
def get_profile(db: Session = Depends(get_db)):
    from launchpad.coach.profile import get_profile as gp
    from launchpad.coach.profile import is_ready, master
    row = gp(db)
    return {"master": master(db), "resume_filename": row.resume_filename, "has_resume_text": bool(row.resume_text),
            "ready": is_ready(master(db))}


@router.put("/profile")
def put_profile(body: dict, db: Session = Depends(get_db)):
    from launchpad.coach.profile import EMPTY_PROFILE
    from launchpad.coach.profile import get_profile as gp
    from launchpad.util import utcnow
    m = body.get("master")
    if not isinstance(m, dict):
        raise HTTPException(422, "master must be an object")
    clean = {k: m[k] for k in m if k in EMPTY_PROFILE or k == "variant_summaries"}
    clean["_updated"] = utcnow().isoformat()        # tells the resume builder to re-render
    row = gp(db)
    row.master = clean
    db.commit()
    return {"ok": True}


@router.post("/resume")
async def upload_resume(file: UploadFile = File(...), db: Session = Depends(get_db)):
    from launchpad.coach.profile import extract_resume_text
    from launchpad.coach.profile import get_profile as gp
    name = (file.filename or "resume").lower()
    if not name.endswith((".pdf", ".docx", ".txt", ".md")):
        raise HTTPException(422, "upload a PDF, DOCX or text file")
    content = await file.read(MAX_RESUME_BYTES + 1)
    if len(content) > MAX_RESUME_BYTES:
        raise HTTPException(413, "file too large (5 MB max)")
    text = await asyncio.to_thread(extract_resume_text, name, content)
    if len(text.strip()) < 200:
        raise HTTPException(422, "couldn't read text from that file - try a text-based PDF or DOCX")
    row = gp(db)
    row.resume_text, row.resume_filename = text[:60_000], file.filename or "resume"
    db.commit()
    return {"ok": True, "chars": len(text)}


@router.post("/profile/build")
async def build_profile(db: Session = Depends(get_db)):
    """Opus turns your uploaded resume into the structured master profile (keeps your answers and links)."""
    from launchpad.coach.profile import build_from_resume, master
    from launchpad.coach.profile import get_profile as gp
    from launchpad.util import utcnow
    row = gp(db)
    if not row.resume_text:
        raise HTTPException(409, "upload your resume first")
    m = await asyncio.to_thread(build_from_resume, row.resume_text, master(db))
    m["_updated"] = utcnow().isoformat()
    row.master = m
    db.commit()
    return {"ok": True, "master": m}


@router.post("/profile/start")
async def profile_start(body: dict | None = None):
    """Optimise the profile, switch the lanes on and start: search, plan today, prepare IT jobs."""
    from launchpad.coach.kickoff import kickoff
    body = body or {}
    spawn(kickoff(runner=bool(body.get("runner", True)), coach=bool(body.get("coach", True))))
    return {"started": True}


@router.get("/kickoff")
def kickoff_status(db: Session = Depends(get_db)):
    from launchpad.db import kv_get
    return {**kv_get(db, "kickoff"), "can_undo": bool(kv_get(db, "profile_backup").get("master"))}


@router.post("/profile/undo-optimise")
def profile_undo():
    from launchpad.coach.kickoff import undo_optimise
    if not undo_optimise():
        raise HTTPException(409, "nothing to undo")
    return {"ok": True}


@router.get("/preferences")
def get_preferences(db: Session = Depends(get_db)):
    from launchpad.pipeline.prefs import get_prefs
    return get_prefs(db)


@router.put("/preferences")
def put_preferences(body: dict, db: Session = Depends(get_db)):
    from launchpad.pipeline.prefs import save_prefs
    if not isinstance(body, dict):
        raise HTTPException(422, "expected an object")
    cats = body.get("categories")
    if cats is not None and (not isinstance(cats, list) or any(c.get("lane") not in ("runner", "coach")
                                                                for c in cats if isinstance(c, dict))):
        raise HTTPException(422, "each category needs lane runner or coach")
    seasons = body.get("seasons")
    if seasons is not None:
        import re
        ok = isinstance(seasons, list) and all(
            isinstance(x, dict) and all(re.fullmatch(r"\d\d-\d\d", str(x.get(k, ""))) for k in ("start", "end"))
            and isinstance(x.get("boost", 1), (int, float)) and 1 <= x.get("boost", 1) <= 2 for x in seasons)
        if not ok:
            raise HTTPException(422, "each season needs start and end like 09-15 and a boost from 1 to 2")
    saved = save_prefs(db, body)
    from launchpad.pipeline.run import recheck_filtered
    recheck_filtered(db)                          # jobs left out by old rules get another look
    return saved


@router.get("/directories")
def directories(db: Session = Depends(get_db)):
    return [S.directory(d) for d in db.scalars(select(Directory).order_by(Directory.kind, Directory.name))]


@router.post("/directories")
def add_directory(body: dict, db: Session = Depends(get_db)):
    """Add a company careers page (ATS detected automatically) or a job-board search URL with {q}."""
    from launchpad.discovery.directories import directory_for_careers_url
    name, url = str(body.get("name") or "").strip(), str(body.get("url") or "").strip()
    lanes = [x for x in (body.get("lanes") or ["runner", "coach"]) if x in ("runner", "coach")]
    if not name or not safe_http_url(url.replace("{q}", "x").replace("{slug}", "x")):
        raise HTTPException(422, "give a name and an http(s) URL")
    d = directory_for_careers_url(name, url, lanes)
    if "{q}" in url or "{slug}" in url:
        d.kind, d.config, d.mode, d.notes = "browser", {"search_url": url}, "assisted", "search page"
    db.add(d)
    db.commit()
    return S.directory(d)


@router.get("/source-presets")
def source_presets(db: Session = Depends(get_db)):
    from launchpad.discovery.directories import PRESET_SOURCES
    have = {d.name.lower() for d in db.scalars(select(Directory))}
    return [{**p, "added": p["name"].lower() in have} for p in PRESET_SOURCES]


@router.post("/directories/preset")
def add_preset(body: dict, db: Session = Depends(get_db)):
    from launchpad.discovery.directories import PRESET_SOURCES, board_directory
    p = next((x for x in PRESET_SOURCES if x["name"] == body.get("name")), None)
    if not p:
        raise HTTPException(404, "unknown source")
    if db.scalar(select(Directory).where(Directory.name == p["name"])):
        raise HTTPException(409, f"{p['name']} is already added")
    d = board_directory(p["name"], p["url"], p["lanes"], p.get("queries"))
    db.add(d)
    db.commit()
    return S.directory(d)


@router.post("/directories/board")
def add_board(body: dict, db: Session = Depends(get_db)):
    """A custom job board: its search page URL with {q} where the search words go (or a fixed listing page)."""
    from launchpad.discovery.directories import board_directory
    name, url = str(body.get("name") or "").strip()[:80], str(body.get("url") or "").strip()
    lanes = [x for x in (body.get("lanes") or ["runner", "coach"]) if x in ("runner", "coach")] or ["runner", "coach"]
    if not name or not safe_http_url(url.replace("{q}", "x").replace("{slug}", "x")):
        raise HTTPException(422, "give a name and an http(s) URL")
    if db.scalar(select(Directory).where(Directory.name == name)):
        raise HTTPException(409, f"You already have a source called {name}")
    queries = body.get("queries") if isinstance(body.get("queries"), list) else None
    d = board_directory(name, url, lanes, queries)
    db.add(d)
    db.commit()
    return S.directory(d)


@router.post("/directories/bulk")
def add_bulk(body: dict, db: Session = Depends(get_db)):
    """Paste a list of websites, one per line ('Name, URL' or just the URL). Careers systems are read
    directly; anything else is read as a page."""
    from launchpad.discovery.directories import directory_for_careers_url
    from launchpad.security.urls import hostname
    lanes = [x for x in (body.get("lanes") or ["runner", "coach"]) if x in ("runner", "coach")] or ["runner", "coach"]
    have = {d.name.lower() for d in db.scalars(select(Directory))}
    added, feeds, skipped = 0, 0, []
    for line in str(body.get("text") or "").splitlines()[:200]:
        line = line.strip()
        if not line:
            continue
        name, _, url = line.rpartition(",") if "," in line else ("", "", line)
        url = url.strip()
        if not url or any(c.isspace() for c in url) or "." not in url:
            skipped.append(line[:80])
            continue
        if not url.startswith("http"):
            url = "https://" + url
        url = safe_http_url(url)
        if not url:
            skipped.append(line[:80])
            continue
        name = name.strip() or (hostname(url) or url).removeprefix("www.").split(".")[0].title()
        if name.lower() in have:
            skipped.append(line[:80])
            continue
        d = directory_for_careers_url(name[:80], url, lanes)
        if d.kind != "ats":
            d.mode = "search"
        feeds += d.kind == "ats"
        db.add(d)
        have.add(name.lower())
        added += 1
    db.commit()
    return {"added": added, "feeds": feeds, "skipped": skipped}


@router.post("/directories/{did}/test")
async def test_directory(did: int, db: Session = Depends(get_db)):
    """Run one search on this source now and show what it finds (nothing is saved)."""
    from launchpad.discovery.sources import fetch_directory
    d = db.get(Directory, did)
    if not d:
        raise HTTPException(404, "not found")
    cfg = dict(d.config or {})
    query = (cfg.get("queries") or ["it support"])[0] if not cfg.get("fixed") and d.kind != "ats" else ""
    try:
        jobs = await fetch_directory(d.kind, cfg, d.name, query, "Melbourne VIC")
    except Exception as e:
        return {"ok": False, "count": 0, "detail": f"{type(e).__name__}: {e}"[:300], "query": query}
    return {"ok": bool(jobs), "count": len(jobs), "query": query,
            "sample": [{"title": j.title, "company": j.company} for j in jobs[:5]]}


@router.put("/directories/{did}")
def update_directory(did: int, body: dict, db: Session = Depends(get_db)):
    d = db.get(Directory, did)
    if not d:
        raise HTTPException(404, "not found")
    if "mode" in body:
        if body["mode"] not in ("search", "auto", "assisted", "off"):
            raise HTTPException(422, "mode must be search, auto, assisted or off")
        if body["mode"] in ("auto", "assisted") and d.name.lower() in ("linkedin", "seek", "indeed", "jora"):
            raise HTTPException(422, f"{d.name} is only used to find jobs. LaunchPAD applies on the company's own "
                                     "site, or by email, instead.")
        d.mode = body["mode"]
    if "enabled" in body:
        d.enabled = bool(body["enabled"])
    if "lanes" in body and isinstance(body["lanes"], list):
        d.lanes = [x for x in body["lanes"] if x in ("runner", "coach")]
    if "config" in body and isinstance(body["config"], dict):
        cfg = dict(d.config or {})
        for k in ("search_url", "queries", "location", "daterange", "max_pages", "results"):
            if k in body["config"]:
                cfg[k] = body["config"][k]
        if cfg.get("search_url") and not safe_http_url(str(cfg["search_url"]).replace("{q}", "x")
                                                       .replace("{slug}", "x")):
            raise HTTPException(422, "search_url must be http(s)")
        d.config = cfg
    db.commit()
    return S.directory(d)


@router.delete("/directories/{did}")
def delete_directory(did: int, db: Session = Depends(get_db)):
    d = db.get(Directory, did)
    if not d:
        raise HTTPException(404, "not found")
    db.delete(d)
    db.commit()
    return {"ok": True}


@router.get("/status")
def status(db: Session = Depends(get_db)):
    from launchpad.browser.agent import browser_status
    from launchpad.runner.worker import runner_mode
    from launchpad.inbox.gmail import gmail_ready
    from launchpad.scheduler import next_runs
    s = get_settings()
    return {"anthropic_key": bool(s.anthropic_api_key), "models": {"fast": s.model_fast, "write": s.model_write,
                                                                   "deep": s.model_deep},
            "budget_usd": s.ai_monthly_budget_usd,
            "gmail_connected": gmail_ready(), "gmail_credentials_file": s.gmail_credentials_path.exists(),
            "ntfy": bool(s.ntfy_url), "browser": browser_status(), "schedule": next_runs(),
            "timezone": s.timezone, "runner_mode": runner_mode(db)}


@router.post("/gmail/connect")
def gmail_connect():
    from launchpad.inbox.gmail import start_oauth
    try:
        return {"url": start_oauth()}
    except (FileNotFoundError, RuntimeError) as e:
        raise HTTPException(409, str(e)) from e


@router.post("/login")
async def login(body: dict):
    """Open the LaunchPAD Chrome window on a site's sign-in page (only the sites LaunchPAD knows)."""
    from launchpad.browser import signins
    from launchpad.browser.agent import BrowserAgentError
    site = str(body.get("site") or "").lower()
    if site not in signins.SITES:
        raise HTTPException(422, "unknown site")
    try:
        return {"started": True, "detail": await signins.open_site(site)}
    except BrowserAgentError as e:
        raise HTTPException(409, str(e)) from e
    except TimeoutError as e:
        raise HTTPException(504, "Chrome took too long to open. Try again.") from e


@router.get("/signins")
def signins_status():
    from launchpad.browser import signins
    return signins.status()


@router.post("/signins/{site}/mark")
def signins_mark(site: str, body: dict):
    """For sites LaunchPAD can't check itself: you say whether you're signed in."""
    from launchpad.browser import signins
    try:
        signins.mark(site, bool(body.get("signed_in")))
    except KeyError as e:
        raise HTTPException(404, "unknown site") from e
    return signins.status()


@router.post("/signins/close")
async def signins_close():
    from launchpad.browser import signins
    await signins.close_window()
    return {"closed": True}


@router.put("/lanes")
def set_lanes(body: dict, db: Session = Depends(get_db)):
    """The two switches: runner = Auto-apply (part-time / casual), coach = IT jobs."""
    from launchpad.db import log_event
    from launchpad.pipeline.prefs import get_prefs, save_prefs
    prefs = get_prefs(db)
    lanes = dict(prefs.get("lanes") or {})
    for k in ("runner", "coach"):
        if k in body:
            lanes[k] = bool(body[k])
            log_event(db, "settings", f"{'Auto-apply' if k == 'runner' else 'IT jobs'} switched "
                                      f"{'on' if lanes[k] else 'off'}")
    save_prefs(db, {**prefs, "lanes": lanes})
    if body.get("runner") is False:
        from launchpad.runner.planner import cancel_planned
        cancel_planned(db)
    db.commit()
    return lanes


@router.put("/runner-mode")
def set_runner_mode(body: dict, db: Session = Depends(get_db)):
    """Switch between practice (fill, never submit) and live (submit) from the dashboard."""
    from launchpad.db import kv_set, log_event
    mode = body.get("mode")
    if mode not in ("dry_run", "live"):
        raise HTTPException(422, "mode must be dry_run or live")
    kv_set(db, "runner_mode", {"mode": mode})
    log_event(db, "settings", f"Runner switched to {'live' if mode == 'live' else 'practice'} mode")
    db.commit()
    return {"mode": mode}


@router.post("/test-alert")
def test_alert():
    from launchpad.notify import notify
    return {"sent": notify("LaunchPAD", "Test alert - phone notifications work.")}


# ── easy setup: API key and Gmail from the website ──────────────────────────
# Secrets go to the macOS Keychain (see security/secrets.py). They are never sent back:
# the website only learns whether each one is set.

def _refresh_secrets() -> None:
    from launchpad.ai.client import set_client
    get_settings.cache_clear()
    set_client(None)


@router.get("/setup")
def setup_state(db: Session = Depends(get_db)):
    from launchpad.coach.profile import is_ready, master
    from launchpad.inbox import mailbox
    s = get_settings()
    m = master(db)
    answers = sum(1 for v in (m.get("answers") or {}).values() if v)
    return {"anthropic_key": bool(s.anthropic_api_key),
            "email": {"connected": mailbox.configured() or s.token_path.exists(),
                      "mode": "google" if s.token_path.exists() else "app_password" if mailbox.configured() else None,
                      "address": s.gmail_address if mailbox.configured() else ""},
            "profile_ready": is_ready(m), "answers": answers, "secure_store": _store_name()}


def _store_name() -> str:
    import sys
    return "Keychain" if sys.platform == "darwin" else ".env (readable only by you)"


@router.put("/anthropic-key")
def set_anthropic_key(body: dict):
    """Check the key with Anthropic (a free call that lists models), then save it."""
    import anthropic

    from launchpad.security import secrets
    key = str(body.get("key") or "").strip()
    if not secrets.PATTERNS["ANTHROPIC_API_KEY"].fullmatch(key):
        raise HTTPException(422, "That doesn't look like an Anthropic API key. It starts with sk-ant-.")
    try:
        anthropic.Anthropic(api_key=key, timeout=15.0, max_retries=1).models.list(limit=1)
    except anthropic.AuthenticationError as e:
        raise HTTPException(422, "Anthropic didn't accept this key. Create a new one under API keys in the Console.") from e
    except anthropic.PermissionDeniedError as e:
        raise HTTPException(422, "This key can't use the API. Check your Console plan and billing.") from e
    except anthropic.APIError as e:
        raise HTTPException(503, "Couldn't reach Anthropic to check the key. Nothing was saved; try again.") from e
    where = secrets.put("ANTHROPIC_API_KEY", key)
    del key
    _refresh_secrets()
    return {"saved": True, "where": _store_name() if where == "keychain" else ".env"}


@router.delete("/anthropic-key")
def remove_anthropic_key():
    from launchpad.security import secrets
    secrets.put("ANTHROPIC_API_KEY", "")
    _refresh_secrets()
    return {"saved": False}


@router.put("/email")
def set_email(body: dict):
    """Connect Gmail with an app password: test the sign-in, then save."""
    from launchpad.inbox import mailbox
    from launchpad.security import secrets
    from launchpad.security.envfile import set_env
    address = str(body.get("address") or "").strip().lower()
    password = "".join(str(body.get("app_password") or "").split()).lower()
    if not secrets.PATTERNS["GMAIL_ADDRESS"].fullmatch(address):
        raise HTTPException(422, "Enter your Gmail address.")
    if not secrets.PATTERNS["GMAIL_APP_PASSWORD"].fullmatch(password):
        raise HTTPException(422, "An app password is 16 letters (Google shows it in four groups of four).")
    try:
        mailbox.test_login(address, password)
    except ValueError as e:
        raise HTTPException(422, str(e)) from e
    secrets.put("GMAIL_APP_PASSWORD", password)
    set_env({"GMAIL_ADDRESS": address})
    del password
    _refresh_secrets()
    return {"connected": True, "address": address}


@router.delete("/email")
def remove_email():
    from launchpad.security import secrets
    from launchpad.security.envfile import set_env
    secrets.put("GMAIL_APP_PASSWORD", "")
    set_env({"GMAIL_ADDRESS": ""})
    _refresh_secrets()
    return {"connected": False}

"""Hiring signals, graduate program calendar, recruitment agencies, seasons."""
from __future__ import annotations

from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from launchpad.api import serialize as S
from launchpad.db import Agency, GradProgram, Signal, get_db
from launchpad.security.urls import safe_http_url, valid_email
from launchpad.util import spawn, utcnow

router = APIRouter()


def _text(body: dict, key: str, limit: int = 300) -> str | None:
    v = body.get(key)
    if v is None:
        return None
    if not isinstance(v, str):
        raise HTTPException(422, f"{key} must be text")
    return v.strip()[:limit]


# ── hiring signals ───────────────────────────────────────────────────────────

@router.get("/signals")
def signals(include_dismissed: bool = False, db: Session = Depends(get_db)):
    stmt = select(Signal).order_by(Signal.created_at.desc()).limit(150)
    if not include_dismissed:
        stmt = stmt.where(Signal.status != "dismissed")
    return [S.signal(x) for x in db.scalars(stmt)]


@router.post("/signals/scan")
async def signals_scan():
    from launchpad.coach.signals import scan
    spawn(scan())
    return {"started": True}


@router.post("/signals/{sid}/email")
async def signal_email(sid: int, body: dict, db: Session = Depends(get_db)):
    """Add (or change) the company's email address and draft the cold email."""
    from launchpad.coach.signals import draft_email
    sig = db.get(Signal, sid)
    if not sig:
        raise HTTPException(404, "not found")
    email = _text(body, "email", 200) or sig.email
    if not valid_email(email or ""):
        raise HTTPException(422, "Enter a valid email address")
    sig.email = email
    db.commit()
    o = await draft_email(db, sig)
    if not o:
        raise HTTPException(502, "Couldn't write the email")
    return S.signal(sig)


@router.post("/signals/{sid}/dismiss")
def signal_dismiss(sid: int, db: Session = Depends(get_db)):
    sig = db.get(Signal, sid)
    if not sig:
        raise HTTPException(404, "not found")
    sig.status = "dismissed"
    db.commit()
    return S.signal(sig)


# ── graduate programs ────────────────────────────────────────────────────────

@router.get("/grads")
def grad_list(db: Session = Depends(get_db)):
    from launchpad.coach.grads import window
    rows = [(p, window(p)) for p in db.scalars(select(GradProgram))]
    order = {"open": 0, "soon": 1, "later": 2, "unknown": 3}
    rows.sort(key=lambda r: (r[0].status == "hidden", order.get(r[1].get("state"), 3), r[1].get("days", 999)))
    return [S.grad(p, w) for p, w in rows]


@router.post("/grads")
def grad_add(body: dict, db: Session = Depends(get_db)):
    name, url = _text(body, "name", 120), safe_http_url(_text(body, "url", 400) or "")
    if not name or not url:
        raise HTTPException(422, "give a name and a web address")
    if db.scalar(select(GradProgram).where(GradProgram.name == name)):
        raise HTTPException(409, "already in the calendar")
    p = GradProgram(name=name, org=_text(body, "org", 120) or name, group=_text(body, "group", 40) or "Other",
                    url=url, opens=_text(body, "opens", 5) or "", closes=_text(body, "closes", 5) or "",
                    eligibility=_text(body, "eligibility", 200) or "", streams=_text(body, "streams", 200) or "")
    db.add(p)
    db.commit()
    from launchpad.coach.grads import window
    return S.grad(p, window(p))


@router.put("/grads/{pid}")
def grad_update(pid: int, body: dict, db: Session = Depends(get_db)):
    import re
    from launchpad.coach.grads import window
    p = db.get(GradProgram, pid)
    if not p:
        raise HTTPException(404, "not found")
    for k in ("opens", "closes"):
        v = _text(body, k, 5)
        if v is not None:
            if v and not re.fullmatch(r"(0[1-9]|1[0-2])-(0[1-9]|[12]\d|3[01])", v):
                raise HTTPException(422, f"{k} must look like 03-15")
            setattr(p, k, v)
            p.confirmed = False
    for k in ("eligibility", "streams", "notes"):
        v = _text(body, k, 500)
        if v is not None:
            setattr(p, k, v)
    if body.get("status") in ("watching", "prepared", "applied", "hidden"):
        p.status = body["status"]
    db.commit()
    return S.grad(p, window(p))


@router.post("/grads/{pid}/prepare")
async def grad_prepare(pid: int, db: Session = Depends(get_db)):
    import asyncio

    from launchpad.coach.grads import prepare, window
    p = db.get(GradProgram, pid)
    if not p:
        raise HTTPException(404, "not found")
    await asyncio.to_thread(prepare, db, p)
    return S.grad(p, window(p))


@router.post("/grads/check")
async def grads_check():
    from launchpad.coach.grads import daily
    spawn(daily())
    return {"started": True}


# ── recruitment agencies ─────────────────────────────────────────────────────

@router.get("/agencies")
def agency_list(db: Session = Depends(get_db)):
    from launchpad.coach.agencies import due
    return [S.agency(a, due(a)) for a in db.scalars(select(Agency).order_by(Agency.name))]


@router.post("/agencies")
def agency_add(body: dict, db: Session = Depends(get_db)):
    from launchpad.coach.agencies import due
    name, url = _text(body, "name", 80), safe_http_url(_text(body, "url", 400) or "")
    search = _text(body, "search_url", 400) or ""
    if not name or not url:
        raise HTTPException(422, "give a name and the agency's web address")
    if search and not safe_http_url(search.replace("{q}", "x").replace("{slug}", "x")):
        raise HTTPException(422, "the job search address must be a web address")
    if db.scalar(select(Agency).where(Agency.name == name)):
        raise HTTPException(409, "already added")
    a = Agency(name=name, url=url, search_url=search, focus=_text(body, "focus", 120) or "")
    db.add(a)
    db.commit()
    return S.agency(a, due(a))


@router.put("/agencies/{aid}")
def agency_update(aid: int, body: dict, db: Session = Depends(get_db)):
    from launchpad.coach.agencies import due, watch
    a = db.get(Agency, aid)
    if not a:
        raise HTTPException(404, "not found")
    for k, lim in (("consultant", 120), ("notes", 500)):
        v = _text(body, k, lim)
        if v is not None:
            setattr(a, k, v)
    email = _text(body, "consultant_email", 200)
    if email is not None:
        if email and not valid_email(email):
            raise HTTPException(422, "Enter a valid email address")
        a.consultant_email = email
    if isinstance(body.get("refresh_days"), int) and 7 <= body["refresh_days"] <= 120:
        a.refresh_days = body["refresh_days"]
    if "registered" in body:
        a.registered_at = utcnow() if body["registered"] else None
    if "enabled" in body:
        a.enabled = bool(body["enabled"])
    db.commit()
    if "watching" in body:
        watch(db, a, bool(body["watching"]))
    return S.agency(a, due(a))


@router.post("/agencies/{aid}/update-now")
async def agency_update_now(aid: int, db: Session = Depends(get_db)):
    from launchpad.coach.agencies import draft_update, due
    a = db.get(Agency, aid)
    if not a:
        raise HTTPException(404, "not found")
    if not a.consultant_email:
        a.last_update_at = utcnow()
        db.commit()
        return {**S.agency(a, due(a)), "detail": "Marked as updated"}
    o = await draft_update(db, a)
    if not o:
        raise HTTPException(502, "Couldn't write the update")
    return {**S.agency(a, due(a)), "detail": "Update email drafted - approve it in Email"}


# ── seasons ──────────────────────────────────────────────────────────────────

@router.get("/seasons")
def seasons(db: Session = Depends(get_db)):
    from launchpad.pipeline.prefs import active_season, get_prefs
    from launchpad.runner.planner import daily_target
    prefs = get_prefs(db)
    return {"active": active_season(prefs), "seasons": prefs.get("seasons") or [],
            "target_today": daily_target(db, prefs), "today": datetime.now().strftime("%m-%d")}

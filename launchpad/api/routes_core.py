"""Today, jobs, search, insights, activity, files."""
from __future__ import annotations

import asyncio
from datetime import timedelta
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import FileResponse
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from launchpad import __version__
from launchpad.api import serialize as S

from launchpad.config import get_settings
from launchpad.db import Event, InboxItem, Job, Outreach, Pack, QueueItem, Reminder, get_db
from launchpad.security.urls import safe_http_url
from launchpad.util import local_now, spawn, to_utc_naive, utcnow

router = APIRouter()

JOB_STATUSES = {"new", "to_hydrate", "filtered", "to_score", "scoring", "ready", "queued", "needs_you", "dry_run",
                "pack", "applied", "skipped", "expired"}


@router.get("/health")
def health():
    return {"status": "ok", "version": __version__}


@router.get("/today")
def today(db: Session = Depends(get_db)):
    from launchpad.coach.insights import cost
    from launchpad.coach.profile import is_ready, master
    from launchpad.pipeline.prefs import get_prefs
    from launchpad.pipeline.run import search_status
    from launchpad.runner.planner import daily_target
    from launchpad.runner.worker import runner_mode
    start = to_utc_naive(local_now().replace(hour=0, minute=0, second=0, microsecond=0))
    q_today = list(db.scalars(select(QueueItem).where(QueueItem.planned_for >= start)
                              .order_by(QueueItem.planned_for)))
    applied_today = db.scalar(select(func.count()).select_from(Job).where(Job.applied_at >= start)) or 0
    week = utcnow() - timedelta(days=7)
    prefs = get_prefs(db)
    packs_ready = list(db.scalars(select(Pack).where(Pack.status == "ready").order_by(Pack.created_at.desc())))
    needs_you = list(db.scalars(select(QueueItem).where(QueueItem.status == "needs_you")
                                .order_by(QueueItem.planned_for.desc()).limit(50)))
    return {
        "profile_ready": is_ready(master(db)),
        "runner_mode": runner_mode(db),
        "target": daily_target(db, prefs),
        "applied_today": applied_today,
        "applied_week": db.scalar(select(func.count()).select_from(Job).where(Job.applied_at >= week)) or 0,
        "interviews_week": db.scalar(select(func.count()).select_from(Job).where(
            Job.outcome_at >= week, Job.outcome.in_(("interview", "assessment", "offer")))) or 0,
        "queue": [S.queue_item(q) for q in q_today if q.mode in ("auto", "email")],
        "needs_you": [S.queue_item(q) for q in needs_you],
        "packs_ready": [S.pack(p) for p in packs_ready[:20]],
        "drafts_waiting": db.scalar(select(func.count()).select_from(Outreach).where(Outreach.status == "draft")) or 0,
        "inbox_pending": db.scalar(select(func.count()).select_from(InboxItem).where(InboxItem.status == "pending"))
        or 0,
        "reminders": [S.reminder(r) for r in db.scalars(select(Reminder).where(
            Reminder.done.is_(False), Reminder.due_at <= utcnow() + timedelta(days=2))
            .order_by(Reminder.due_at).limit(10))],
        "search": search_status(),
        "cost": cost(db),
    }


@router.get("/jobs")
def list_jobs(lane: str | None = None, status: str | None = None, q: str | None = None,
              location: str | None = None, pay_min: float | None = Query(None, ge=0),
              pay_max: float | None = Query(None, ge=0), job_type: str | None = None,
              limit: int = Query(100, ge=1, le=500), offset: int = Query(0, ge=0), db: Session = Depends(get_db)):
    stmt = select(Job)
    if location:
        parts = [p.strip() for p in location.split(",") if p.strip()][:8]
        if parts:
            stmt = stmt.where(or_(*[Job.location.ilike(f"%{p[:60]}%") for p in parts]))
    if pay_min is not None:
        stmt = stmt.where(Job.pay_hourly >= pay_min)
    if pay_max is not None:
        stmt = stmt.where(Job.pay_hourly <= pay_max)
    if job_type:
        stmt = stmt.where(Job.job_type.in_(job_type.split(",")[:8]))
    if lane in ("runner", "coach"):
        stmt = stmt.where(Job.lane == lane)
    if status:
        wanted = [s for s in status.split(",") if s in JOB_STATUSES]
        if wanted:
            stmt = stmt.where(Job.status.in_(wanted))
    if q:
        like = f"%{q[:80]}%"
        stmt = stmt.where(or_(Job.title.ilike(like), Job.company.ilike(like)))
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = db.scalars(stmt.order_by(Job.found_at.desc()).offset(offset).limit(limit))
    return {"total": total, "jobs": [S.job(j) for j in rows]}


@router.get("/jobs/counts")
def job_counts(db: Session = Depends(get_db)):
    """How many jobs sit in each tab of All jobs."""
    groups = {"ready": ("ready", "queued", "pack"), "waiting": ("to_hydrate", "to_score", "scoring"),
              "applied": ("applied",), "filtered": ("filtered",), "skipped": ("skipped", "expired")}
    rows = dict(db.execute(select(Job.status, func.count()).group_by(Job.status)).all())
    return {k: sum(rows.get(x, 0) for x in v) for k, v in groups.items()}


@router.get("/jobs/{job_id}")
def get_job(job_id: int, db: Session = Depends(get_db)):
    job = db.get(Job, job_id)
    if not job:
        raise HTTPException(404, "job not found")
    return S.job(job, full=True)


@router.post("/jobs/{job_id}/status")
def set_job_status(job_id: int, body: dict, db: Session = Depends(get_db)):
    job = db.get(Job, job_id)
    if not job:
        raise HTTPException(404, "job not found")
    status, outcome = body.get("status"), body.get("outcome")
    if status:
        if status not in ("applied", "skipped", "ready"):
            raise HTTPException(422, "status must be applied, skipped or ready")
        job.status = status
        if status == "applied" and not job.applied_at:
            job.applied_at, job.applied_via = utcnow(), "you"
    if outcome is not None:
        if outcome not in ("", "interview", "assessment", "rejected", "offer"):
            raise HTTPException(422, "bad outcome")
        job.outcome, job.outcome_at = outcome, utcnow() if outcome else None
    db.commit()
    return S.job(job)


@router.post("/search")
async def trigger_search():
    from launchpad.pipeline.run import _reset_status, search_status
    from launchpad.scheduler import search_cycle
    if search_status()["running"]:
        return {"started": False, "detail": "already running", "status": search_status()}
    _reset_status()                       # the website shows progress straight away
    spawn(search_cycle(manual=True))
    return {"started": True, "status": search_status()}


@router.post("/jobs/score-now")
async def score_now(db: Session = Depends(get_db)):
    """Score waiting jobs now instead of waiting for the overnight batch."""
    from launchpad.db import kv_set
    from launchpad.pipeline.score import score_pending
    n = 0
    for j in db.scalars(select(Job).where(Job.status == "scoring")):
        j.status, j.batch_id = "to_score", None
        n += 1
    kv_set(db, "score_batches", {})
    db.commit()
    waiting = db.scalar(select(func.count()).select_from(Job).where(Job.status == "to_score")) or 0
    if not waiting:
        return {"started": False, "waiting": 0}
    if not get_settings().anthropic_api_key:
        raise HTTPException(409, "Add your Anthropic API key on the Set up page first. Scoring uses it.")

    async def go():
        from launchpad.db import SessionLocal
        d = SessionLocal()
        try:
            await asyncio.to_thread(score_pending, d, 400, False)
        finally:
            d.close()
    spawn(go())
    return {"started": True, "waiting": waiting}


@router.post("/jobs/recheck")
def recheck(db: Session = Depends(get_db)):
    from launchpad.pipeline.run import recheck_filtered
    return {"back": recheck_filtered(db)}


@router.get("/search/status")
def get_search_status():
    from launchpad.pipeline.run import search_status
    return search_status()


@router.get("/pause")
def pause_state(db: Session = Depends(get_db)):
    from launchpad.coach.outreach import paused
    from launchpad.db import kv_get
    p = kv_get(db, "paused")
    return {"paused": paused(db), "until": p.get("until") if paused(db) else None}


@router.put("/pause")
def set_pause(body: dict, db: Session = Depends(get_db)):
    """Pause everything: applications, posts and emails stop until you resume (or until `hours` pass)."""
    from datetime import timedelta

    from launchpad.db import kv_set, log_event
    on = bool(body.get("paused"))
    hours = body.get("hours")
    until = (utcnow() + timedelta(hours=float(hours))).isoformat() if on and isinstance(hours, (int, float)) \
        and 0 < hours <= 24 * 14 else None
    kv_set(db, "paused", {"on": on, "until": until})
    log_event(db, "settings", "Everything paused" if on else "Resumed")
    db.commit()
    return {"paused": on, "until": until}


PIPE = [("applied", "Applied"), ("assessment", "Test or assessment"), ("interview", "Interview"), ("offer", "Offer"),
        ("rejected", "Closed")]


@router.get("/pipeline")
def pipeline(days: int = Query(60, ge=7, le=365), db: Session = Depends(get_db)):
    """Every application from the last `days`, by stage (moved by inbox updates or by you)."""
    from datetime import timedelta
    since = utcnow() - timedelta(days=days)
    jobs = list(db.scalars(select(Job).where(Job.applied_at >= since).order_by(Job.applied_at.desc()).limit(600)))
    cols = {k: [] for k, _ in PIPE}
    for j in jobs:
        cols[j.outcome if j.outcome in cols else "applied"].append(S.job(j))
    return [{"key": k, "label": label, "jobs": cols[k]} for k, label in PIPE]


@router.post("/jobs/manual")
def add_manual(body: dict, db: Session = Depends(get_db)):
    """An application you made yourself, so the pipeline and the numbers are complete."""
    import hashlib

    from launchpad.pipeline.normalize import company_key
    title, company = str(body.get("title") or "").strip()[:200], str(body.get("company") or "").strip()[:120]
    if not title or not company:
        raise HTTPException(422, "give the job title and the company")
    url = safe_http_url(str(body.get("url") or "")) or ""
    lane = body.get("lane") if body.get("lane") in ("runner", "coach") else "coach"
    key = "manual:" + hashlib.sha256(f"{title}|{company}|{url}".lower().encode()).hexdigest()[:20]
    if db.scalar(select(Job).where(Job.key == key)):
        raise HTTPException(409, "already added")
    j = Job(key=key, source="Applied myself", url=url, apply_url=url, title=title, company=company,
            company_key=company_key(company), lane=lane, is_it=lane == "coach", status="applied",
            applied_at=utcnow(), applied_via="manual", location=str(body.get("location") or "")[:120])
    db.add(j)
    db.commit()
    return S.job(j)


def _linkedin_signed_in() -> bool:
    from launchpad.browser import signins
    try:
        return next(x["signed_in"] for x in signins.status()["sites"] if x["key"] == "linkedin")
    except Exception:  # noqa: BLE001
        return False


@router.get("/checklist")
def checklist(db: Session = Depends(get_db)):
    """First-run setup, in order. Done items tick themselves; a few you tick."""
    from launchpad.coach.profile import is_ready, master
    from launchpad.db import Directory, kv_get
    from launchpad.inbox.gmail import gmail_ready
    from launchpad.security import auth as A
    s = get_settings()
    ticks = kv_get(db, "checklist")
    searched = db.scalar(select(func.count()).select_from(Directory).where(Directory.last_run_at.is_not(None))) or 0
    from launchpad.runner.worker import runner_mode
    items = [
        {"key": "profile", "label": "Add your details or upload your resume", "href": "/start",
         "done": is_ready(master(db))},
        {"key": "ai", "label": "Add your Anthropic API key", "href": "/start",
         "done": bool(s.anthropic_api_key)},
        {"key": "gmail", "label": "Connect Gmail (replies, cold emails)", "href": "/start",
         "done": bool(gmail_ready())},
        {"key": "phone", "label": "Get alerts on your phone (ntfy)", "href": "/settings?tab=connections",
         "done": bool(s.ntfy_url)},
        {"key": "signins", "label": "Sign in once to LinkedIn, Seek, Reddit and X in the LaunchPAD browser",
         "href": "/settings?tab=connections", "done": bool(ticks.get("signins")) or _linkedin_signed_in(), "manual": True},
        {"key": "security", "label": "Turn on sign-in and two-factor", "href": "/settings?tab=security",
         "done": A.enabled(db) and bool((A.state(db).get("totp") or {}).get("enabled"))},
        {"key": "search", "label": "Run the first search", "href": "/", "done": searched > 0},
        {"key": "review", "label": "Check a few test-mode forms, then switch to live", "href": "/applications",
         "done": runner_mode(db) == "live"},
    ]
    return {"items": items, "done": sum(i["done"] for i in items), "total": len(items),
            "dismissed": bool(ticks.get("dismissed"))}


@router.post("/checklist")
def checklist_tick(body: dict, db: Session = Depends(get_db)):
    from launchpad.db import kv_get, kv_set
    ticks = kv_get(db, "checklist")
    for k in ("signins", "dismissed"):
        if k in body:
            ticks[k] = bool(body[k])
    kv_set(db, "checklist", ticks)
    db.commit()
    return ticks


@router.get("/dashboard")
def dashboard(db: Session = Depends(get_db)):
    from launchpad.coach.dashboard import dashboard as build
    return build(db)


@router.get("/costs")
def costs(db: Session = Depends(get_db)):
    from launchpad.coach.costs import cost_report
    return cost_report(db)


@router.get("/insights")
def insights(db: Session = Depends(get_db)):
    from launchpad.coach.insights import cert_demand, cost, funnel, skill_gaps
    from launchpad.db import kv_get
    return {"funnel": funnel(db), "certs": cert_demand(db), "gaps": skill_gaps(db), "cost": cost(db),
            "runner_target": kv_get(db, "runner_target")}


@router.get("/activity")
def activity(limit: int = Query(50, ge=1, le=200), db: Session = Depends(get_db)):
    return [S.event(e) for e in db.scalars(select(Event).order_by(Event.at.desc()).limit(limit))]


def _inside_data(path: str | None) -> Path:
    if not path:
        raise HTTPException(404, "no file")
    p = Path(path).resolve()
    root = get_settings().data_dir.resolve()
    if root not in p.parents or not p.is_file():
        raise HTTPException(404, "no file")
    return p


@router.get("/files/screenshot/{item_id}")
def screenshot(item_id: int, db: Session = Depends(get_db)):
    q = db.get(QueueItem, item_id)
    return FileResponse(_inside_data(q.screenshot if q else None), media_type="image/png")


@router.get("/files/pack/{pack_id}/{which}")
def pack_file(pack_id: int, which: str, db: Session = Depends(get_db)):
    p = db.get(Pack, pack_id)
    if not p or which not in ("resume", "cover"):
        raise HTTPException(404, "no file")
    path = _inside_data(p.resume_pdf if which == "resume" else p.cover_pdf)
    return FileResponse(path, media_type="application/pdf", filename=path.name)


@router.get("/files/variant/{variant}")
def variant_file(variant: str, db: Session = Depends(get_db)):
    from launchpad.coach.profile import master
    from launchpad.coach.resumes import VARIANT_TAGS, variant_pdf
    if variant not in VARIANT_TAGS:
        raise HTTPException(404, "unknown variant")
    path = variant_pdf(master(db), variant)
    return FileResponse(path, media_type="application/pdf", filename=path.name)

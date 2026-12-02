"""Today, jobs, search, insights, activity, files."""
from __future__ import annotations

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
    from launchpad.pipeline.run import search_status
    from launchpad.scheduler import search_cycle
    if search_status()["running"]:
        return {"started": False, "detail": "already running"}
    spawn(search_cycle())
    return {"started": True}


@router.get("/search/status")
def get_search_status():
    from launchpad.pipeline.run import search_status
    return search_status()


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

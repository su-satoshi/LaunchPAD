"""
Runs the queue: every minute the scheduler asks for the next due application and
processes at most one, so applications trickle out at the planned times.
"""
from __future__ import annotations

import asyncio
import logging
from datetime import timedelta
from pathlib import Path

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from launchpad.coach.profile import master
from launchpad.config import get_settings
from launchpad.db import Job, QueueItem, SessionLocal, kv_get, kv_set, log_event
from launchpad.notify import notify
from launchpad.pipeline.prefs import get_prefs
from launchpad.pipeline.run import still_open
from launchpad.runner.engine import ApplyResult, apply_to_job
from launchpad.util import utcnow

logger = logging.getLogger(__name__)
_lock = asyncio.Lock()


def runner_mode(db: Session) -> str:
    """'live' or 'dry_run': the dashboard switch wins over RUNNER_MODE in .env."""
    return kv_get(db, "runner_mode").get("mode") or get_settings().runner_mode


def job_dict(job: Job) -> dict:
    # Apply on the employer's own page when one was found; never through a job board
    return {"id": job.id, "title": job.title, "company": job.company, "url": job.url,
            "apply_url": job.route_url or job.apply_url, "ats": job.ats, "description": job.description}


def resume_for(m: dict, job: Job, prefs: dict) -> Path | None:
    from launchpad.coach.resumes import variant_pdf
    variant = next((c.get("variant") for c in prefs["categories"] if c["key"] == job.category), None) or "retail"
    if job.is_it:
        variant = "it"
    try:
        return variant_pdf(m, variant)
    except Exception as e:
        logger.warning(f"resume render failed: {e}")
        return None


def cover_factory(m: dict, job: Job):
    def make():
        from launchpad.coach.writing import quick_cover_letter_pdf
        try:
            return quick_cover_letter_pdf(m, job_dict(job))
        except Exception as e:
            logger.warning(f"cover letter failed: {e}")
            return None
    return make


def blocker_for(res: ApplyResult) -> str:
    """Why an application stopped: decides whether it goes to Human check (captcha, login)."""
    msg = res.message.lower()
    if "captcha" in msg or "human check" in msg:
        return "captcha"
    if "signed in" in msg or "sign in" in msg:
        return "login"
    if res.unanswered:
        return "question"
    if "submit" in msg:
        return "submit"
    return "other"


def _record(db: Session, item: QueueItem, res: ApplyResult) -> None:
    job = item.job
    item.message, item.screenshot = res.message, res.screenshot
    item.blocker = blocker_for(res) if res.status in ("needs_you", "failed") else ""
    item.fields = {"filled": res.filled, "unanswered": res.unanswered}
    if res.status == "applied":
        item.status = "applied"
        job.status, job.applied_at, job.applied_via = "applied", utcnow(), "runner"
        log_event(db, "applied", f"Applied: {job.title} at {job.company}", job_id=job.id)
    elif res.status == "filled_dry_run":
        item.status, job.status = "filled_dry_run", "dry_run"
        log_event(db, "dry_run", f"Dry run filled: {job.title} at {job.company}", job_id=job.id)
    elif res.status == "closed":
        item.status, job.status, job.filter_reason = "skipped", "expired", res.message
    elif res.status == "failed" and item.attempts < 2:
        item.status = "planned"
        item.planned_for = utcnow() + timedelta(minutes=45)
    elif res.status == "failed":
        item.status, job.status = "failed", "needs_you"
    else:
        item.status, job.status = "needs_you", "needs_you"
        if item.blocker in ("captcha", "login"):
            notify("LaunchPAD: human check needed", f"{job.title} at {job.company}. Open Human check and press "
                                                    "Solve - the bot carries on after you.", priority="high")
        else:
            notify("LaunchPAD: finish an application", f"{job.title} at {job.company}: {res.message}")


async def process(item_id: int, *, submit: bool | None = None, keep_open_minutes: int = 0,
                  handoff_minutes: int = 0) -> dict:
    """Apply for one queue item now. submit=None follows RUNNER_MODE."""
    db = SessionLocal()
    try:
        item = db.get(QueueItem, item_id)
        if not item:
            return {"error": "not found"}
        job = item.job
        item.status, item.attempts = "running", item.attempts + 1
        db.commit()
        if not keep_open_minutes and not handoff_minutes:
            open_, why = await still_open(job.apply_url or job.url)
            if not open_:
                _record(db, item, ApplyResult("closed", f"Skipped: {why}"))
                db.commit()
                return {"status": "skipped", "message": why}
        prefs = get_prefs(db)
        m = master(db)
        if submit is None:
            submit = runner_mode(db) == "live"
        if item.mode == "email":
            from launchpad.runner.email_apply import apply_by_email
            status, message = await apply_by_email(db, item, live=submit)
            item.status, item.message = status, message
            item.blocker = "email" if status == "needs_you" else ""
            if status == "applied":
                job.status, job.applied_at, job.applied_via = "applied", utcnow(), "email"
            elif status == "filled_dry_run":
                job.status = "dry_run"
            elif status == "needs_you":
                job.status = "needs_you"
            db.commit()
            return {"status": item.status, "message": item.message}
        resume = resume_for(m, job, prefs)
        try:
            res = await apply_to_job(job_dict(job), m, resume, submit=submit,
                                     cover_pdf_factory=cover_factory(m, job), keep_open_minutes=keep_open_minutes,
                                     handoff_minutes=handoff_minutes)
        except Exception as e:
            logger.exception("apply failed")
            res = ApplyResult("failed", f"{type(e).__name__}: {e}")
        if keep_open_minutes and res.status == "needs_you":
            item.status, item.message = "needs_you", "Opened for you - press 'I submitted it' when done."
            item.screenshot = res.screenshot
        else:
            _record(db, item, res)
        db.commit()
        return {"status": item.status, "message": item.message, "screenshot": bool(item.screenshot)}
    finally:
        db.close()


async def run_due() -> dict | None:
    """Scheduler tick: process the next due auto application, if any."""
    if _lock.locked():
        return None
    from launchpad.browser.agent import profile_lock
    if profile_lock.locked():
        return None                    # the browser is busy (a search or a sign-in): try next minute
    async with _lock:
        db = SessionLocal()
        try:
            from launchpad.runner.planner import due_item
            if not get_prefs(db).get("lanes", {}).get("runner", True):
                return None
            from launchpad.coach.outreach import paused
            if paused(db):
                return None
            item = due_item(db)
            item_id = item.id if item else None
        finally:
            db.close()
        if item_id is None:
            return None
        return await process(item_id)


def mark_submitted(db: Session, item: QueueItem) -> None:
    """You finished an assisted application yourself."""
    item.status = "applied"
    item.message = "You submitted it."
    job = item.job
    job.status, job.applied_at, job.applied_via = "applied", utcnow(), "you"
    log_event(db, "applied", f"You applied: {job.title} at {job.company}", job_id=job.id)


def save_answers(db: Session, item: QueueItem, answers: dict[str, str]) -> None:
    """Your answers to a form's questions go into the answer bank, then the application is retried."""
    from launchpad.coach.profile import get_profile
    prof = get_profile(db)
    m = dict(prof.master or {})
    bank = dict(m.get("answers") or {})
    for q, a in answers.items():
        if q and a and a.strip():
            bank[q.strip()[:300]] = a.strip()[:2000]
    m["answers"] = bank
    prof.master = m
    item.status = "planned"
    item.planned_for = utcnow() + timedelta(minutes=2)
    item.message = "Retrying with your answers"
    item.job.status = "queued"


# ── weekly adaptive budget ───────────────────────────────────────────────────

def adapt_target(db: Session) -> dict:
    """Lower the daily target when the Runner's interview rate falls, raise it when it's good."""
    prefs = get_prefs(db)
    r = prefs["runner"]
    since = utcnow() - timedelta(days=21)
    applied = db.scalar(select(func.count()).select_from(Job).where(
        Job.lane == "runner", Job.applied_at >= since)) or 0
    positive = db.scalar(select(func.count()).select_from(Job).where(
        Job.lane == "runner", Job.applied_at >= since, Job.outcome.in_(("interview", "assessment", "offer")))) or 0
    state = kv_get(db, "runner_target")
    target = int(state.get("target") or r["daily_target"])
    rate = positive / applied if applied else None
    if applied >= 40 and rate is not None:
        if rate < 0.02:
            target = max(int(r["min_daily"]), int(target * 0.8))
        elif rate >= 0.05:
            target = min(int(r["max_daily"]), int(target * 1.1) + 1)
    kv_set(db, "runner_target", {"target": target, "rate": rate, "applied_21d": applied, "positive_21d": positive,
                                 "updated": utcnow().isoformat()})
    log_event(db, "adapt", f"Runner daily target now {target} (21-day interview rate "
                           f"{'n/a' if rate is None else f'{rate:.1%}'} from {applied} applications)")
    db.commit()
    return {"target": target, "rate": rate, "applied": applied}

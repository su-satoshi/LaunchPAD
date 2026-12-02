"""Runner queue: today's plan, items that need you, answers, assisted applications."""
from __future__ import annotations

from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from launchpad.api import serialize as S
from launchpad.db import QueueItem, get_db
from launchpad.util import spawn, utcnow

router = APIRouter(prefix="/runner")


def _item(db: Session, item_id: int) -> QueueItem:
    q = db.get(QueueItem, item_id)
    if not q:
        raise HTTPException(404, "queue item not found")
    return q


@router.get("/queue")
def queue(status: str | None = None, days: int = Query(1, ge=1, le=60), db: Session = Depends(get_db)):
    stmt = select(QueueItem).where(QueueItem.planned_for >= utcnow() - timedelta(days=days))
    if status:
        stmt = stmt.where(QueueItem.status.in_(status.split(",")))
    return [S.queue_item(q) for q in db.scalars(stmt.order_by(QueueItem.planned_for.desc()).limit(500))]


@router.post("/plan")
def plan(db: Session = Depends(get_db)):
    from launchpad.runner.planner import plan_today
    return plan_today(db)


@router.get("/checks")
def human_checks(db: Session = Depends(get_db)):
    """Human check: applications stopped by a CAPTCHA or a sign-in wall, waiting for you."""
    rows = db.scalars(select(QueueItem).where(QueueItem.status.in_(("needs_you", "failed")),
                                              QueueItem.blocker.in_(("captcha", "login")))
                      .order_by(QueueItem.updated_at.desc()).limit(100))
    return [S.queue_item(q) for q in rows]


@router.post("/items/{item_id}/solve")
async def solve(item_id: int, db: Session = Depends(get_db)):
    """Open the application on your screen; once you clear the check, the bot carries on and submits."""
    from launchpad.browser.agent import profile_lock
    from launchpad.runner.worker import process
    q = _item(db, item_id)
    if profile_lock.locked():
        raise HTTPException(409, "The LaunchPAD browser is busy - try again in a minute")
    if q.status in ("running", "applied"):
        raise HTTPException(409, f"item is {q.status}")
    spawn(process(item_id, handoff_minutes=15))
    return {"started": True, "detail": "A Chrome window is opening on your Mac. Clear the check there and the bot "
                                       "carries on by itself (you have 15 minutes)."}


@router.post("/items/{item_id}/run")
async def run_now(item_id: int, db: Session = Depends(get_db)):
    """Apply to this one now (follows RUNNER_MODE)."""
    from launchpad.runner.worker import process
    q = _item(db, item_id)
    if q.status in ("running", "applied"):
        raise HTTPException(409, f"item is {q.status}")
    spawn(process(item_id))
    return {"started": True}


@router.post("/items/{item_id}/open")
async def open_for_you(item_id: int, db: Session = Depends(get_db)):
    """Assisted: open the form in the LaunchPAD Chrome window, prefilled, for you to finish and submit."""
    from launchpad.browser.agent import profile_lock
    from launchpad.runner.worker import process
    q = _item(db, item_id)
    if profile_lock.locked():
        raise HTTPException(409, "The LaunchPAD browser is busy - try again in a minute")
    if q.status == "applied":
        raise HTTPException(409, "already applied")
    spawn(process(item_id, submit=False, keep_open_minutes=25))
    return {"started": True, "detail": "Opening the form in the LaunchPAD Chrome window on your Mac"}


@router.post("/items/{item_id}/submitted")
def submitted(item_id: int, db: Session = Depends(get_db)):
    from launchpad.runner.worker import mark_submitted
    q = _item(db, item_id)
    mark_submitted(db, q)
    db.commit()
    return S.queue_item(q)


@router.post("/items/{item_id}/skip")
def skip(item_id: int, db: Session = Depends(get_db)):
    q = _item(db, item_id)
    q.status, q.message = "skipped", "Skipped by you"
    q.job.status = "skipped"
    db.commit()
    return S.queue_item(q)


@router.post("/items/{item_id}/answers")
def answers(item_id: int, body: dict, db: Session = Depends(get_db)):
    """Your answers to the form's questions: saved to your answer bank, then the application is retried."""
    from launchpad.runner.worker import save_answers
    q = _item(db, item_id)
    given = body.get("answers") or {}
    if not isinstance(given, dict) or not given:
        raise HTTPException(422, "answers must be an object of question -> answer")
    save_answers(db, q, {str(k): str(v) for k, v in given.items()})
    db.commit()
    return S.queue_item(q)


@router.post("/requeue-dry-runs")
def requeue_dry_runs(db: Session = Depends(get_db)):
    """After switching RUNNER_MODE to live: put dry-run jobs back so they're applied for real."""
    n = 0
    for q in db.scalars(select(QueueItem).where(QueueItem.status == "filled_dry_run")):
        q.status = "cancelled"
        if q.job.status == "dry_run":
            q.job.status = "ready"
            n += 1
    db.commit()
    return {"requeued": n}

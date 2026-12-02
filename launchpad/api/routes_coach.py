"""Coach packs, interview prep, outreach approvals, inbox suggestions, reminders."""
from __future__ import annotations

import asyncio

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from launchpad.api import serialize as S
from launchpad.db import InboxItem, Job, Outreach, Pack, Prep, Reminder, SessionLocal, get_db
from launchpad.util import spawn, utcnow

router = APIRouter()


# ── packs ────────────────────────────────────────────────────────────────────

@router.get("/packs")
def packs(status: str | None = None, db: Session = Depends(get_db)):
    stmt = select(Pack).order_by(Pack.created_at.desc())
    if status:
        stmt = stmt.where(Pack.status.in_(status.split(",")))
    return [S.pack(p) for p in db.scalars(stmt.limit(200))]


@router.get("/packs/{pack_id}")
def pack(pack_id: int, db: Session = Depends(get_db)):
    p = db.get(Pack, pack_id)
    if not p:
        raise HTTPException(404, "pack not found")
    return S.pack(p, full=True)


def _build_bg(job_id: int) -> None:
    from launchpad.coach.packs import build_pack
    db = SessionLocal()
    try:
        build_pack(db, job_id)
    finally:
        db.close()


@router.post("/jobs/{job_id}/pack")
async def build(job_id: int, db: Session = Depends(get_db)):
    """Build (or rebuild) a review pack for any job."""
    job = db.get(Job, job_id)
    if not job:
        raise HTTPException(404, "job not found")
    spawn(asyncio.to_thread(_build_bg, job_id))
    return {"started": True}


@router.post("/packs/build-today")
async def build_today():
    from launchpad.coach.packs import build_daily_packs
    spawn(asyncio.to_thread(build_daily_packs))
    return {"started": True}


@router.post("/packs/{pack_id}/applied")
def pack_applied(pack_id: int, db: Session = Depends(get_db)):
    p = db.get(Pack, pack_id)
    if not p:
        raise HTTPException(404, "pack not found")
    p.status = "applied"
    p.job.status, p.job.applied_at, p.job.applied_via = "applied", utcnow(), "you"
    db.commit()
    return S.pack(p)


@router.post("/packs/{pack_id}/dismiss")
def pack_dismiss(pack_id: int, db: Session = Depends(get_db)):
    p = db.get(Pack, pack_id)
    if not p:
        raise HTTPException(404, "pack not found")
    p.status, p.job.status = "dismissed", "skipped"
    db.commit()
    return S.pack(p)


# ── interview prep ───────────────────────────────────────────────────────────

@router.get("/prep")
def preps(db: Session = Depends(get_db)):
    out = []
    for p in db.scalars(select(Prep).order_by(Prep.created_at.desc()).limit(50)):
        j = db.get(Job, p.job_id)
        out.append({"id": p.id, "job": S.job(j), "overview": (p.content or {}).get("overview", "")})
    return out


@router.get("/prep/{job_id}")
def get_prep(job_id: int, db: Session = Depends(get_db)):
    p = db.query(Prep).filter_by(job_id=job_id).first()
    if not p:
        raise HTTPException(404, "no prep yet")
    return {"job": S.job(db.get(Job, job_id)), "content": p.content}


@router.post("/prep/{job_id}")
async def make_prep(job_id: int):
    from launchpad.inbox.sync import prep_in_background
    spawn(asyncio.to_thread(prep_in_background, job_id))
    return {"started": True}


@router.post("/prep/{job_id}/mock")
def mock(job_id: int, body: dict, db: Session = Depends(get_db)):
    from launchpad.coach.prep import mock_turn
    history = body.get("history") or []
    if not isinstance(history, list):
        raise HTTPException(422, "history must be a list")
    return mock_turn(db, job_id, history[-10:], str(body.get("audience") or "hiring manager"))


# ── interview coach ──────────────────────────────────────────────────────────

@router.get("/interview/jobs")
def interview_jobs(db: Session = Depends(get_db)):
    """Roles worth practising for: interviews first, then IT jobs you applied to or have a pack for."""
    from launchpad.db import InterviewSession
    from sqlalchemy import or_
    rows = list(db.scalars(select(Job).where(or_(Job.outcome.in_(("interview", "assessment")),
                                                 (Job.is_it.is_(True)) & (Job.status.in_(("applied", "pack")))))
                           .order_by(Job.outcome.desc(), Job.found_at.desc()).limit(40)))
    preps = {p.job_id for p in db.scalars(select(Prep))}
    out = []
    for j in rows:
        sessions = list(db.scalars(select(InterviewSession).where(InterviewSession.job_id == j.id)
                                   .order_by(InterviewSession.created_at.desc())))
        nxt = db.scalar(select(Reminder).where(Reminder.job_id == j.id, Reminder.kind == "interview",
                                               Reminder.done.is_(False)).order_by(Reminder.due_at))
        out.append({"job": S.job(j), "has_prep": j.id in preps, "sessions": len(sessions),
                    "best_score": max((x.score or 0 for x in sessions), default=None) if sessions else None,
                    "interview_at": S.reminder(nxt)["due_at"] if nxt else None})
    return out


@router.get("/interview/sessions")
def interview_sessions(job_id: int, db: Session = Depends(get_db)):
    from launchpad.db import InterviewSession
    rows = db.scalars(select(InterviewSession).where(InterviewSession.job_id == job_id)
                      .order_by(InterviewSession.created_at.desc()).limit(20))
    return [{"id": x.id, "audience": x.audience, "turns": x.turns, "score": x.score,
             "created_at": S._t(x.created_at)} for x in rows]


@router.post("/interview/sessions")
def interview_start(body: dict, db: Session = Depends(get_db)):
    from launchpad.coach.prep import session_turn
    from launchpad.db import InterviewSession
    job_id = body.get("job_id")
    if not isinstance(job_id, int) or not db.get(Job, job_id):
        raise HTTPException(422, "give a job_id")
    audience = str(body.get("audience") or "hiring manager")[:60]
    s = InterviewSession(job_id=job_id, audience=audience, turns=[])
    db.add(s)
    db.commit()
    return session_turn(db, s.id)


@router.post("/interview/sessions/{sid}/answer")
def interview_answer(sid: int, body: dict, db: Session = Depends(get_db)):
    from launchpad.coach.prep import session_turn
    answer = str(body.get("answer") or "").strip()
    if not answer:
        raise HTTPException(422, "type an answer")
    try:
        return session_turn(db, sid, answer)
    except ValueError as e:
        raise HTTPException(404, str(e)) from e


# ── outreach ─────────────────────────────────────────────────────────────────

@router.get("/outreach")
def outreach(status: str | None = None, db: Session = Depends(get_db)):
    stmt = select(Outreach).order_by(Outreach.created_at.desc())
    if status:
        stmt = stmt.where(Outreach.status.in_(status.split(",")))
    return [S.outreach(o) for o in db.scalars(stmt.limit(300))]


@router.put("/outreach/{oid}")
def edit_outreach(oid: int, body: dict, db: Session = Depends(get_db)):
    o = db.get(Outreach, oid)
    if not o or o.status not in ("draft", "approved", "failed"):
        raise HTTPException(409, "only drafts can be edited")
    for k in ("subject", "body", "target", "target_name"):
        if k in body:
            setattr(o, k, str(body[k])[:20_000])
    o.status = "draft"
    db.commit()
    return S.outreach(o)


def _approve(db: Session, o: Outreach) -> None:
    from datetime import timedelta

    from launchpad.coach.outreach import UNDO_SECONDS, send_after_window
    o.status = "approved"
    o.send_after = utcnow() + timedelta(seconds=UNDO_SECONDS)
    db.commit()
    spawn(send_after_window(o.id))


@router.post("/outreach/{oid}/approve")
async def approve(oid: int, db: Session = Depends(get_db)):
    """You approve: it goes out after a 30-second undo window."""
    o = db.get(Outreach, oid)
    if not o or o.status not in ("draft", "failed", "approved"):
        raise HTTPException(409, "not a draft")
    _approve(db, o)
    return {**S.outreach(o), "undo_seconds": 30}


@router.post("/outreach/approve-batch")
async def approve_batch(body: dict, db: Session = Depends(get_db)):
    """Approve several drafts at once (each still has the undo window)."""
    ids = [i for i in (body.get("ids") or []) if isinstance(i, int)][:50]
    done = []
    for oid in ids:
        o = db.get(Outreach, oid)
        if o and o.status in ("draft", "failed"):
            _approve(db, o)
            done.append(oid)
    return {"approved": done, "undo_seconds": 30}


@router.post("/outreach/undo")
def undo(body: dict, db: Session = Depends(get_db)):
    """Undo approvals still inside their window: they go back to drafts."""
    ids = [i for i in (body.get("ids") or []) if isinstance(i, int)][:50]
    back = []
    for oid in ids:
        o = db.get(Outreach, oid)
        if o and o.status == "approved" and o.send_after and o.send_after > utcnow():
            o.status, o.send_after = "draft", None
            back.append(oid)
    db.commit()
    if ids and not back:
        raise HTTPException(409, "Too late: it has already gone out")
    return {"undone": back}


@router.post("/outreach/{oid}/dismiss")
def dismiss(oid: int, db: Session = Depends(get_db)):
    o = db.get(Outreach, oid)
    if not o:
        raise HTTPException(404, "not found")
    o.status = "dismissed"
    db.commit()
    return S.outreach(o)


@router.post("/outreach/forum-post")
async def forum_post(body: dict):
    from launchpad.coach.outreach import draft_open_to_work
    platform = body.get("platform")
    if platform not in ("reddit", "linkedin", "glassdoor", "x"):
        raise HTTPException(422, "platform must be reddit, linkedin, x or glassdoor")
    target = str(body.get("target") or "").removeprefix("r/").strip()
    if platform == "reddit" and not target.replace("_", "").isalnum():
        raise HTTPException(422, "give a subreddit name")
    try:
        o = await draft_open_to_work(platform, target)
    except ValueError as e:
        raise HTTPException(409, str(e)) from e
    if not o:
        raise HTTPException(502, "couldn't draft the post")
    return S.outreach(o)


@router.post("/outreach/find-referral-threads")
async def find_threads():
    from launchpad.coach.outreach import discover_referral_replies
    return {"drafted": await discover_referral_replies()}


# ── social ───────────────────────────────────────────────────────────────────

@router.get("/social/summary")
def social_summary(db: Session = Depends(get_db)):
    from launchpad.coach.social import summary
    return summary(db)


@router.post("/social/scan/{platform}")
async def social_scan(platform: str):
    from launchpad.coach.social import PLATFORMS, scan_hiring_posts
    if platform not in PLATFORMS:
        raise HTTPException(422, "platform must be reddit, linkedin, x or glassdoor")
    spawn(scan_hiring_posts(platform))
    return {"started": True}


@router.post("/social/check-replies")
async def social_check():
    from launchpad.coach.social import check_replies
    spawn(check_replies())
    return {"started": True}


@router.post("/outreach/{oid}/seen")
def outreach_seen(oid: int, db: Session = Depends(get_db)):
    o = db.get(Outreach, oid)
    if not o:
        raise HTTPException(404, "not found")
    o.replies_seen = o.reply_count or 0
    db.commit()
    return S.outreach(o)


@router.post("/email/cold")
async def cold_email(body: dict):
    from launchpad.coach.social import draft_cold_email
    try:
        o = await draft_cold_email(str(body.get("to") or "").strip(), str(body.get("name") or "").strip(),
                                   str(body.get("company") or "").strip(), str(body.get("purpose") or "").strip(),
                                   body.get("job_id"))
    except ValueError as e:
        raise HTTPException(422, str(e)) from e
    except RuntimeError as e:
        raise HTTPException(502, str(e)) from e
    return S.outreach(o)


# ── inbox & reminders ────────────────────────────────────────────────────────

@router.get("/inbox")
def inbox(db: Session = Depends(get_db)):
    from launchpad.db import kv_get
    rows = db.scalars(select(InboxItem).order_by(InboxItem.received_at.desc()).limit(200))
    return {"items": [S.inbox_item(i) for i in rows], "last_sync": kv_get(db, "inbox_sync").get("last")}


@router.post("/inbox/sync")
async def inbox_sync():
    from launchpad.inbox.sync import sync_inbox
    return await asyncio.to_thread(sync_inbox)


@router.post("/inbox/{iid}/accept")
async def inbox_accept(iid: int, db: Session = Depends(get_db)):
    from launchpad.inbox.sync import accept, prep_in_background
    i = db.get(InboxItem, iid)
    if not i:
        raise HTTPException(404, "not found")
    needs_prep = accept(db, i)
    db.commit()
    if needs_prep:
        spawn(asyncio.to_thread(prep_in_background, needs_prep))
    return S.inbox_item(i)


@router.post("/inbox/{iid}/link")
def inbox_link(iid: int, body: dict, db: Session = Depends(get_db)):
    i = db.get(InboxItem, iid)
    job = db.get(Job, int(body.get("job_id", 0) or 0))
    if not i or not job:
        raise HTTPException(404, "not found")
    i.job_id = job.id
    db.commit()
    return S.inbox_item(i)


@router.post("/inbox/{iid}/dismiss")
def inbox_dismiss(iid: int, db: Session = Depends(get_db)):
    i = db.get(InboxItem, iid)
    if not i:
        raise HTTPException(404, "not found")
    i.status = "dismissed"
    db.commit()
    return S.inbox_item(i)


@router.get("/reminders")
def reminders(db: Session = Depends(get_db)):
    return [S.reminder(r) for r in db.scalars(select(Reminder).where(Reminder.done.is_(False))
                                              .order_by(Reminder.due_at).limit(100))]


@router.post("/reminders/{rid}/done")
def reminder_done(rid: int, db: Session = Depends(get_db)):
    r = db.get(Reminder, rid)
    if not r:
        raise HTTPException(404, "not found")
    r.done = True
    db.commit()
    return S.reminder(r)

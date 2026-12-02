"""
Spreading applications across the day (and the week).

v1 applied to hundreds of jobs in one burst. The planner instead:
  * keeps a daily target per lane (adaptive: it shrinks when the interview rate falls)
  * gives auto applications time slots between your window (default 8am-8pm Melbourne),
    with random gaps and at most N per hour
  * allows at most 1 application per company per day and 3 per company per rolling week
  * puts fresh postings first (posted in the last 48 hours), then by score
  * never pads the day with weak matches: if only 12 good jobs exist, 12 go out
  * sends forms that need you (LinkedIn, Seek, Workday accounts ...) to an evening
    "finish these" list instead, capped per day
"""
from __future__ import annotations

import random
from datetime import datetime, timedelta

from sqlalchemy import and_, func, select
from sqlalchemy.orm import Session

from launchpad.db import Job, QueueItem, kv_get, log_event
from launchpad.discovery.ats import AUTO_APPLY_ATS
from launchpad.pipeline.prefs import get_prefs, lane_on
from launchpad.util import local_now, to_utc_naive, utcnow

ACTIVE = ("planned", "running", "applied", "filled_dry_run", "needs_you")


def daily_target(db: Session, prefs: dict) -> int:
    r = prefs["runner"]
    adaptive = kv_get(db, "runner_target").get("target") if r.get("adaptive", True) else None
    target = int(adaptive or r["daily_target"])
    from launchpad.pipeline.prefs import active_season
    season = active_season(prefs)
    if season:                                  # busy hiring season: apply to more, still within max_daily
        target = round(target * float(season.get("boost", 1)))
    return max(int(r["min_daily"]), min(int(r["max_daily"]), target))


def _day_bounds(now_local: datetime) -> tuple[datetime, datetime]:
    start = now_local.replace(hour=0, minute=0, second=0, microsecond=0)
    return to_utc_naive(start), to_utc_naive(start + timedelta(days=1))


def _company_counts(db: Session, since_utc: datetime) -> dict[str, int]:
    rows = db.execute(
        select(Job.company_key, func.count())
        .join(QueueItem, QueueItem.job_id == Job.id)
        .where(QueueItem.status.in_(ACTIVE), QueueItem.planned_for >= since_utc)
        .group_by(Job.company_key)).all()
    counts = {k: n for k, n in rows}
    applied = db.execute(select(Job.company_key, func.count()).where(
        Job.applied_at >= since_utc, ~Job.id.in_(select(QueueItem.job_id))).group_by(Job.company_key)).all()
    for k, n in applied:
        counts[k] = counts.get(k, 0) + n
    return counts


def _slots(n: int, now_local: datetime, prefs: dict, taken: list[datetime], rng: random.Random) -> list[datetime]:
    """n local times between now and the end of the window, evenly spread with jitter, max_per_hour respected."""
    r = prefs["runner"]
    day = now_local.replace(minute=0, second=0, microsecond=0)
    start = max(now_local + timedelta(minutes=2), day.replace(hour=int(r["window_start"])))
    end = day.replace(hour=int(r["window_end"]))
    if n <= 0 or start >= end:
        return []
    span = (end - start).total_seconds()
    gap = span / n
    per_hour: dict[int, int] = {}
    for t in taken:
        per_hour[t.hour] = per_hour.get(t.hour, 0) + 1
    out: list[datetime] = []
    for i in range(n):
        t = start + timedelta(seconds=gap * i + rng.uniform(0.15, 0.85) * gap)
        tries = 0
        while per_hour.get(t.hour, 0) >= int(r["max_per_hour"]) and t < end and tries < 24:
            t = t.replace(minute=rng.randint(0, 9)) + timedelta(hours=1)
            tries += 1
        if t >= end:
            break
        per_hour[t.hour] = per_hour.get(t.hour, 0) + 1
        out.append(t)
    return sorted(out)


def apply_mode(job: Job) -> str | None:
    """How to apply, from the route found for the job. Job boards are never applied through.
    auto = careers system filled and submitted by LaunchPAD, email = emailed application,
    assisted = company form LaunchPAD prefills and you submit, None = no direct route (not planned)."""
    if job.route == "ats":
        return "auto"
    if job.route == "email":
        return "email"
    if job.route == "site":
        return "assisted"
    if not job.route and job.ats in AUTO_APPLY_ATS and not _board(job.apply_url or job.url):
        return "auto"                      # found straight on a company careers feed
    return None


def _board(url: str) -> bool:
    from launchpad.discovery.route import _is_board
    return _is_board(url)


def plan_today(db: Session, seed: int | None = None) -> dict:
    """Top up today's Runner queue. Safe to call repeatedly (after each search, and each morning)."""
    prefs = get_prefs(db)
    if not lane_on(prefs, "runner"):
        return {"planned": 0, "skipped": "Auto-apply is switched off"}
    r = prefs["runner"]
    now_local = local_now()
    day_start, day_end = _day_bounds(now_local)
    rng = random.Random(seed)

    planned_today = list(db.scalars(select(QueueItem).where(
        QueueItem.planned_for >= day_start, QueueItem.planned_for < day_end, QueueItem.status.in_(ACTIVE))))
    target = daily_target(db, prefs)
    total_left = max(0, target - len(planned_today))
    assisted_today = sum(1 for q in planned_today if q.mode == "assisted")
    assisted_left = min(total_left, max(0, int(r["max_assisted_per_day"]) - assisted_today))
    if total_left == 0:
        return {"planned": 0, "target": target, "already": len(planned_today)}

    week = _company_counts(db, utcnow() - timedelta(days=7))
    today = _company_counts(db, day_start)
    fresh_cut = utcnow() - timedelta(hours=48)
    candidates = list(db.scalars(select(Job).where(Job.lane == "runner", Job.status == "ready")))
    candidates.sort(key=lambda j: (0 if (j.posted_at or j.found_at) >= fresh_cut else 1, -(j.score or 0)))

    chosen_auto: list[Job] = []
    chosen_assisted: list[Job] = []
    for job in candidates:
        if len(chosen_auto) + len(chosen_assisted) >= total_left:
            break
        ck = job.company_key or job.company
        if week.get(ck, 0) >= int(r["company_weekly_cap"]) or today.get(ck, 0) >= int(r["company_daily_cap"]):
            continue
        mode = apply_mode(job)
        if mode is None:
            continue
        if mode in ("auto", "email"):
            chosen_auto.append(job)
        elif len(chosen_assisted) < assisted_left:
            chosen_assisted.append(job)
        else:
            continue
        week[ck] = week.get(ck, 0) + 1
        today[ck] = today.get(ck, 0) + 1

    taken = [q.planned_for for q in planned_today]
    slots = _slots(len(chosen_auto), now_local, prefs, taken, rng)
    for job, t in zip(chosen_auto, slots, strict=False):
        db.add(QueueItem(job_id=job.id, planned_for=to_utc_naive(t), mode=apply_mode(job) or "auto"))
        job.status = "queued"
    evening = now_local.replace(hour=max(int(r["window_end"]) - 3, now_local.hour), minute=0, second=0,
                                microsecond=0)
    for job in chosen_assisted:
        db.add(QueueItem(job_id=job.id, planned_for=to_utc_naive(evening), mode="assisted", status="needs_you",
                         message="On the company's own site, which needs you to press Submit: open it from "
                                 "LaunchPAD (the form is prefilled), check it and submit."))
        job.status = "queued"
    n = min(len(chosen_auto), len(slots)) + len(chosen_assisted)
    if n:
        log_event(db, "plan", f"Planned {min(len(chosen_auto), len(slots))} applications across today "
                              f"and {len(chosen_assisted)} for you to finish this evening (target {target})")
    db.commit()
    return {"planned": n, "auto": min(len(chosen_auto), len(slots)), "assisted": len(chosen_assisted),
            "target": target, "already": len(planned_today)}


def due_item(db: Session) -> QueueItem | None:
    """The next auto application whose time has come (inside today's window)."""
    prefs = get_prefs(db)
    hour = local_now().hour
    if not (int(prefs["runner"]["window_start"]) <= hour < int(prefs["runner"]["window_end"])):
        return None
    return db.scalar(select(QueueItem).where(and_(QueueItem.status == "planned", QueueItem.mode.in_(("auto", "email")),
                                                  QueueItem.planned_for <= utcnow()))
                     .order_by(QueueItem.planned_for).limit(1))


def roll_over(db: Session) -> int:
    """Yesterday's unsent auto items go back to 'ready' so tomorrow's plan can pick them up again."""
    day_start, _ = _day_bounds(local_now())
    n = 0
    for q in db.scalars(select(QueueItem).where(QueueItem.status == "planned", QueueItem.planned_for < day_start)):
        q.status = "cancelled"
        q.message = "not sent in its day - returned to the pool"
        if q.job.status == "queued":
            q.job.status = "ready"
        n += 1
    db.commit()
    return n


def cancel_planned(db: Session) -> int:
    """Auto-apply switched off: everything still planned goes back to the pool."""
    n = 0
    for q in db.scalars(select(QueueItem).where(QueueItem.status == "planned")):
        q.status = "cancelled"
        q.message = "Auto-apply was switched off - returned to the pool"
        if q.job.status == "queued":
            q.job.status = "ready"
        n += 1
    return n

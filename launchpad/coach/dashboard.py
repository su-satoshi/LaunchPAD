"""
The dashboard: one call that pulls the numbers from every section and turns them into a
short list of insights you can act on. All rule-based (no AI cost), recomputed on each load.
"""
from __future__ import annotations

from collections import Counter, defaultdict
from datetime import timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from launchpad.api import serialize as S
from launchpad.coach.costs import cost_report
from launchpad.coach.social import summary as social_summary
from launchpad.db import InboxItem, InterviewSession, Job, Outreach, Pack, QueueItem, Reminder
from launchpad.pipeline.prefs import get_prefs, lane_on
from launchpad.util import local_now, to_local, to_utc_naive, utcnow

GOOD = ("interview", "assessment", "offer")


def _rate(a: int, b: int) -> float | None:
    return round(100 * a / b, 1) if b else None


def dashboard(db: Session) -> dict:
    from launchpad.runner.planner import daily_target
    from launchpad.runner.worker import runner_mode
    prefs = get_prefs(db)
    now = local_now()
    today = to_utc_naive(now.replace(hour=0, minute=0, second=0, microsecond=0))
    d7, d30 = utcnow() - timedelta(days=7), utcnow() - timedelta(days=30)

    # ── today ──
    q_today = list(db.scalars(select(QueueItem).where(QueueItem.planned_for >= today, QueueItem.mode.in_(("auto", "email")))
                              .order_by(QueueItem.planned_for)))
    st = Counter(q.status for q in q_today)
    nxt = next((q for q in q_today if q.status == "planned" and q.planned_for > utcnow()), None)

    # ── applications ──
    applied = list(db.execute(select(Job.applied_at, Job.lane, Job.source, Job.outcome, Job.applied_via)
                              .where(Job.applied_at >= d30)))
    by_day: dict[str, dict] = defaultdict(lambda: {"runner": 0, "coach": 0})
    for r in applied:
        by_day[to_local(r.applied_at).date().isoformat()][r.lane or "runner"] += 1
    days = [(now.date() - timedelta(days=i)).isoformat() for i in range(13, -1, -1)]
    lanes = {}
    for lane in ("runner", "coach"):
        rows = [r for r in applied if r.lane == lane]
        good = sum(1 for r in rows if r.outcome in GOOD)
        lanes[lane] = {"on": lane_on(prefs, lane), "applied_30d": len(rows),
                       "applied_7d": sum(1 for r in rows if r.applied_at >= d7), "interviews_30d": good,
                       "interview_rate": _rate(good, len(rows)),
                       "found_30d": db.scalar(select(func.count()).select_from(Job).where(
                           Job.lane == lane, Job.found_at >= d30)) or 0,
                       "passed_30d": db.scalar(select(func.count()).select_from(Job).where(
                           Job.lane == lane, Job.found_at >= d30, Job.status != "filtered")) or 0}
    src: dict[str, list[int]] = defaultdict(lambda: [0, 0])
    for r in applied:
        src[r.source or "other"][0] += 1
        src[r.source or "other"][1] += 1 if r.outcome in GOOD else 0
    sources = sorted(({"source": k, "applied": a, "interviews": g, "rate": _rate(g, a)} for k, (a, g) in src.items()),
                     key=lambda x: (-(x["rate"] or 0), -x["applied"]))
    outcomes = Counter(db.scalars(select(Job.outcome).where(Job.outcome_at >= d30, Job.outcome != "")))

    # ── human check / waiting ──
    checks = db.scalar(select(func.count()).select_from(QueueItem).where(
        QueueItem.status.in_(("needs_you", "failed")), QueueItem.blocker.in_(("captcha", "login")))) or 0
    waiting = db.scalar(select(func.count()).select_from(QueueItem).where(QueueItem.status == "needs_you")) or 0
    reasons = Counter(db.scalars(select(Job.filter_reason).where(Job.found_at >= d30, Job.status == "filtered")))

    # ── IT packs ──
    packs = Counter(db.scalars(select(Pack.status).where(Pack.created_at >= d30)))

    # ── social + email ──
    social = social_summary(db)
    gm = social.pop("gmail")
    inbox = Counter(db.scalars(select(InboxItem.category).where(InboxItem.received_at >= d30)))
    drafts = db.scalar(select(func.count()).select_from(Outreach).where(Outreach.status == "draft")) or 0

    # ── interview coach ──
    sessions = list(db.scalars(select(InterviewSession).where(InterviewSession.created_at >= d30)))
    scored = [s.score for s in sessions if s.score is not None]
    upcoming = [S.reminder(r) for r in db.scalars(select(Reminder).where(
        Reminder.done.is_(False), Reminder.kind == "interview", Reminder.due_at >= utcnow() - timedelta(hours=2))
        .order_by(Reminder.due_at).limit(5))]

    costs = cost_report(db)

    # opportunities: hiring signals, graduate programs, agencies, busy season
    from launchpad.coach.agencies import due as agency_due
    from launchpad.coach.grads import window
    from launchpad.coach.outreach import paused
    from launchpad.db import Agency, GradProgram, Signal
    from launchpad.pipeline.prefs import active_season
    sig_new = list(db.scalars(select(Signal).where(Signal.status.in_(("new", "drafted", "watching")),
                                                   Signal.created_at >= d7).order_by(Signal.score.desc())))
    grads_soon = []
    for p in db.scalars(select(GradProgram).where(GradProgram.status != "hidden")):
        w = window(p)
        if w.get("state") == "open" or (w.get("days") is not None and w["days"] <= 120):
            grads_soon.append({"id": p.id, "name": p.name, "state": w["state"], "days": w.get("days"),
                               "opens": w.get("opens"), "closes": w.get("closes")})
    grads_soon.sort(key=lambda x: (x["state"] != "open", x["days"] or 0))
    agencies_due = [a.name for a in db.scalars(select(Agency).where(Agency.enabled.is_(True))) if agency_due(a)]
    season = active_season(prefs)

    data = {
        "mode": runner_mode(db),
        "lanes": lanes,
        "today": {"target": daily_target(db, prefs), "planned": len(q_today), "sent": st["applied"],
                  "filled_test": st["filled_dry_run"], "waiting": st["needs_you"], "running": st["running"],
                  "next_at": S._t(nxt.planned_for) if nxt else None,
                  "next_job": f"{nxt.job.title}, {nxt.job.company}" if nxt else None},
        "series": [{"day": d, **by_day.get(d, {"runner": 0, "coach": 0})} for d in days],
        "sources": sources[:8],
        "outcomes": dict(outcomes),
        "checks": checks, "waiting": waiting,
        "filtered_top": [{"reason": r, "n": n} for r, n in reasons.most_common(5)],
        "packs": {"ready": db.scalar(select(func.count()).select_from(Pack).where(Pack.status == "ready")) or 0,
                  "applied_30d": packs["applied"], "built_30d": sum(packs.values())},
        "social": social,
        "email": {"cold_sent": gm["sent"], "cold_replied": gm["replied"], "reply_rate": gm["reply_rate"],
                  "drafts": gm["drafts"], "inbox_pending": db.scalar(select(func.count()).select_from(InboxItem)
                                                                     .where(InboxItem.status == "pending")) or 0,
                  "categories": dict(inbox)},
        "drafts": drafts,
        "coach": {"sessions_30d": len(sessions), "avg_score": round(sum(scored) / len(scored), 1) if scored else None,
                  "upcoming": upcoming},
        "costs": {"month": costs["month"], "unit": costs["unit"], "top": costs["by_group"][:3]},
        "signals": {"week": len(sig_new), "drafted": sum(1 for x in sig_new if x.status == "drafted"),
                    "open": db.scalar(select(func.count()).select_from(Signal).where(
                        Signal.status.in_(("new", "drafted")))) or 0,
                    "top": [{"id": x.id, "company": x.company, "kind": x.kind, "score": x.score} for x in sig_new[:3]]},
        "grads": grads_soon[:5],
        "agencies_due": agencies_due,
        "season": season["name"] if season else None,
        "paused": paused(db),
    }
    data["insights"] = insights(data)
    return data


def insights(d: dict) -> list[dict]:
    """Short, specific, ranked. tone: act (do something), good, watch, info."""
    out: list[dict] = []

    def add(tone: str, text: str, href: str = "", weight: int = 0):
        out.append({"tone": tone, "text": text, "href": href, "w": weight})

    if d.get("paused"):
        add("act", "Everything is paused: no applications, posts or emails are going out.", "/", 110)
    for g in d.get("grads", [])[:2]:
        if g["state"] == "open":
            add("act", f"{g['name']} is open, closing in {g['days']} days.", "/grads", 92)
        elif g["days"] is not None and g["days"] <= 14:
            add("act", f"{g['name']} opens in {g['days']} days. Your application is being prepared.", "/grads", 75)
    if d.get("signals", {}).get("drafted"):
        n = d["signals"]["drafted"]
        add("act", f"{n} compan{'ies look' if n > 1 else 'y looks'} set to hire. Cold emails are drafted.", "/signals", 68)
    if d.get("agencies_due"):
        add("act", f"Time to update your profile with {', '.join(d['agencies_due'][:3])}.", "/agencies", 40)
    if d.get("season"):
        add("good", f"{d['season']} season: the daily target is raised and seasonal searches are on.",
            "/settings?tab=preferences", 20)
    if d["checks"]:
        add("act", f"{d['checks']} application{'s are' if d['checks'] > 1 else ' is'} stuck on a CAPTCHA or sign-in. "
                   "Solve them so the bot can finish.", "/checks", 100)
    if d["mode"] != "live" and d["today"]["filled_test"]:
        add("act", f"Test mode filled {d['today']['filled_test']} forms today without sending. Switch to live when "
                   "they look right.", "/settings?tab=connections", 80)
    new_replies = sum(v["new_replies"] for v in d["social"].values())
    if new_replies:
        add("act", f"{new_replies} new repl{'ies' if new_replies > 1 else 'y'} on your social posts. Answers are "
                   "drafted.", "/social", 90)
    if d["drafts"]:
        add("act", f"{d['drafts']} message{'s' if d['drafts'] > 1 else ''} waiting for your approval.", "/social", 60)
    if d["packs"]["ready"]:
        add("act", f"{d['packs']['ready']} IT job{'s' if d['packs']['ready'] > 1 else ''} ready: resume and letter "
                   "written, you apply.", "/coach", 70)
    if d["coach"]["upcoming"]:
        r = d["coach"]["upcoming"][0]
        add("act", f"Interview coming up: {r['note'].removeprefix('Interview: ')}. Practise with the coach.",
            "/interview", 95)

    r_rate, c_rate = d["lanes"]["runner"]["interview_rate"], d["lanes"]["coach"]["interview_rate"]
    if r_rate is not None and c_rate is not None and d["lanes"]["runner"]["applied_30d"] >= 10 \
            and d["lanes"]["coach"]["applied_30d"] >= 3:
        if c_rate > r_rate * 2:
            add("good", f"Tailored IT applications land interviews {c_rate}% of the time vs {r_rate}% for auto-apply. "
                        "Raise the IT jobs per day.", "/settings?tab=preferences", 50)
        elif r_rate > c_rate and c_rate == 0:
            add("watch", "No interviews from IT applications yet. Check the gaps on each IT job and the interview "
                         "coach's study list.", "/coach", 40)
    best = next((s for s in d["sources"] if s["applied"] >= 5 and (s["rate"] or 0) > 0), None)
    if best:
        add("good", f"{best['source'].title()} gives the best interview rate ({best['rate']}% from {best['applied']} "
                    "applications).", "/jobs", 30)
    dead = [s for s in d["sources"] if s["applied"] >= 15 and not s["interviews"]]
    if dead:
        add("watch", f"{dead[0]['source'].title()}: {dead[0]['applied']} applications, no interviews yet.", "/jobs", 25)
    if d["filtered_top"]:
        f = d["filtered_top"][0]
        add("info", f"Most common reason jobs were left out: {f['reason']} ({f['n']} this month).",
            "/settings?tab=preferences", 10)
    for p, v in d["social"].items():
        if v["sent"] >= 5 and v["reply_rate"] is not None:
            add("good" if v["reply_rate"] >= 20 else "info",
                f"{p.title()}: {v['reply_rate']}% of your posts and replies got an answer ({v['sent']} sent).",
                "/social", 15)
    e = d["email"]
    if e["cold_sent"] >= 3:
        add("good" if (e["reply_rate"] or 0) >= 15 else "info",
            f"Cold emails: {e['cold_replied']} of {e['cold_sent']} got a reply.", "/inbox?tab=cold", 15)
    if e["inbox_pending"]:
        add("act", f"{e['inbox_pending']} job email{'s' if e['inbox_pending'] > 1 else ''} to confirm "
                   "(interview, rejection or offer).", "/inbox", 65)
    m = d["costs"]["month"]
    if not m["on_track"]:
        add("watch", f"AI spend is heading for ${m['projected']:.0f} this month against your ${m['cap']:.0f} cap.",
            "/costs", 45)
    elif m["spent"]:
        u = d["costs"]["unit"]
        if u["per_interview"]:
            add("info", f"Each interview has cost about ${u['per_interview']:.2f} in AI this month.", "/costs", 5)
    if d["coach"]["avg_score"] is not None and d["coach"]["avg_score"] < 3:
        add("watch", f"Practice answers average {d['coach']['avg_score']}/5. Use the STAR hints in the coach.",
            "/interview", 35)
    for lane, name, href in (("runner", "Auto-apply", "/applications"), ("coach", "IT jobs", "/coach")):
        if not d["lanes"][lane]["on"]:
            add("info", f"{name} is switched off.", href, 1)
    out.sort(key=lambda x: -x["w"])
    return [{k: v for k, v in x.items() if k != "w"} for x in out[:8]]

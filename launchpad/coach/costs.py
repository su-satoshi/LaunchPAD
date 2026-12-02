"""
Cost tracking: what LaunchPAD spends on AI, where, and what you get for it.

  month      spend so far, the cap, and a straight-line projection to month end
  daily      spend per day for the last 30 days
  by_task    what each kind of work costs (scoring, resumes, letters, social, coach)
  by_model   fast / write / deep model split
  unit       cost per application sent, per IT pack, per interview landed
"""
from __future__ import annotations

import calendar
from collections import defaultdict
from datetime import timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from launchpad.ai.client import month_spend
from launchpad.config import get_settings
from launchpad.db import AIUsage, Job, Outreach, Pack
from launchpad.util import local_now, to_local, to_utc_naive, utcnow

# what each AI task is, in words the dashboard can show
TASK_GROUPS = {
    "Job scoring": ("job_scoring", "score", "prefilter"),
    "Resumes and letters": ("coach_tailor", "cover_letter", "coach_review", "tailor", "humanize", "quick_cover",
                            "coach_fit", "ats"),
    "Form answers": ("form_answer", "answers", "question"),
    "Social and email": ("forum_post", "forum_reply", "social", "follow_up", "outreach", "cold_email", "referral",
                         "reply_check", "hiring_scan"),
    "Interview coach": ("interview_prep", "mock_interview"),
    "Email sorting": ("inbox_classify",),
    "Profile": ("profile", "optimise", "build_profile"),
}


def group_of(task: str) -> str:
    t = task.lower()
    for name, keys in TASK_GROUPS.items():
        if any(k in t for k in keys):
            return name
    return "Other"


def _tier(model: str) -> str:
    s = get_settings()
    m = model.lower()
    if m == s.model_fast.lower() or "haiku" in m:
        return "Fast (Haiku)"
    if m == s.model_deep.lower() or "opus" in m:
        return "Deep (Opus)"
    return "Writing (Sonnet)"


def cost_report(db: Session) -> dict:
    s = get_settings()
    now = local_now()
    month_start = to_utc_naive(now.replace(day=1, hour=0, minute=0, second=0, microsecond=0))
    spent = month_spend(db)
    days_in_month = calendar.monthrange(now.year, now.month)[1]
    elapsed = max(3.0, (now.day - 1) + now.hour / 24)   # too noisy to project from the first day or two
    projected = spent / elapsed * days_in_month

    since = utcnow() - timedelta(days=30)
    rows = list(db.execute(select(AIUsage.created_at, AIUsage.task, AIUsage.model, AIUsage.cost_usd,
                                  AIUsage.input_tokens, AIUsage.output_tokens, AIUsage.cache_read, AIUsage.batch)
                           .where(AIUsage.created_at >= since)))
    daily: dict[str, float] = defaultdict(float)
    for r in rows:
        daily[to_local(r.created_at).date().isoformat()] += r.cost_usd
    days = [(now.date() - timedelta(days=i)).isoformat() for i in range(29, -1, -1)]

    month_rows = [r for r in rows if r.created_at >= month_start]
    by_group: dict[str, dict] = defaultdict(lambda: {"usd": 0.0, "calls": 0})
    by_task: dict[str, dict] = defaultdict(lambda: {"usd": 0.0, "calls": 0})
    by_model: dict[str, float] = defaultdict(float)
    cached = total_in = 0
    batch_calls = 0
    for r in month_rows:
        g = by_group[group_of(r.task)]
        g["usd"] += r.cost_usd
        g["calls"] += 1
        t = by_task[r.task]
        t["usd"] += r.cost_usd
        t["calls"] += 1
        by_model[_tier(r.model)] += r.cost_usd
        cached += r.cache_read or 0
        total_in += (r.input_tokens or 0) + (r.cache_read or 0)
        batch_calls += 1 if r.batch else 0

    applied = db.scalar(select(func.count()).select_from(Job).where(Job.applied_at >= month_start)) or 0
    packs = db.scalar(select(func.count()).select_from(Pack).where(Pack.created_at >= month_start)) or 0
    interviews = db.scalar(select(func.count()).select_from(Job).where(
        Job.outcome_at >= month_start, Job.outcome.in_(("interview", "assessment", "offer")))) or 0
    posts = db.scalar(select(func.count()).select_from(Outreach).where(
        Outreach.sent_at >= month_start, Outreach.status.in_(("sent", "posted")))) or 0

    def per(n: int) -> float | None:
        return round(spent / n, 3) if n else None

    return {
        "month": {"spent": round(spent, 4), "cap": s.ai_monthly_budget_usd, "projected": round(projected, 2),
                  "left": round(max(0.0, s.ai_monthly_budget_usd - spent), 2),
                  "pct": round(100 * spent / s.ai_monthly_budget_usd, 1) if s.ai_monthly_budget_usd else 0,
                  "days_left": days_in_month - now.day,
                  "on_track": projected <= s.ai_monthly_budget_usd},
        "daily": [{"day": d, "usd": round(daily.get(d, 0.0), 4)} for d in days],
        "by_group": sorted(({"name": k, **{kk: round(vv, 4) if isinstance(vv, float) else vv
                                           for kk, vv in v.items()}} for k, v in by_group.items()),
                           key=lambda x: -x["usd"]),
        "by_task": sorted(({"task": k, **{kk: round(vv, 4) if isinstance(vv, float) else vv
                                          for kk, vv in v.items()}} for k, v in by_task.items()),
                          key=lambda x: -x["usd"]),
        "by_model": [{"name": k, "usd": round(v, 4)} for k, v in sorted(by_model.items(), key=lambda x: -x[1])],
        "unit": {"per_application": per(applied), "per_pack": per(packs), "per_interview": per(interviews),
                 "per_message": per(posts), "applied": applied, "packs": packs, "interviews": interviews,
                 "messages": posts},
        "savings": {"cache_share": round(100 * cached / total_in, 1) if total_in else 0,
                    "batch_share": round(100 * batch_calls / len(month_rows), 1) if month_rows else 0},
        "calls": len(month_rows),
    }

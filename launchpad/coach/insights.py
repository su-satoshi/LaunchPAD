"""
What the market is asking for, from the IT ads LaunchPAD has seen - not generic lists.

  certs   how often each certification is named in Melbourne IT ads you've matched,
          with rough cost / study time so you can pick the cheapest high-value one
  gaps    skills the scorer most often found missing from your profile
  funnel  found -> passed rules -> worth applying -> applied -> interview, per lane and source
  cost    AI spend this month by task
"""
from __future__ import annotations

import re
from collections import Counter
from datetime import timedelta

from sqlalchemy import case, func, select
from sqlalchemy.orm import Session

from launchpad.ai.client import month_spend
from launchpad.config import get_settings
from launchpad.db import AIUsage, Job
from launchpad.util import local_now, to_utc_naive, utcnow

# name -> (patterns, typical cost note, typical study time). Costs change: check before you book.
CERTS: dict[str, tuple[str, str, str]] = {
    "CompTIA Security+": (r"security\s*\+|sec\+|comptia security", "exam fee in the hundreds of AUD", "6-10 weeks"),
    "ISC2 Certified in Cybersecurity (CC)": (r"\bisc2 cc\b|certified in cybersecurity|\(cc\)",
                                             "low cost; ISC2 has run free-training offers", "3-5 weeks"),
    "CompTIA A+": (r"comptia a\+|\ba\+ cert", "two exams", "6-8 weeks"),
    "CompTIA Network+": (r"network\s*\+", "one exam", "6-8 weeks"),
    "CompTIA CySA+": (r"cysa\+|cybersecurity analyst\+", "one exam", "8-12 weeks"),
    "Microsoft SC-900": (r"\bsc-?900\b", "low cost; often discounted via Microsoft events", "1-2 weeks"),
    "Microsoft SC-200": (r"\bsc-?200\b", "one exam", "6-8 weeks"),
    "Microsoft AZ-900": (r"\baz-?900\b", "low cost", "1-2 weeks"),
    "Microsoft AZ-104 / AZ-500": (r"\baz-?(?:104|500)\b", "one exam", "8-12 weeks"),
    "AWS Cloud Practitioner": (r"cloud practitioner|\bclf-?c0\d\b", "low cost", "2-4 weeks"),
    "Google Cybersecurity Certificate": (r"google cyber\s*security", "subscription based", "3-6 months part-time"),
    "Cisco CCNA": (r"\bccna\b", "one exam", "3-4 months"),
    "ITIL 4 Foundation": (r"\bitil\b", "one exam", "2-3 weeks"),
    "CEH": (r"\bceh\b|certified ethical hacker", "expensive", "2-3 months"),
    "OSCP": (r"\boscp\b", "expensive", "3-6 months"),
    "eJPT": (r"\bejpt\b", "low-moderate", "1-2 months"),
    "Splunk Core Certified User": (r"splunk (?:core )?certified", "low cost", "2-4 weeks"),
    "CISSP": (r"\bcissp\b", "expensive; needs 5 years' experience", "n/a at entry level"),
    "ISO 27001 (Foundation / Lead Implementer)": (r"iso\s*27001", "varies", "1-4 weeks"),
    "Essential Eight / ASD knowledge": (r"essential (?:eight|8)", "free (ASD publications)", "1-2 weeks"),
    "Police check / WWCC": (r"police check|working with children", "low cost", "days"),
}
_COMPILED = {k: re.compile(v[0], re.I) for k, v in CERTS.items()}


def cert_demand(db: Session, days: int = 60) -> list[dict]:
    since = utcnow() - timedelta(days=days)
    jobs = list(db.scalars(select(Job.description).where(Job.is_it.is_(True), Job.found_at >= since,
                                                         Job.status.notin_(("filtered",)))))
    total = len(jobs)
    counts = Counter()
    for text in jobs:
        for name, rx in _COMPILED.items():
            if rx.search(text or ""):
                counts[name] += 1
    out = [{"cert": name, "ads": n, "share": round(n / total, 3) if total else 0, "cost": CERTS[name][1],
            "study_time": CERTS[name][2]} for name, n in counts.most_common()]
    return out


def skill_gaps(db: Session, days: int = 60, top: int = 20) -> list[dict]:
    since = utcnow() - timedelta(days=days)
    c = Counter()
    for detail in db.scalars(select(Job.score_detail).where(Job.is_it.is_(True), Job.found_at >= since,
                                                            Job.score.isnot(None))):
        for s in (detail or {}).get("skills_missing") or []:
            if isinstance(s, str) and 1 < len(s) < 60:
                c[s.strip().lower()] += 1
    return [{"skill": s, "ads": n} for s, n in c.most_common(top)]


def funnel(db: Session, days: int = 30) -> dict:
    since = utcnow() - timedelta(days=days)
    out = {}
    for lane in ("runner", "coach"):
        base = select(func.count()).select_from(Job).where(Job.lane == lane, Job.found_at >= since)
        out[lane] = {
            "found": db.scalar(base) or 0,
            "passed_rules": db.scalar(base.where(Job.status != "filtered")) or 0,
            "worth_applying": db.scalar(base.where(Job.score >= 0.5)) or 0,
            "applied": db.scalar(select(func.count()).select_from(Job).where(Job.lane == lane,
                                                                             Job.applied_at >= since)) or 0,
            "interviews": db.scalar(select(func.count()).select_from(Job).where(
                Job.lane == lane, Job.applied_at >= since, Job.outcome.in_(("interview", "assessment", "offer"))))
            or 0,
        }
    rows = db.execute(select(Job.source, func.count(), func.count(Job.applied_at),
                             func.sum(case((Job.outcome.in_(("interview", "assessment", "offer")), 1), else_=0)))
                      .where(Job.found_at >= since).group_by(Job.source)).all()
    out["by_source"] = [{"source": s, "found": f, "applied": a, "interviews": int(i or 0)} for s, f, a, i in rows]
    filtered = db.execute(select(Job.filter_reason, func.count()).where(Job.found_at >= since,
                                                                        Job.status == "filtered")
                          .group_by(Job.filter_reason).order_by(func.count().desc()).limit(8)).all()
    out["top_filter_reasons"] = [{"reason": r, "count": n} for r, n in filtered]
    return out


def cost(db: Session) -> dict:
    start = to_utc_naive(local_now().replace(day=1, hour=0, minute=0, second=0, microsecond=0))
    rows = db.execute(select(AIUsage.task, func.count(), func.sum(AIUsage.cost_usd))
                      .where(AIUsage.created_at >= start).group_by(AIUsage.task)
                      .order_by(func.sum(AIUsage.cost_usd).desc())).all()
    today = to_utc_naive(local_now().replace(hour=0, minute=0, second=0, microsecond=0))
    return {"month_usd": round(month_spend(db), 4), "budget_usd": get_settings().ai_monthly_budget_usd,
            "today_usd": round(float(db.scalar(select(func.coalesce(func.sum(AIUsage.cost_usd), 0))
                                               .where(AIUsage.created_at >= today)) or 0), 4),
            "by_task": [{"task": t, "calls": n, "usd": round(float(u or 0), 4)} for t, n, u in rows]}

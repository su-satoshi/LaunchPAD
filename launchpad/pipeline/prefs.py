"""
Your preferences (stored as one JSON document, edited in Settings).

Two lanes:
  runner  - part-time / casual roles that aren't IT-centric, plus IT volunteer roles.
            The Runner applies to these for you, paced across the day.
  coach   - IT roles (part-time, casual, full-time, grad programs, internships).
            The Coach prepares a review pack; you apply yourself.

Categories decide the lane: a job is put in the first enabled category whose
title words match. `titles` are matched against job titles; `queries` are what
gets typed into job-board searches.
"""
from __future__ import annotations

import copy
from typing import Any

from sqlalchemy.orm import Session

from launchpad.db import Preferences

DEFAULT_PREFS: dict[str, Any] = {
    # The two on/off switches: Auto-apply (part-time / casual, non-IT) and IT jobs (Coach).
    "lanes": {"runner": True, "coach": True},
    "locations": ["melbourne", "vic", "victoria"],
    "remote_ok": True,
    "exclude_keywords": ["commission only", "door to door", "door-to-door", "cold calling", "mlm"],
    "pay": {
        "min_hourly_non_it": 30.0,        # Runner roles must reach this
        "min_hourly_it": 0.0,             # IT roles: 0 = no floor
        "max_hourly": 0.0,                # 0 = no ceiling; above it a role is left out (filters out senior roles)
        "casual_unknown_pay_ok": True,    # casual award rates already clear $30/hr with loading
        "part_time_unknown_pay_ok": True, # unknown pay is kept and flagged, never assumed high
        "hours_per_year": 1976,           # to turn an annual salary into an hourly estimate
    },
    "runner": {
        "daily_target": 40, "min_daily": 15, "max_daily": 50,
        "window_start": 8, "window_end": 20,          # local hours applications go out
        "max_per_hour": 6,
        "company_weekly_cap": 3, "company_daily_cap": 1,
        "max_assisted_per_day": 15,                   # forms you finish yourself (LinkedIn, Seek, Workday)
        "max_job_age_days": 14,
        "min_score": 0.55,
        "max_years_required": 3,                      # drop ads that clearly require more experience
        "adaptive": True,                             # weekly: lower or raise the target from interview rate
        "job_types": ["casual", "part_time", "volunteer"],
    },
    "coach": {
        "daily_packs": 8,
        "min_score": 0.6,
        "max_years_required": 2,
        "max_job_age_days": 21,
        "job_types": ["casual", "part_time", "full_time", "contract", "internship", "graduate", "volunteer"],
        "levels": "intern, graduate, entry level or junior; skip roles asking for 3+ years",
    },
    "forums": {
        "subreddits": [],                  # e.g. ["MelbourneJobs"] - rules are read before every post
        "min_days_between_posts": 21,
    },
    # Social: find hiring posts, draft replies and referral posts, track replies.
    # Autopilot posts without asking, per site, up to daily_cap. Off by default: LinkedIn and X
    # suspend accounts they think are automated.
    "social": {
        "platforms": {"reddit": True, "linkedin": True, "x": True, "glassdoor": False},
        "autopilot": {"reddit": False, "linkedin": False, "x": False, "glassdoor": False},
        "daily_cap": {"reddit": 4, "linkedin": 3, "x": 5, "glassdoor": 2},
        "search_terms": ["hiring melbourne", "we're hiring cyber security graduate", "hiring IT support melbourne",
                         "casual hiring melbourne"],
        "scan_every_hours": 6,
    },
    "categories": [
        {"key": "it", "label": "IT and cybersecurity", "lane": "coach", "enabled": True, "variant": "it",
         "titles": ["soc analyst", "security analyst", "cyber security", "cybersecurity", "information security",
                    "infosec", "it support", "service desk", "help desk", "helpdesk", "desktop support",
                    "system administrator", "systems administrator", "sysadmin", "network administrator",
                    "network engineer", "penetration tester", "vulnerability", "grc", "technical support",
                    "it technician", "it officer", "it analyst", "cloud support", "security engineer",
                    "incident response", "threat", "devsecops", "it graduate", "it intern", "cyber"],
         "queries": ["cyber security graduate", "SOC analyst", "IT support", "service desk analyst",
                     "security analyst junior", "IT intern"]},
        {"key": "retail", "label": "Retail and customer service", "lane": "runner", "enabled": True,
         "variant": "retail",
         "titles": ["retail assistant", "sales assistant", "customer service", "team member", "store associate",
                    "checkout", "shop assistant", "customer experience", "store team", "sales associate",
                    "retail sales", "visual merchandiser", "online fulfilment", "personal shopper", "cashier"],
         "queries": ["casual retail assistant", "part time customer service", "casual team member"]},
        {"key": "hospitality", "label": "Hospitality", "lane": "runner", "enabled": True, "variant": "retail",
         "titles": ["barista", "waiter", "waitress", "kitchen hand", "food and beverage", "front of house",
                    "all rounder", "bartender", "bar attendant", "café", "cafe", "host"],
         "queries": ["casual barista", "casual front of house"]},
        {"key": "warehouse", "label": "Warehouse and logistics", "lane": "runner", "enabled": True,
         "variant": "warehouse",
         "titles": ["warehouse", "picker", "packer", "storeperson", "order picker", "dispatch", "cold storage",
                    "despatch", "inventory", "stock replenishment", "night fill", "nightfill"],
         "queries": ["casual warehouse", "casual picker packer"]},
        {"key": "data_annotation", "label": "Data annotation and AI training", "lane": "runner", "enabled": True,
         "variant": "annotation",
         "titles": ["data annotation", "data annotator", "ai trainer", "data labeling", "data labelling", "rater",
                    "ai data", "search evaluator", "content reviewer", "annotation", "transcription"],
         "queries": ["data annotation", "AI trainer part time"]},
        {"key": "design", "label": "Graphic and UI/UX design", "lane": "runner", "enabled": True,
         "variant": "design",
         "titles": ["graphic designer", "ui designer", "ux designer", "ui/ux", "ux/ui", "visual designer",
                    "junior designer", "design assistant", "web designer", "digital designer", "content designer",
                    "product designer"],
         "queries": ["part time graphic designer", "casual graphic designer", "junior UI UX designer"]},
    ],
}


def _merge(base: dict, override: dict) -> dict:
    out = copy.deepcopy(base)
    for k, v in (override or {}).items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = _merge(out[k], v)
        else:
            out[k] = v
    return out


def get_prefs(db: Session) -> dict[str, Any]:
    row = db.get(Preferences, 1)
    return _merge(DEFAULT_PREFS, row.data if row else {})


def save_prefs(db: Session, data: dict[str, Any]) -> dict[str, Any]:
    row = db.get(Preferences, 1)
    merged = _merge(DEFAULT_PREFS, data)
    if row:
        row.data = merged
    else:
        db.add(Preferences(id=1, data=merged))
    db.commit()
    return merged


def lane_on(prefs: dict, lane: str) -> bool:
    return bool(prefs.get("lanes", {}).get(lane, True))


def enabled_categories(prefs: dict, lane: str | None = None) -> list[dict]:
    """Enabled categories, leaving out any whose lane is switched off."""
    return [c for c in prefs["categories"] if c.get("enabled", True) and lane_on(prefs, c["lane"])
            and (lane is None or c["lane"] == lane)]

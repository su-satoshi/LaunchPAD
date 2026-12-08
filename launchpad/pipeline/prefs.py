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
        # When the only way to apply is by email: send it without asking (live mode only, within the
        # daily email limit). Off = each application email waits in Email for your approval.
        "email_without_asking": False,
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
    # Busy hiring seasons for casual work: during each window the daily Auto-apply target is multiplied by
    # boost (still capped at max_daily) and the extra searches run. MM-DD, every year.
    "seasons": [
        {"name": "Christmas casuals", "start": "09-15", "end": "11-30", "boost": 1.25, "enabled": True,
         "queries": ["christmas casual", "seasonal casual retail", "christmas casual warehouse"]},
        {"name": "Boxing Day and January sales", "start": "12-01", "end": "12-22", "boost": 1.1, "enabled": True,
         "queries": ["casual retail summer", "boxing day casual"]},
        {"name": "Back to school", "start": "01-05", "end": "01-31", "boost": 1.1, "enabled": True,
         "queries": ["casual retail back to school"]},
        {"name": "End-of-financial-year stocktake", "start": "05-20", "end": "06-30", "boost": 1.2, "enabled": True,
         "queries": ["stocktake casual", "stock count casual", "inventory counter casual"]},
    ],
    # Hiring signals from the news (funding, new offices, acquisitions, expansions)
    "signals": {"enabled": True, "min_score": 7, "queries": [
        "Melbourne startup raises funding when:14d", "Melbourne company opens new office when:14d",
        "cyber security company Melbourne expands when:14d",
        "Victoria new warehouse distribution centre jobs when:14d", "Australian tech company Series A when:14d",
        "Melbourne acquires company when:14d"]},
    "grads": {"remind_days": 14},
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
    # Groups are checked in order and the first matching title wins, so specific groups come first.
    "categories": [
        {"key": "cyber", "label": "Cyber security (SOC, analyst, GRC)", "lane": "coach", "enabled": True,
         "variant": "it",
         "titles": ["soc analyst", "security operations", "security analyst", "cyber security", "cybersecurity",
                    "information security", "infosec", "grc", "governance risk", "security engineer",
                    "incident response", "threat", "vulnerability", "penetration tester", "pentester",
                    "devsecops", "cyber graduate", "security graduate", "security intern", "cyber intern",
                    "identity and access", "iam analyst", "security consultant", "detection engineer",
                    "soc", "security operations analyst", "cyber analyst", "siem", "blue team", "detection",
                    "risk analyst", "compliance analyst", "intelligence analyst"],
         "queries": ["cyber security graduate", "SOC analyst", "junior security analyst", "cyber security intern",
                     "GRC analyst graduate", "security operations centre"]},
        {"key": "it_support", "label": "IT support and service desk", "lane": "coach", "enabled": True,
         "variant": "it",
         "titles": ["it support", "service desk", "help desk", "helpdesk", "desktop support", "technical support",
                    "it technician", "it officer", "it analyst", "end user support", "field technician",
                    "it graduate", "it intern", "it trainee", "support engineer", "level 1", "l1 support",
                    "ict support", "ict officer", "ict technician", "it coordinator", "it administrator", "desktop engineer", "endpoint", "end user", "service support analyst", "support analyst", "deskside", "technology assistant", "it assistant",
                    "product support", "support representative", "service operations", "telecommunications technician", "technology graduate"],
         "queries": ["IT support", "service desk analyst", "help desk", "IT graduate", "desktop support"]},
        {"key": "infra", "label": "Systems, networks and cloud", "lane": "coach", "enabled": True, "variant": "it",
         "titles": ["system administrator", "systems administrator", "sysadmin", "network administrator",
                    "network engineer", "network technician", "cloud support", "cloud engineer", "noc engineer",
                    "infrastructure engineer", "systems engineer", "microsoft 365", "azure administrator",
                    "ict engineer", "systems analyst", "infrastructure", "noc", "network support", "business systems", "systems support", "it operations"],
         "queries": ["junior system administrator", "graduate network engineer", "cloud support associate",
                     "NOC analyst"]},
        {"key": "supermarket", "label": "Supermarket and night fill", "lane": "runner", "enabled": True,
         "variant": "retail",
         "titles": ["night fill", "nightfill", "store team member", "team member", "stock replenishment",
                    "online shopper", "personal shopper", "online fulfilment", "checkout", "cashier",
                    "deli", "produce assistant", "grocery",
                    "bakery assistant", "online personal shopper"],
         "queries": ["casual night fill", "casual team member supermarket", "casual online shopper"]},
        {"key": "retail", "label": "Retail sales", "lane": "runner", "enabled": True, "variant": "retail",
         "titles": ["retail assistant", "sales assistant", "store associate", "shop assistant", "sales associate",
                    "retail sales", "visual merchandiser", "retail team member", "store assistant",
                    "client advisor", "client adviser", "retail associate", "sales consultant", "store team", "brand ambassador", "promotions", "in store sampling", "instore sampling", "merchandiser", "pharmacy assistant"],
         "queries": ["casual retail assistant", "part time sales assistant", "casual visual merchandiser"]},
        {"key": "customer_service", "label": "Customer service and call centre", "lane": "runner", "enabled": True,
         "variant": "retail",
         "titles": ["customer service", "customer experience", "customer support", "contact centre",
                    "call centre", "customer care", "receptionist", "front desk", "client service",
                    "guest services", "booking officer", "administration assistant", "admin assistant", "office assistant", "concierge"],
         "queries": ["part time customer service", "casual customer service", "casual receptionist"]},
        {"key": "hospitality", "label": "Cafes and hospitality", "lane": "runner", "enabled": True,
         "variant": "retail",
         "titles": ["barista", "waiter", "waitress", "kitchen hand", "food and beverage", "front of house",
                    "all rounder", "bartender", "bar attendant", "café", "cafe", "host", "food runner",
                    "cook", "chef", "kitchen", "sandwich", "food prep", "crew member", "housekeeper", "housekeeping", "room attendant", "cleaner", "event staff", "bar staff", "dishwasher", "catering"],
         "queries": ["casual barista", "casual front of house", "casual all rounder cafe"]},
        {"key": "warehouse", "label": "Warehouse and cold storage", "lane": "runner", "enabled": True,
         "variant": "warehouse",
         "titles": ["warehouse", "picker", "packer", "storeperson", "store person", "order picker", "dispatch",
                    "despatch", "cold storage", "freezer", "inventory", "forklift", "logistics assistant",
                    "storeman", "storewoman", "pick pack", "pick packer", "labourer", "factory hand", "process worker", "unloader", "container unloading", "forklift driver", "delivery driver", "picking", "fulfilment", "fulfillment", "stock handler", "warehouse assistant"],
         "queries": ["casual warehouse", "casual picker packer", "casual cold storage", "casual storeperson"]},
        {"key": "data_annotation", "label": "Data annotation and AI training", "lane": "runner", "enabled": True,
         "variant": "annotation",
         "titles": ["data annotation", "data annotator", "ai trainer", "data labeling", "data labelling", "rater",
                    "ai data", "search evaluator", "content reviewer", "annotation", "transcription",
                    "prompt writer", "ai tutor"],
         "queries": ["data annotation", "AI trainer part time", "AI tutor remote"]},
        {"key": "graphic_design", "label": "Graphic design", "lane": "runner", "enabled": True, "variant": "design",
         "titles": ["graphic designer", "visual designer", "junior designer", "design assistant", "digital designer",
                    "content designer", "brand designer", "marketing designer", "social media designer"],
         "queries": ["part time graphic designer", "casual graphic designer", "junior digital designer"]},
        {"key": "uiux", "label": "UI/UX and web design", "lane": "runner", "enabled": True, "variant": "design",
         "titles": ["ui designer", "ux designer", "ui/ux", "ux/ui", "web designer", "product designer",
                    "interaction designer", "ux researcher"],
         "queries": ["junior UI UX designer", "part time web designer", "UX designer internship"]},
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


PREFS_VERSION = 2
_OLD_KEYS = {"it": "it_support", "design": "graphic_design"}      # groups renamed when they were split


def _upgrade(stored: dict) -> dict:
    """Bring saved job groups up to date: split old broad groups, add new groups and new default titles.
    Your own extra titles and your on/off choices are kept."""
    if (stored or {}).get("_version", 1) >= PREFS_VERSION or "categories" not in (stored or {}):
        return stored
    old = {c.get("key"): c for c in stored.get("categories", []) if isinstance(c, dict)}
    defaults = {c["key"]: c for c in DEFAULT_PREFS["categories"]}
    known_titles = {t for c in DEFAULT_PREFS["categories"] for t in c["titles"]}
    cats = []
    for key, d in defaults.items():
        c = copy.deepcopy(d)
        mine = old.get(key) or next((old[o] for o, n in _OLD_KEYS.items() if n == key and o in old), None)
        if mine:
            c["enabled"] = mine.get("enabled", True)
            c["titles"] += [t for t in mine.get("titles", []) if t not in c["titles"] and t not in known_titles]
            c["queries"] += [q for q in mine.get("queries", []) if q not in c["queries"]]
        cats.append(c)
    for key, c in old.items():                       # groups you made yourself stay as they are
        if key not in defaults and key not in _OLD_KEYS:
            cats.append(c)
    return {**stored, "categories": cats, "_version": PREFS_VERSION}


def get_prefs(db: Session) -> dict[str, Any]:
    row = db.get(Preferences, 1)
    data = row.data if row else {}
    up = _upgrade(data)
    if row and up is not data:
        row.data = up
        db.commit()
    return _merge(DEFAULT_PREFS, up)


def save_prefs(db: Session, data: dict[str, Any]) -> dict[str, Any]:
    row = db.get(Preferences, 1)
    merged = _merge(DEFAULT_PREFS, {**data, "_version": PREFS_VERSION})
    if row:
        row.data = merged
    else:
        db.add(Preferences(id=1, data=merged))
    db.commit()
    return merged


def active_season(prefs: dict, today=None) -> dict | None:
    """The busy hiring season today falls in, if any (windows can cross the new year)."""
    from launchpad.util import local_now
    d = (today or local_now().date()).strftime("%m-%d")
    for s in prefs.get("seasons") or []:
        if not s.get("enabled", True):
            continue
        a, b = s.get("start", ""), s.get("end", "")
        if (a <= d <= b) if a <= b else (d >= a or d <= b):
            return s
    return None


def lane_on(prefs: dict, lane: str) -> bool:
    return bool(prefs.get("lanes", {}).get(lane, True))


def enabled_categories(prefs: dict, lane: str | None = None) -> list[dict]:
    """Enabled categories, leaving out any whose lane is switched off."""
    return [c for c in prefs["categories"] if c.get("enabled", True) and lane_on(prefs, c["lane"])
            and (lane is None or c["lane"] == lane)]

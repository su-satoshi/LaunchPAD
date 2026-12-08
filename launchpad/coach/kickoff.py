"""
"Optimise and start applying": one button in Settings > Profile.

  1. if a resume is uploaded and the profile is empty, build the profile from it
  2. optimise: a tighter summary for IT and for casual roles, skills ordered by what Melbourne ads ask for,
     job-ad keywords you genuinely have - facts only, nothing invented. The old profile is kept for undo.
  3. switch on the lanes you want, then search -> plan today's applications -> prepare IT packs
Progress is kept in KV "kickoff" so the page can show each step.
"""
from __future__ import annotations

import asyncio
import json
import logging

from launchpad.ai import ask_json
from launchpad.coach.humanize import humanize
from launchpad.coach.profile import build_from_resume, get_profile, is_ready, master
from launchpad.db import SessionLocal, kv_get, kv_set, log_event
from launchpad.pipeline.prefs import get_prefs, save_prefs
from launchpad.util import utcnow

logger = logging.getLogger(__name__)

OPTIMISE_PROMPT = """Improve this candidate profile for job applications in Melbourne. Two audiences: IT / cyber security
entry-level roles, and casual / part-time roles (retail, hospitality, warehouse, design).
Rules: change wording only. Never add a skill, employer, date, number, certificate or result that isn't already in the
profile. Keep every fact.
Return JSON:
{{"summary": "3 sentences, general",
 "variant_summaries": {{"it": "3 sentences for IT / security roles", "retail": "2-3 sentences for customer-facing roles",
                       "warehouse": "2 sentences", "design": "2-3 sentences", "annotation": "2 sentences"}},
 "skills_order": ["the existing skills, most in-demand first"],
 "bullet_rewrites": [{{"role_index": 0, "bullets": ["same facts, stronger verbs, results first"]}}],
 "keywords": ["ATS keywords the profile genuinely supports"],
 "notes": ["what you changed, in plain words"]}}

PROFILE:
{profile}"""

STEPS = ["profile", "optimise", "lanes", "search", "plan", "packs"]


def _set(stage: str, state: str, detail: str = "") -> None:
    db = SessionLocal()
    try:
        k = kv_get(db, "kickoff")
        steps = k.get("steps") or {s: {"state": "waiting"} for s in STEPS}
        steps[stage] = {"state": state, "detail": detail[:300]}
        running = any(v["state"] == "running" for v in steps.values())
        kv_set(db, "kickoff", {"steps": steps, "running": running, "updated": utcnow().isoformat(),
                               "started": k.get("started") or utcnow().isoformat()})
        db.commit()
    finally:
        db.close()


def optimise_profile() -> dict:
    db = SessionLocal()
    try:
        row = get_profile(db)
        m = master(db)
        data = ask_json("optimise_profile", OPTIMISE_PROMPT.format(profile=json.dumps(m, ensure_ascii=False)[:14000]),
                        tier="write", max_tokens=4000, temperature=0.2)
        if not isinstance(data, dict):
            return {"changed": False}
        kv_set(db, "profile_backup", {"master": m, "at": utcnow().isoformat()})
        new = dict(m)
        sample = m.get("writing_sample", "")
        if data.get("summary"):
            new["summary"] = humanize(str(data["summary"]), "resume summary", sample)
        vs = data.get("variant_summaries")
        if isinstance(vs, dict):
            new["variant_summaries"] = {k: str(v) for k, v in vs.items() if v}
        order = [s for s in data.get("skills_order", []) if isinstance(s, str)]
        have = list(m.get("skills") or [])
        if order and have and all(isinstance(s, str) for s in have):
            low = {s.lower(): s for s in have}
            ranked = [low[s.lower()] for s in order if s.lower() in low]
            new["skills"] = ranked + [s for s in have if s not in ranked]
        exp = list(new.get("experience") or [])
        for rw in data.get("bullet_rewrites", []) or []:
            try:
                i = int(rw.get("role_index"))
                bullets = [str(b) for b in rw.get("bullets", []) if b]
            except (TypeError, ValueError, AttributeError):
                continue
            if 0 <= i < len(exp) and isinstance(exp[i], dict) and bullets and \
                    len(bullets) <= len(exp[i].get("bullets") or []) + 1:
                exp[i] = {**exp[i], "bullets": bullets}
        new["experience"] = exp
        if data.get("keywords"):
            new["keywords"] = [str(k) for k in data["keywords"]][:40]
        new["_updated"] = utcnow().isoformat()
        row.master = new
        log_event(db, "profile", "Profile optimised (the previous version is kept - Undo in Settings)")
        db.commit()
        return {"changed": True, "notes": data.get("notes", [])}
    finally:
        db.close()


def undo_optimise() -> bool:
    db = SessionLocal()
    try:
        b = kv_get(db, "profile_backup")
        if not b.get("master"):
            return False
        get_profile(db).master = b["master"]
        kv_set(db, "profile_backup", {})
        db.commit()
        return True
    finally:
        db.close()


async def kickoff(runner: bool = True, coach: bool = True) -> None:
    db = SessionLocal()
    try:
        kv_set(db, "kickoff", {"steps": {s: {"state": "waiting"} for s in STEPS}, "running": True,
                               "started": utcnow().isoformat()})
        db.commit()
        row = get_profile(db)
        need_build = not is_ready(master(db)) and bool(row.resume_text)
        resume_text, existing = row.resume_text, master(db)
    finally:
        db.close()
    try:
        _set("profile", "running")
        if need_build:
            m = await asyncio.to_thread(build_from_resume, resume_text, existing)
            db = SessionLocal()
            try:
                m["_updated"] = utcnow().isoformat()
                get_profile(db).master = m
                db.commit()
            finally:
                db.close()
        db = SessionLocal()
        try:
            ready = is_ready(master(db))
        finally:
            db.close()
        if not ready:
            _set("profile", "failed", "Add your name, email and experience (or upload a resume) first")
            return
        _set("profile", "done", "built from your resume" if need_build else "")

        _set("optimise", "running")
        try:                                       # nice to have: never stops the search
            res = await asyncio.to_thread(optimise_profile)
            _set("optimise", "done", "; ".join(res.get("notes", [])[:3]) if res.get("changed") else "no changes needed")
        except Exception as e:  # noqa: BLE001
            _set("optimise", "failed", f"{e}. Skipped; the rest carries on.")

        _set("lanes", "running")
        db = SessionLocal()
        try:
            prefs = get_prefs(db)
            save_prefs(db, {**prefs, "lanes": {"runner": runner, "coach": coach}})
        finally:
            db.close()
        _set("lanes", "done", ", ".join(n for n, on in (("Auto-apply", runner), ("IT jobs", coach)) if on) or "none")

        _set("search", "running")
        from launchpad.pipeline.run import run_search
        found = await run_search(manual=True)
        _set("search", "done", f"{(found or {}).get('new', 0)} new jobs" if isinstance(found, dict) else "")

        _set("plan", "running")
        from launchpad.runner.planner import plan_today
        db = SessionLocal()
        try:
            plan = plan_today(db)
        finally:
            db.close()
        _set("plan", "done", f"{plan.get('planned', 0)} applications planned today" if runner else "Auto-apply off")

        _set("packs", "running")
        if coach:
            from launchpad.coach.packs import build_daily_packs
            try:
                packs = await asyncio.to_thread(build_daily_packs)
                _set("packs", "done", f"{(packs or {}).get('built', 0)} IT jobs prepared")
            except Exception as e:  # noqa: BLE001
                _set("packs", "failed", str(e))
        else:
            _set("packs", "done", "IT jobs off")
    except Exception as e:
        logger.exception("kickoff failed")
        db = SessionLocal()
        try:
            steps = kv_get(db, "kickoff").get("steps", {})
        finally:
            db.close()
        stage = next((s for s in STEPS if steps.get(s, {}).get("state") == "running"), "search")
        _set(stage, "failed", str(e))

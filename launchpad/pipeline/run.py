"""
One search cycle:

  1. each enabled directory x its queries  -> raw listings
  2. normalise + dedupe (same ad on three boards is stored once)
  3. prefilter on listing data (free)       -> most jobs stop here
  4. fetch the full ad only for survivors, clean it (posting_guard)
  5. full filter: job type, pay, lane        -> 'to_score'
  6. AI scoring (direct, or Batch API at half price)

Searching is spread out: each run visits a rotating slice of the queries, so no
board sees a burst and the day's results keep arriving fresh.
"""
from __future__ import annotations

import asyncio
import logging
import re
from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from launchpad.db import Directory, Job, SessionLocal, kv_get, kv_set, log_event
from launchpad.discovery.ats import AUTO_APPLY_ATS, detect_ats, fetch_detail, vendor_of
from launchpad.discovery.base import RawJob, http_client
from launchpad.discovery.sources import fetch_directory
from launchpad.pipeline.filter import full_filter, prefilter
from launchpad.pipeline.normalize import company_key, detect_job_type, job_key, parse_pay
from launchpad.pipeline.prefs import enabled_categories, get_prefs
from launchpad.security.posting_guard import scan_posting
from launchpad.security.urls import is_public_url, safe_http_url
from launchpad.util import utcnow

logger = logging.getLogger(__name__)
_lock = asyncio.Lock()
_status: dict = {"running": False, "stage": "", "started_at": None, "last": None}

QUERIES_PER_DIRECTORY_PER_RUN = 3
LOCATION = "Melbourne, VIC"


def search_status() -> dict:
    return dict(_status)


def _queries_for(d: Directory, prefs: dict) -> list[str]:
    if d.config.get("queries"):
        return list(d.config["queries"])
    if d.kind == "ats" or d.config.get("fixed"):
        return [""]                                  # whole careers feed / fixed page
    qs: list[str] = []
    for cat in enabled_categories(prefs):
        if cat["lane"] in (d.lanes or ["runner", "coach"]):
            qs += cat.get("queries", [])
    from launchpad.pipeline.prefs import active_season, lane_on
    season = active_season(prefs)
    if season and "runner" in (d.lanes or ["runner"]) and lane_on(prefs, "runner"):
        qs = list(season.get("queries") or []) + qs          # seasonal searches first
    return qs


def _rotate(db: Session, d: Directory, queries: list[str]) -> list[str]:
    """Take the next slice of queries for this directory (round robin across runs)."""
    if len(queries) <= QUERIES_PER_DIRECTORY_PER_RUN:
        return queries
    state = kv_get(db, "query_rotation")
    start = int(state.get(str(d.id), 0)) % len(queries)
    picked = [queries[(start + i) % len(queries)] for i in range(QUERIES_PER_DIRECTORY_PER_RUN)]
    state[str(d.id)] = start + QUERIES_PER_DIRECTORY_PER_RUN
    kv_set(db, "query_rotation", state)
    return picked


def _store(db: Session, d: Directory, raw: RawJob, prefs: dict) -> Job | None:
    url = safe_http_url(raw.url)
    if not url or not raw.title:
        return None
    key = job_key(raw.company, raw.title, raw.location)
    existing = db.scalar(select(Job).where(Job.key == key))
    if existing:
        # Prefer the copy you can apply to directly (an ATS link beats a job-board link)
        if raw.company_site and not existing.company_site:
            existing.company_site = (safe_http_url(raw.company_site) or "")[:300]
        if raw.ats and not existing.ats:
            existing.ats, existing.apply_url, existing.directory_id = raw.ats, raw.apply_url or url, d.id
        return None
    apply_url = safe_http_url(raw.apply_url) or url
    ats = raw.ats or (detect_ats(apply_url) or {}).get("ats", "") or vendor_of(apply_url)
    job = Job(key=key, source=d.name, directory_id=d.id, url=url, apply_url=apply_url, ats=ats,
              title=raw.title.strip()[:300], company=(raw.company or "Unknown").strip()[:200],
              company_key=company_key(raw.company), location=(raw.location or "").strip()[:200],
              description=raw.description or "", posted_at=raw.posted_at,
              company_site=(safe_http_url(raw.company_site) or "")[:300])
    job.job_type = detect_job_type(raw.title, raw.job_type_hint, "")
    pay = parse_pay(f"{raw.pay_text} {raw.title}", prefs["pay"]["hours_per_year"])
    job.pay_min, job.pay_max, job.pay_period, job.pay_hourly = pay.min, pay.max, pay.period, pay.hourly
    job.score_detail = {"detail_ref": raw.detail_ref} if raw.detail_ref else {}
    reason = prefilter(job, prefs)
    job.status, job.filter_reason = ("filtered", reason) if reason else ("to_hydrate", "")
    db.add(job)
    db.flush()          # so the next listing in this batch sees it (dedupe)
    return job


async def _hydrate(job: Job, client) -> None:
    """Fetch the full ad when the listing only had a summary, then clean it."""
    ref = (job.score_detail or {}).get("detail_ref") or {}
    text, hint = job.description or "", ""
    try:
        if ref.get("kind") in ("smartrecruiters", "workday"):
            text, hint = await fetch_detail(ref, client)
        elif len(text) < 400 and await is_public_url(job.url):
            r = await client.get(job.url, headers={"Accept": "text/html"})
            if r.status_code < 400 and await is_public_url(str(r.url)):
                text = r.text[:400_000]
    except Exception as e:
        logger.debug(f"hydrate failed for {job.url}: {e}")
    scan = scan_posting(text)
    job.description = scan.text
    job.safety_flags = scan.flags
    if hint and not job.job_type:
        job.job_type = detect_job_type(job.title, hint, "")
    job.score_detail = {}


async def run_search(directory_ids: list[int] | None = None) -> dict:
    """Run one search cycle. Concurrent calls are skipped."""
    if _lock.locked():
        return {"skipped": "a search is already running"}
    async with _lock:
        _status.update(running=True, stage="searching", started_at=utcnow().isoformat())
        totals = {"found": 0, "new": 0, "filtered": 0, "to_score": 0, "errors": []}
        db = SessionLocal()
        try:
            prefs = get_prefs(db)
            q = select(Directory).where(Directory.enabled.is_(True), Directory.mode != "off",
                                        Directory.kind != "platform")
            if directory_ids:
                q = q.where(Directory.id.in_(directory_ids))
            for d in db.scalars(q):
                queries = _rotate(db, d, _queries_for(d, prefs))
                count, err = 0, ""
                for query in queries:
                    _status["stage"] = f"{d.name}: {query or 'all openings'}"
                    try:
                        raws = await fetch_directory(d.kind, d.config, d.name, query, LOCATION)
                    except Exception as e:
                        err = f"{type(e).__name__}: {str(e)[:200]}"
                        logger.warning(f"{d.name} '{query}' failed: {err}")
                        continue
                    for raw in raws:
                        totals["found"] += 1
                        job = _store(db, d, raw, prefs)
                        if job:
                            count += 1
                            totals["new"] += 1
                            if job.status == "filtered":
                                totals["filtered"] += 1
                    db.commit()
                    await asyncio.sleep(2)               # gentle on every site
                d.last_run_at, d.last_count, d.last_error = utcnow(), count, err
                if err:
                    totals["errors"].append(f"{d.name}: {err}")
                db.commit()

            _status["stage"] = "reading full ads"
            todo = list(db.scalars(select(Job).where(Job.status == "to_hydrate").limit(300)))
            async with http_client() as client:
                sem = asyncio.Semaphore(4)

                async def one(j: Job):
                    async with sem:
                        await _hydrate(j, client)

                await asyncio.gather(*(one(j) for j in todo))
            for j in todo:
                reason = full_filter(j, prefs)
                if reason:
                    j.status, j.filter_reason = "filtered", reason
                    totals["filtered"] += 1
                else:
                    j.status = "to_score"
                    totals["to_score"] += 1
                    if j.lane == "runner" and j.ats in AUTO_APPLY_ATS:
                        j.score_detail = {**(j.score_detail or {}), "auto_apply": True}
            db.commit()

            _status["stage"] = "scoring"
            from launchpad.pipeline.score import score_pending
            try:
                totals["score"] = score_pending(db)
            except Exception as e:
                totals["errors"].append(f"scoring: {e}")
            _status["stage"] = "finding where to apply (company sites and emails)"
            from launchpad.discovery.route import resolve_pending
            try:
                totals["routes"] = await resolve_pending(db)
            except Exception as e:
                totals["errors"].append(f"routes: {e}")
            log_event(db, "search", f"Search: {totals['new']} new, {totals['to_score']} worth scoring, "
                                    f"{totals['filtered']} filtered out by rules", **{k: v for k, v in totals.items()
                                                                                      if k != "errors"})
            db.commit()
            _status["last"] = totals
            return totals
        finally:
            db.close()
            _status.update(running=False, stage="")


def expire_stale(db: Session) -> int:
    """Jobs past their lane's age limit that you haven't acted on are expired."""
    prefs = get_prefs(db)
    n = 0
    for lane in ("runner", "coach"):
        cutoff = utcnow() - timedelta(days=prefs[lane]["max_job_age_days"])
        for j in db.scalars(select(Job).where(Job.lane == lane, Job.status.in_(("ready", "to_score")))):
            ref = j.posted_at or j.found_at
            if ref and ref < cutoff:
                j.status, j.filter_reason = "expired", "too old"
                n += 1
    db.commit()
    return n


async def still_open(url: str) -> tuple[bool, str]:
    """Re-check a posting right before applying: (open?, reason)."""
    if not await is_public_url(url):
        return False, "link is not a public web address"
    try:
        async with http_client(15) as client:
            r = await client.get(url, headers={"Accept": "text/html"})
    except Exception:
        return True, "could not check (site unreachable) - trying anyway"
    if r.status_code in (404, 410):
        return False, f"posting removed (HTTP {r.status_code})"
    from launchpad.pipeline.rules import closed_reason
    text = re.sub(r"<script.*?</script>|<style.*?</style>", " ", r.text[:400_000], flags=re.S | re.I)
    reason = closed_reason(re.sub(r"<[^>]+>", " ", text))
    if reason:
        return False, reason
    return True, ""

"""
Source adapters by directory kind:

  jobspy   LinkedIn / Indeed through python-jobspy (the only v1 source that delivered)
  seek     Seek's search pages read directly (discovery/seek.py, no browser)
  ats      a company's public careers feed (discovery/ats.py)
  browser  any job board's search page, read in the LaunchPAD Chrome profile
           (Seek, Prosple, GradConnection, Jora, volunteer boards ...)
  platform one-time sign-ups (data-annotation platforms); never searched

Each adapter returns RawJob objects; pipeline/run.py does the rest.
"""
from __future__ import annotations

import asyncio
import logging
import math
from datetime import date, datetime
from urllib.parse import quote_plus

from pydantic import BaseModel, Field

from launchpad.discovery.ats import detect_ats, fetch_ats
from launchpad.discovery.base import RawJob
from launchpad.security.urls import safe_http_url

logger = logging.getLogger(__name__)


def _clean(v) -> str:
    if v is None:
        return ""
    if isinstance(v, float) and math.isnan(v):
        return ""
    s = str(v).strip()
    return "" if s.lower() in ("nan", "none", "nat") else s


def _date(v) -> datetime | None:
    if isinstance(v, datetime):
        return v.replace(tzinfo=None)
    if isinstance(v, date):
        return datetime(v.year, v.month, v.day)
    return None


# ── jobspy ───────────────────────────────────────────────────────────────────

def jobspy_search(site: str, query: str, location: str, results: int = 25, hours_old: int = 72) -> list[RawJob]:
    from jobspy import scrape_jobs
    df = scrape_jobs(site_name=[site], search_term=query, location=location, results_wanted=results,
                     hours_old=hours_old, country_indeed="Australia",
                     linkedin_fetch_description=(site == "linkedin"))
    out: list[RawJob] = []
    for _, row in df.iterrows():
        url = _clean(row.get("job_url"))
        if not safe_http_url(url):
            continue
        lo, hi, interval = _clean(row.get("min_amount")), _clean(row.get("max_amount")), _clean(row.get("interval"))
        pay = ""
        if lo:
            per = {"hourly": "per hour", "yearly": "per year", "monthly": "per month"}.get(interval, interval)
            pay = f"${lo}" + (f" - ${hi}" if hi and hi != lo else "") + f" {per}"
        out.append(RawJob(title=_clean(row.get("title")), company=_clean(row.get("company")) or "Unknown",
                          url=url, apply_url=_clean(row.get("job_url_direct")) or url,
                          location=_clean(row.get("location")), description=_clean(row.get("description")),
                          posted_at=_date(row.get("date_posted")), job_type_hint=_clean(row.get("job_type")),
                          pay_text=pay, remote=bool(row.get("is_remote")) if _clean(row.get("is_remote")) else False,
                          company_site=safe_http_url(_clean(row.get("company_url_direct"))) or ""))
    return out


# ── browser (any job board search page) ──────────────────────────────────────

class _Listing(BaseModel):
    title: str
    company: str = ""
    location: str = ""
    url: str = ""
    job_type: str = ""
    pay: str = ""
    posted: str = Field(default="", description="as shown, e.g. '2d ago'")
    summary: str = ""


class _Listings(BaseModel):
    jobs: list[_Listing] = Field(default_factory=list)


async def browser_search(cfg: dict, query: str) -> list[RawJob]:
    """Open a board's search URL in the LaunchPAD profile and read the job cards on page 1."""
    from launchpad.browser.agent import BrowserAgent
    template = cfg.get("search_url", "")
    url = template.replace("{q}", quote_plus(query)).replace("{slug}", "-".join(query.lower().split()))
    if not safe_http_url(url):
        raise ValueError("search_url is not a valid http(s) URL template")
    async with BrowserAgent(headless=True, use_stagehand=cfg.get("stagehand", False)) as agent:
        await agent.goto(url)
        data = await agent.extract(
            "List every job listing card on this search results page: title, company, location, the link to the "
            "job (absolute URL), job type (casual / part time / full time / internship / graduate / volunteer) if "
            "shown, pay if shown, how long ago it was posted, and a one-line summary. Skip ads and promoted "
            "courses. Return an empty list if there are no job cards.", _Listings)
    out: list[RawJob] = []
    for j in (data.jobs if data else []):
        link = safe_http_url(j.url)
        if not link or not j.title:
            continue
        out.append(RawJob(title=j.title, company=j.company or "Unknown", url=link, apply_url=link,
                          location=j.location, description=j.summary, job_type_hint=j.job_type, pay_text=j.pay,
                          posted_at=_relative_posted(j.posted), detail_ref={"kind": "page", "url": link}))
    return out


def _relative_posted(text: str) -> datetime | None:
    import re
    from datetime import timedelta

    from launchpad.util import utcnow
    t = (text or "").lower()
    if not t:
        return None
    if any(w in t for w in ("just", "today", "new", "hour", "minute")):
        return utcnow()
    m = re.search(r"(\d+)\s*(d|day|w|week|mo|month)", t)
    if not m:
        return None
    n, unit = int(m.group(1)), m.group(2)
    days = n * (30 if unit.startswith("mo") else 7 if unit.startswith("w") else 1)
    return utcnow() - timedelta(days=days)


# ── dispatcher ───────────────────────────────────────────────────────────────

async def fetch_directory(kind: str, cfg: dict, name: str, query: str, location: str) -> list[RawJob]:
    if kind == "jobspy":
        jobs = await asyncio.to_thread(jobspy_search, cfg.get("site", "linkedin"), query, location,
                                       int(cfg.get("results", 25)), int(cfg.get("hours_old", 72)))
        from launchpad.discovery.ats import vendor_of
        for j in jobs:
            if j.apply_url != j.url:
                j.ats = (detect_ats(j.apply_url) or {}).get("ats") or vendor_of(j.apply_url)
        return jobs
    if kind == "ats":
        return await fetch_ats(cfg, name, query)
    if kind == "seek":
        from launchpad.discovery.seek import seek_search
        return await seek_search(query, cfg.get("location", "melbourne"), int(cfg.get("daterange", 7)),
                                 int(cfg.get("max_pages", 2)))
    if kind == "browser":
        return await browser_search(cfg, query)
    return []

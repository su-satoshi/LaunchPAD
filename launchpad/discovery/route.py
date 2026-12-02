"""
Where to actually apply. Job boards (LinkedIn, Seek, Indeed, Jora) are only used to FIND
jobs; LaunchPAD applies on the employer's own careers system, or by email.

For each job, in order:
  1. the ad's own "apply on company site" link (jobspy gives LinkedIn / Indeed direct links)
  2. the company's careers system found by name: Greenhouse, Lever, Ashby, SmartRecruiters and
     Workable all have public job lists, so a matching title there is a direct route
  3. the company website (from the board, or links / email domains in the ad): its careers page
     is read for a careers-system link or a careers / jobs / hr email address
  4. an email address published in the ad

Result on the job:
  route = "ats"   a careers system LaunchPAD fills and submits itself
          "site"  the company's own form (Workday, PageUp, ...): LaunchPAD prefills, you submit
          "email" apply by email (cover note + resume attached)
          "none"  no direct way found - the job is listed for you, not applied to

What was learnt about a company is cached (KV "company_routes"), so each company is looked up once.
"""
from __future__ import annotations

import asyncio
import difflib
import logging
import re
from urllib.parse import urljoin

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from launchpad.db import Job, kv_get, kv_set
from launchpad.discovery.ats import AUTO_APPLY_ATS, detect_ats, fetch_ats, vendor_of
from launchpad.discovery.base import http_client
from launchpad.pipeline.normalize import company_key
from launchpad.security.urls import hostname, is_public_url, safe_http_url, valid_email

logger = logging.getLogger(__name__)

BOARDS = {"seek", "linkedin", "indeed", "jora"}
BOARD_HOSTS = ("seek.com.au", "seek.com", "linkedin.com", "indeed.com", "jora.com", "lnkd.in")
NOT_COMPANY = BOARD_HOSTS + ("facebook.com", "instagram.com", "twitter.com", "x.com", "youtube.com", "google.com",
                             "bit.ly", "glassdoor.com", "glassdoor.com.au", "apple.com", "microsoft.com")
FREE_MAIL = ("gmail.com", "outlook.com", "hotmail.com", "yahoo.com", "icloud.com", "live.com", "bigpond.com")
JOB_MAILBOX = re.compile(r"^(careers?|jobs?|recruit(ment|ing)?|hr|talent|people|hiring|apply|employment)[._-]?", re.I)
_EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
_URL = re.compile(r"https?://[^\s\"'<>)]+")
_SUFFIX = re.compile(r"\b(pty|ltd|limited|inc|llc|group|holdings|australia|aus|au|co|company|corporation|corp|"
                     r"the|services|solutions)\b\.?", re.I)
PROBE = ("greenhouse", "lever", "ashby", "smartrecruiters", "workable")


def _is_board(url: str) -> bool:
    v = vendor_of(url)
    return v in BOARDS or any((hostname(url) or "").endswith(h) for h in BOARD_HOSTS)


def slugs(company: str) -> list[str]:
    """Likely careers-system ids for a company name: 'Seed Co Pty Ltd' -> seedco, seed-co, seed."""
    name = company.lower().replace("&", " and ")
    full = re.findall(r"[a-z0-9]+", re.sub(r"\b(pty|ltd|limited|inc|llc)\b\.?", " ", name))
    core = re.findall(r"[a-z0-9]+", _SUFFIX.sub(" ", name))
    out: list[str] = []
    for words in (full, core):
        if words:
            out += ["".join(words), "-".join(words)]
    if core:
        out.append(core[0])
    return list(dict.fromkeys(s for s in out if len(s) >= 3))[:4]


def title_match(want: str, have: str) -> float:
    a, b = re.sub(r"[^a-z0-9 ]", " ", want.lower()), re.sub(r"[^a-z0-9 ]", " ", have.lower())
    a, b = " ".join(a.split()), " ".join(b.split())
    return difflib.SequenceMatcher(None, a, b).ratio()


def emails_in(text: str) -> list[str]:
    out = []
    for e in _EMAIL.findall(text or ""):
        e = e.strip(".").lower()
        if valid_email(e) and not e.endswith(("example.com", ".png", ".jpg")) and "noreply" not in e \
                and "no-reply" not in e and e not in out:
            out.append(e)
    return out


def company_domains(job: Job) -> list[str]:
    """Likely employer domains: the board's company link, links and email domains in the ad."""
    out: list[str] = []
    for u in [job.company_site, *(_URL.findall(job.description or ""))]:
        h = hostname(safe_http_url(u) or "")
        if h and not any(h.endswith(x) for x in NOT_COMPANY) and not vendor_of(f"https://{h}"):
            out.append(h.removeprefix("www."))
    for e in emails_in(job.description):
        d = e.split("@", 1)[1]
        if d not in FREE_MAIL:
            out.append(d)
    return list(dict.fromkeys(out))[:3]


async def _probe_ats(client: httpx.AsyncClient, company: str) -> dict | None:
    """Try the public careers systems by company name; return the first that answers with jobs."""
    for slug in slugs(company):
        for ats in PROBE:
            cfg = {"ats": ats, "id": slug}
            try:
                jobs = await fetch_ats(cfg, company, client=client)
            except Exception as e:                          # most guesses simply don't exist
                logger.debug(f"no {ats} board '{slug}': {e}")
                continue
            if jobs:
                return cfg
    return None


async def _careers_page(client: httpx.AsyncClient, domain: str) -> dict:
    """Read the company's careers page for a careers-system link and a jobs mailbox."""
    found: dict = {"domain": domain}
    if not await is_public_url(f"https://{domain}/"):          # domains come from ad text: never the local network
        return found
    for path in ("/careers", "/jobs", "/careers/", "/join-us", "/work-with-us", "/"):
        url = f"https://{domain}{path}"
        try:
            r = await client.get(url)
        except Exception as e:
            logger.debug(f"careers page {url}: {e}")
            continue
        if not await is_public_url(str(r.url)):                    # a redirect into the local network
            continue
        if r.status_code >= 400 or "text/html" not in r.headers.get("content-type", ""):
            continue
        html = r.text[:400_000]
        for href in re.findall(r"""href=["']([^"'#]+)""", html):
            link = safe_http_url(urljoin(str(r.url), href))
            if not link:
                continue
            ats = detect_ats(link)
            if ats and "ats_cfg" not in found:
                found["ats_cfg"] = ats
            elif vendor_of(link) and not _is_board(link) and "site_url" not in found:
                found["site_url"] = link
        mails = [e for e in emails_in(html) if JOB_MAILBOX.match(e)]
        if mails and "email" not in found:
            found["email"] = mails[0]
        if path != "/" and ("ats_cfg" in found or "site_url" in found):
            found.setdefault("careers_url", str(r.url))
            break
    return found


async def _company_info(db: Session, client: httpx.AsyncClient, job: Job) -> dict:
    cache = kv_get(db, "company_routes")
    ck = job.company_key or company_key(job.company)
    if ck in cache:
        return cache[ck]
    info: dict = {}
    cfg = await _probe_ats(client, job.company)
    if cfg:
        info["ats_cfg"] = cfg
    for d in company_domains(job):
        page = await _careers_page(client, d)
        for k, v in page.items():
            info.setdefault(k, v)
        if "ats_cfg" in info and "email" in info:
            break
    cache[ck] = info
    kv_set(db, "company_routes", cache)
    return info


async def resolve(db: Session, job: Job, client: httpx.AsyncClient) -> None:
    # 1. the ad already links to the company's own form
    direct = safe_http_url(job.apply_url)
    if direct and not _is_board(direct) and await is_public_url(direct):
        ats = (detect_ats(direct) or {}).get("ats") or vendor_of(direct)
        job.route, job.route_url = ("ats" if ats in AUTO_APPLY_ATS else "site"), direct
        job.ats = ats or job.ats
        job.route_note = f"Company careers page ({ats.title() if ats else 'own site'})"
        return

    info = await _company_info(db, client, job)
    # 2. same job on the company's careers system
    cfg = info.get("ats_cfg")
    if cfg and cfg.get("ats") in (*PROBE, "workday"):
        try:
            postings = await fetch_ats(cfg, job.company, job.title if cfg["ats"] == "workday" else "", client=client)
        except Exception:
            postings = []
        best = max(postings, key=lambda p: title_match(job.title, p.title), default=None)
        if best and title_match(job.title, best.title) >= 0.72:
            url = safe_http_url(best.apply_url or best.url)
            if url and await is_public_url(url):
                job.route = "ats" if cfg["ats"] in AUTO_APPLY_ATS else "site"
                job.route_url, job.ats = url, cfg["ats"]
                job.route_note = f"Same job on {job.company}'s careers page ({cfg['ats'].title()})"
                return
    # 3./4. apply by email: an address in the ad, or the company's jobs mailbox
    in_ad = emails_in(job.description)
    email = next((e for e in in_ad if JOB_MAILBOX.match(e)), None) or (in_ad[0] if in_ad else None) \
        or info.get("email")
    if email:
        job.route, job.route_email = "email", email
        job.route_note = "Email address in the ad" if email in in_ad else f"{job.company}'s careers email"
        return
    if info.get("careers_url") or info.get("site_url"):
        job.route, job.route_url = "none", info.get("careers_url") or info.get("site_url")
        job.route_note = "Company careers page found, but not this job - apply there yourself if it's listed"
        return
    job.route, job.route_url = "none", ""
    job.route_note = "Only listed on a job board - no company page or email found"


async def resolve_pending(db: Session, limit: int = 40) -> dict:
    """Work out the route for jobs worth applying to that don't have one yet."""
    jobs = list(db.scalars(select(Job).where(Job.status.in_(("ready", "pack")), Job.route == "")
                           .order_by(Job.score.desc().nulls_last()).limit(limit)))
    counts: dict[str, int] = {}
    async with http_client(timeout=12) as client:
        for job in jobs:
            try:
                await resolve(db, job, client)
            except Exception as e:
                logger.info(f"route for {job.id} failed: {e}")
                job.route, job.route_note = "none", "Couldn't check the company's site"
            counts[job.route] = counts.get(job.route, 0) + 1
            db.commit()
            await asyncio.sleep(0.3)
    return counts

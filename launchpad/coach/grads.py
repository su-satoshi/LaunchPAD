"""
Graduate program calendar. Intakes open on roughly the same dates every year, so LaunchPAD:

  - keeps a list of programs with their usual window (opens / closes, MM-DD) and eligibility
  - 14 days before a window opens (prefs.grads.remind_days): adds a reminder and prepares the
    application as an IT job (tailored resume, cover letter, fit and gaps), so you can submit on day one
  - checks each program page daily; when the page says applications are open (or closed), it tells you,
    which also corrects windows that moved this year

"confirmed" windows were taken from the employer's own page for the last intake; the rest are typical
windows, shown as estimates. Edit any of them in Grad programs.
"""
from __future__ import annotations

import logging
import re
from datetime import date, datetime, timedelta

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from launchpad.db import GradProgram, Job, Reminder, SessionLocal, log_event
from launchpad.discovery.base import USER_AGENT
from launchpad.notify import notify
from launchpad.pipeline.normalize import company_key
from launchpad.util import local_now, to_utc_naive, utcnow

logger = logging.getLogger(__name__)

CITIZEN = "Australian citizens only (security clearance)"
CITIZEN_APS = "Australian citizens only"
CITIZEN_PR = "Australian citizens or permanent residents"
CHECK = "Check eligibility on the page"

# (name, org, group, url, opens, closes, confirmed, eligibility, streams)
SEED: list[tuple] = [
    ("Australian Government Graduate Program (Digital, Data)", "APS", "Government",
     "https://www.apsjobs.gov.au/s/graduate-portal", "03-02", "04-14", True, CITIZEN_APS, "Digital, Data, Generalist"),
    ("Victorian Government Graduate Program", "Victorian Public Sector Commission", "Government",
     "https://www.vic.gov.au/graduate-program", "04-01", "05-17", False, CITIZEN_PR, "Digital, Policy, Generalist"),
    ("Australian Signals Directorate Graduate Program", "ASD", "Government",
     "https://www.asd.gov.au/careers/graduates", "03-01", "04-15", False, CITIZEN, "Cyber security, Technology"),
    ("ASIO Graduate Program", "ASIO", "Government", "https://www.asio.gov.au/careers", "03-01", "04-15", False,
     CITIZEN, "Technology, Intelligence"),
    ("Services Australia National Graduate Program", "Services Australia", "Government",
     "https://www.servicesaustralia.gov.au/national-graduate-program", "03-02", "04-09", True, CITIZEN_APS,
     "ICT, Generalist"),
    ("DFAT Graduate Program", "DFAT", "Government", "https://www.dfat.gov.au/careers/dfat-aps-careers/graduate-program",
     "03-02", "04-12", True, CITIZEN_APS, "Corporate, Policy"),
    ("Deloitte Graduate Program (Cyber, Technology)", "Deloitte", "Big 4",
     "https://www.deloitte.com/au/en/careers/students/graduate-program-careers.html", "02-25", "04-07", True,
     "All offices except Canberra (Canberra: citizens only)", "Cyber, Technology Consulting"),
    ("Deloitte Graduate Program (July round)", "Deloitte", "Big 4",
     "https://www.deloitte.com/au/en/careers/students/graduate-program-careers.html", "07-01", "07-31", True, CHECK,
     "Remaining roles"),
    ("PwC Graduate Program (Cyber, Technology)", "PwC", "Big 4", "https://www.pwc.com.au/careers/graduates.html",
     "02-15", "03-31", False, CHECK, "Cyber, Digital"),
    ("KPMG Graduate Program (Cyber, Technology)", "KPMG", "Big 4",
     "https://kpmg.com/au/en/home/careers/graduates.html", "02-15", "03-31", False, CHECK, "Cyber, Technology"),
    ("EY Graduate Program (Cyber, Technology)", "EY", "Big 4",
     "https://www.ey.com/en_au/careers/students", "02-15", "03-31", False, CHECK, "Cyber, Technology"),
    ("CommBank Graduate Program (Technology, Cyber)", "Commonwealth Bank", "Banks",
     "https://www.commbank.com.au/about-us/careers/graduate-intern-programs.html", "03-01", "04-15", True, CHECK,
     "Engineering, Cyber"),
    ("CommBank Summer Intern Program", "Commonwealth Bank", "Internships",
     "https://www.commbank.com.au/about-us/careers/graduate-intern-programs.html", "08-12", "09-08", True, CHECK,
     "Technology, Cyber"),
    ("NAB Graduate Program (Technology, Cyber)", "NAB", "Banks", "https://careers.nab.com.au/graduates",
     "03-01", "03-29", False, CHECK, "Technology, Cyber"),
    ("Westpac Graduate Program (Technology, Cyber)", "Westpac", "Banks", "https://www.westpac.com.au/graduates",
     "07-01", "08-31", True, CHECK, "Technology, Cyber"),
    ("ANZ Graduate Program (Technology)", "ANZ", "Banks", "https://www.anz.com/careers/graduates/",
     "07-01", "08-15", False, CHECK, "Technology, Cyber"),
    ("Telstra Graduate Program (Technology, Cyber)", "Telstra", "Tech and cyber",
     "https://www.telstra.com.au/careers/graduates", "03-01", "04-15", False, CHECK, "Technology, Cyber"),
    ("CyberCX Graduate Program", "CyberCX", "Tech and cyber", "https://cybercx.com.au/careers/", "06-01", "07-31",
     False, CHECK, "Cyber security"),
]

OPEN_RE = re.compile(r"applications? (?:are |is )?(?:now )?open|apply now|now accepting applications", re.I)
CLOSED_RE = re.compile(r"applications? (?:are |have |has )?(?:now )?closed|applications? will (?:re)?open",
                       re.I)


def seed(db: Session) -> int:
    have = set(db.scalars(select(GradProgram.name)))
    n = 0
    for name, org, group, url, opens, closes, confirmed, elig, streams in SEED:
        if name not in have:
            db.add(GradProgram(name=name, org=org, group=group, url=url, opens=opens, closes=closes,
                               confirmed=confirmed, eligibility=elig, streams=streams))
            n += 1
    db.commit()
    return n


def _on(mmdd: str, year: int) -> date | None:
    try:
        m, d = (int(x) for x in mmdd.split("-"))
        return date(year, m, min(d, 28 if m == 2 else d))
    except (ValueError, AttributeError):
        return None


def window(p: GradProgram, today: date | None = None) -> dict:
    """Next (or current) window: {opens, closes, state: open|soon|later|unknown, days}."""
    today = today or local_now().date()
    for year in (today.year - 1, today.year, today.year + 1):
        o, c = _on(p.opens, year), _on(p.closes, year)
        if not o or not c:
            return {"state": "unknown"}
        if c < o:
            c = _on(p.closes, year + 1)
        if c >= today:
            if o <= today:
                return {"opens": o.isoformat(), "closes": c.isoformat(), "state": "open", "days": (c - today).days}
            days = (o - today).days
            return {"opens": o.isoformat(), "closes": c.isoformat(), "state": "soon" if days <= 30 else "later",
                    "days": days}
    return {"state": "unknown"}


def prepare(db: Session, p: GradProgram) -> Job:
    """Create the program as an IT job and build its pack (resume, letter, fit)."""
    from launchpad.coach.packs import build_pack
    job = db.get(Job, p.job_id) if p.job_id else None
    if job is None:
        intake = local_now().year + 1
        job = Job(key=f"grad:{p.id}:{intake}", source="Grad calendar", url=p.url, apply_url=p.url,
                  title=f"{p.name.split(' (')[0]} {intake}", company=p.org, company_key=company_key(p.org),
                  location="Australia", lane="coach", is_it=True, job_type="graduate", status="ready",
                  description=f"{p.name}. Streams: {p.streams}. Eligibility: {p.eligibility}. "
                              f"Applications usually open {p.opens} and close {p.closes}. More: {p.url}",
                  route="site", route_url=p.url, route_note="Graduate program page")
        db.add(job)
        db.flush()
        p.job_id = job.id
    db.commit()
    try:
        build_pack(db, job.id)
        p.status = "prepared"
    except Exception as e:
        logger.info(f"grad pack for {p.name} failed: {e}")
    db.commit()
    return job


async def daily(remind_days: int | None = None) -> dict:
    """Remind and prepare ahead of each window; read each program page for open / closed."""
    from launchpad.pipeline.prefs import get_prefs
    from launchpad.security.urls import is_public_url
    db = SessionLocal()
    reminded, changed = 0, 0
    try:
        days = int(remind_days if remind_days is not None else get_prefs(db).get("grads", {}).get("remind_days", 14))
        today = local_now().date()
        programs = list(db.scalars(select(GradProgram).where(GradProgram.status != "hidden")))
        for p in programs:
            w = window(p, today)
            year = (w.get("opens") or "")[:4]
            if w.get("state") in ("soon", "open") and w.get("days", 99) <= days and p.reminded_for != year:
                opens = date.fromisoformat(w["opens"])
                db.add(Reminder(kind="deadline", due_at=to_utc_naive(datetime.combine(opens, datetime.min.time())
                                                                    .replace(hour=9)),
                                note=f"{p.name} opens ({'confirmed' if p.confirmed else 'usual'} date), closes "
                                     f"{w['closes']}. Application prepared in IT jobs."))
                p.reminded_for = year
                prepare(db, p)
                reminded += 1
                notify("LaunchPAD: graduate program soon", f"{p.name} opens {w['opens']}. Your application is "
                                                           "prepared in IT jobs.", tags="mortar_board")
        db.commit()
        async with httpx.AsyncClient(timeout=15, headers={"User-Agent": USER_AGENT}, follow_redirects=True) as c:
            for p in programs:
                if p.checked_at and p.checked_at > utcnow() - timedelta(hours=20):
                    continue
                if not await is_public_url(p.url):
                    continue
                try:
                    r = await c.get(p.url)
                    text = re.sub(r"<[^>]+>", " ", r.text[:300_000])
                except Exception as e:
                    logger.info(f"grad page {p.name}: {e}")
                    continue
                state = "closed" if CLOSED_RE.search(text) else "open" if OPEN_RE.search(text) else "unknown"
                if state == "open" and p.page_state != "open":
                    notify("LaunchPAD: applications open", f"{p.name}: the page says applications are open.",
                           priority="high", tags="mortar_board")
                    log_event(db, "grads", f"{p.name}: applications open (from its page)")
                    if p.status == "watching":
                        prepare(db, p)
                    changed += 1
                p.page_state, p.checked_at = state, utcnow()
                db.commit()
        return {"reminded": reminded, "opened": changed}
    finally:
        db.close()

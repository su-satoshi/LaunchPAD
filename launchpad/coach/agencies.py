"""
Recruitment agencies: register once, watch their job boards, keep your profile current.

  - a starter list of Melbourne agencies (IT, government contracting, casual and industrial)
  - Watch: adds the agency's job search to your sources (find-only, like other boards)
  - Register: opens the agency's site in the LaunchPAD browser so you sign up once; you mark it done
  - Keep current: every refresh_days (default 30) LaunchPAD reminds you and, if you've saved your
    consultant's email, drafts a short availability update with your latest resume attached
    (sent only when you approve it in Email)

The search page addresses are best guesses: press Test on each in Settings > Sources.
"""
from __future__ import annotations

import asyncio
import logging
from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from launchpad.ai import ask_json
from launchpad.db import Agency, Directory, Outreach, Reminder, SessionLocal
from launchpad.util import utcnow

logger = logging.getLogger(__name__)

# (name, focus, home page, job search page with {q} / {slug})
SEED: list[tuple[str, str, str, str]] = [
    ("Hays", "IT, government, office and industrial", "https://www.hays.com.au",
     "https://www.hays.com.au/job-search/{slug}-jobs-in-melbourne-vic"),
    ("Robert Half", "Technology and administration", "https://www.roberthalf.com/au/en",
     "https://www.roberthalf.com/au/en/jobs?query={q}&location=Melbourne%20VIC"),
    ("Hudson", "Technology and government", "https://au.hudson.com", "https://au.hudson.com/jobs/?keywords={q}"),
    ("Randstad", "Technology, retail, industrial", "https://www.randstad.com.au",
     "https://www.randstad.com.au/jobs/q-{slug}/l-melbourne/"),
    ("Paxus", "IT contracting (incl. government)", "https://www.paxus.com.au",
     "https://www.paxus.com.au/jobs?keywords={q}"),
    ("Talent International", "IT and digital", "https://www.talentinternational.com",
     "https://www.talentinternational.com/jobs/?keywords={q}"),
    ("Peoplebank", "IT and government ICT", "https://www.peoplebank.com.au",
     "https://www.peoplebank.com.au/jobs?keywords={q}"),
    ("Adecco", "Casual, warehouse, office", "https://www.adecco.com.au", "https://www.adecco.com.au/jobs?k={q}"),
    ("Programmed", "Casual industrial and warehouse", "https://www.programmed.com.au",
     "https://www.programmed.com.au/jobs?keywords={q}"),
    ("Chandler Macleod", "Casual, warehouse, government", "https://www.chandlermacleod.com",
     "https://www.chandlermacleod.com/jobs?keywords={q}"),
]

UPDATE_PROMPT = """Write a short email (60-110 words) from the candidate to their recruitment consultant {consultant} at
{agency}: a friendly availability update. Say they're still looking, what they want (IT support / cyber security entry
roles, plus casual shifts), current availability, one new thing since last time if the profile shows one, and that the
latest resume is attached. Subject under 7 words.
Return JSON {{"subject": "...", "body": "..."}}"""


def seed(db: Session) -> int:
    have = set(db.scalars(select(Agency.name)))
    n = 0
    for name, focus, url, search in SEED:
        if name not in have:
            db.add(Agency(name=name, focus=focus, url=url, search_url=search))
            n += 1
    db.commit()
    return n


def watch(db: Session, a: Agency, on: bool) -> Agency:
    from launchpad.discovery.directories import board_directory
    d = db.get(Directory, a.directory_id) if a.directory_id else None
    if on and d is None:
        lanes = ["runner"] if any(w in a.focus.lower() for w in ("casual", "industrial")) and \
            "it" not in a.focus.lower().split() else ["runner", "coach"]
        d = db.scalar(select(Directory).where(Directory.name == a.name)) or \
            board_directory(a.name, a.search_url, lanes)
        d.notes = "recruitment agency"
        db.add(d)
        db.flush()
        a.directory_id = d.id
    if d is not None:
        d.enabled = on
        d.mode = "search" if on else "off"
    db.commit()
    return a


def due(a: Agency) -> bool:
    if not a.registered_at:
        return False
    last = a.last_update_at or a.registered_at
    return last + timedelta(days=a.refresh_days or 30) <= utcnow()


async def draft_update(db: Session, a: Agency) -> Outreach | None:
    from launchpad.coach.humanize import PROMPT_RULES, humanize
    from launchpad.coach.profile import master, profile_context
    from launchpad.security.urls import valid_email
    if not valid_email(a.consultant_email):
        return None
    m = master(db)
    data = await asyncio.to_thread(ask_json, "agency_update",
                                   UPDATE_PROMPT.format(consultant=a.consultant or "there", agency=a.name)
                                   + "\n" + PROMPT_RULES, tier="fast",
                                   cached_context="CANDIDATE PROFILE:\n" + profile_context(m), max_tokens=500)
    if not isinstance(data, dict) or not data.get("body"):
        return None
    body = await asyncio.to_thread(humanize, str(data["body"]), "email", m.get("writing_sample", ""))
    o = Outreach(kind="agency_update", platform="gmail", target=a.consultant_email, target_name=a.consultant[:120],
                 subject=str(data.get("subject") or "Availability update")[:200], body=body,
                 source_note=f"Profile refresh with {a.name}")
    db.add(o)
    a.last_update_at = utcnow()
    db.commit()
    return o


async def daily() -> dict:
    db = SessionLocal()
    drafted = reminded = 0
    try:
        for a in db.scalars(select(Agency).where(Agency.enabled.is_(True))):
            if not due(a):
                continue
            if a.consultant_email:
                if await draft_update(db, a):
                    drafted += 1
            else:
                db.add(Reminder(kind="custom", due_at=utcnow(),
                                note=f"Update your profile with {a.name}: log in and refresh your resume and "
                                     "availability (or add your consultant's email in Agencies)."))
                a.last_update_at = utcnow()
                reminded += 1
            db.commit()
        return {"drafted": drafted, "reminded": reminded}
    finally:
        db.close()

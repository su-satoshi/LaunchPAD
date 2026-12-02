"""
Review packs for IT roles. The Coach never applies: it prepares, you review and apply.

A pack holds:
  fit        evaluation (requirements vs your evidence, gaps, level strategy, ghost-job check, stories)
  resume     tailored, reviewed, echo-checked, ATS-checked PDF
  letter     cover letter PDF
  referral   LinkedIn searches for RMIT alumni / employees + a short connection note
  email      a cold-email draft, only when the ad itself publishes an address
"""
from __future__ import annotations

import logging
import re
from datetime import timedelta
from urllib.parse import quote_plus

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from launchpad.ai import AIBudgetExceeded, ask_json
from launchpad.coach import writing
from launchpad.coach.humanize import PROMPT_RULES, humanize, humanize_many
from launchpad.coach.profile import is_ready, master, profile_context
from launchpad.coach.resumes import ats_check, render, render_letter
from launchpad.db import Job, Outreach, Pack, SessionLocal, log_event
from launchpad.pipeline.prefs import get_prefs
from launchpad.security.urls import valid_email
from launchpad.util import local_now, to_utc_naive, utcnow

logger = logging.getLogger(__name__)

_EMAIL = re.compile(r"[A-Za-z0-9._%+'-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
_SKIP_EMAIL = re.compile(r"no-?reply|donotreply|privacy|unsubscribe|example\.com", re.I)


def emails_in_ad(text: str) -> list[str]:
    found = []
    for e in _EMAIL.findall(text or ""):
        e = e.strip(".")
        if valid_email(e) and not _SKIP_EMAIL.search(e) and e not in found:
            found.append(e)
    return found[:3]


def referral_links(job: Job, m: dict) -> dict:
    company = job.company
    schools = [e.get("institution") for e in m.get("education", []) if e.get("institution")]
    school = schools[0] if schools else "RMIT"
    base = "https://www.linkedin.com/search/results/people/?keywords="
    return {
        "searches": [
            {"label": f"{school} alumni at {company}", "url": base + quote_plus(f"{company} {school}")},
            {"label": f"People in similar roles at {company}", "url": base + quote_plus(f"{company} {job.title}")},
            {"label": f"Recruiters at {company}", "url": base + quote_plus(f"{company} talent acquisition")},
        ]}


NOTE_PROMPT = """Write two short LinkedIn messages from the candidate to someone at {company} about the "{title}" role.
1. "note": a connection request note, max 280 characters, warm and specific, mention a genuine shared link
   ({school} if they're alumni) and ask one easy question about the team. No asking for a referral outright.
2. "follow_up": after they accept, 3-4 sentences: one line on the candidate's relevant experience (from the profile),
   ask if they'd be open to a 10-minute chat or to pass the application to the hiring manager.
Only profile facts. Australian English.
""" + PROMPT_RULES + """
Return JSON {{"note": "...", "follow_up": "..."}}"""


EMAIL_PROMPT = """Write a short email from the candidate to {to} about the "{title}" role at {company} (address taken from
the job ad). 120-170 words: who they are, 2 specific matches between their real experience and the ad, that the
resume is attached / application submitted, a polite ask. Subject line under 70 characters. Only profile facts.
""" + PROMPT_RULES + """
Return JSON {{"subject": "...", "body": "..."}}

{ad}"""


def build_pack(db: Session, job_id: int) -> Pack:
    job = db.get(Job, job_id)
    if job is None:
        raise ValueError("job not found")
    m = master(db)
    if not is_ready(m):
        raise ValueError("Your master profile is empty - upload your resume in Settings first")
    pack = job.pack or Pack(job_id=job.id)
    if pack.id is None:
        db.add(pack)
    pack.status, pack.error = "drafting", ""
    db.commit()
    jd = {"id": job.id, "title": job.title, "company": job.company, "location": job.location,
          "description": job.description}
    try:
        fit = writing.evaluate(m, jd)
        pack.fit = fit
        keywords = [k for k in (fit.get("keywords") or []) if isinstance(k, str)][:25]

        content = writing.tailor_resume(m, jd)
        letter = writing.cover_letter(m, jd)
        rev = writing.review(m, jd, content, letter)
        resume_text = " ".join([content.get("summary", "")] + [h for e in content.get("experience", [])
                                                                 for h in e.get("highlights", [])])
        letter_text = " ".join(letter["paragraphs"])
        lifts = {"resume": writing.echo_lifts(resume_text, job.description, keywords),
                 "letter": writing.echo_lifts(letter_text, job.description, keywords)}
        issues = [i for i in rev.get("issues", []) if isinstance(i, dict)]
        if issues or lifts["resume"] or lifts["letter"]:
            fixes = [f"{i.get('where')}: {i.get('problem')} -> {i.get('fix')}" for i in issues][:12]
            fixes += [f"resume copies the ad: '{x}' - rewrite in the candidate's words" for x in lifts["resume"]]
            fixes += [f"letter copies the ad: '{x}' - rewrite in the candidate's words" for x in lifts["letter"]]
            content = writing.tailor_resume(m, jd, fixes=[f for f in fixes if f.startswith(("resume", "resume:"))]
                                            or fixes)
            letter = writing.cover_letter(m, jd, fixes=[f for f in fixes if f.startswith(("letter", "letter:"))]
                                          or None)
            resume_text = " ".join([content.get("summary", "")] + [h for e in content.get("experience", [])
                                                                     for h in e.get("highlights", [])])
            lifts = {"resume": writing.echo_lifts(resume_text, job.description, keywords),
                     "letter": writing.echo_lifts(" ".join(letter["paragraphs"]), job.description, keywords)}

        stem = f"{m.get('name', 'Resume')}_{job.company}_{job.title}"[:80]
        pdf = render(m, content, stem)
        ats = ats_check(pdf, m, keywords)
        cover = render_letter(m, letter["paragraphs"], letter["recipient"].rstrip(","), f"Cover_{stem}")
        pack.resume = {k: v for k, v in content.items() if k != "experience"} | {
            "experience": [{k: v for k, v in e.items() if k != "_src"} for e in content.get("experience", [])]}
        pack.resume_pdf, pack.cover_pdf = str(pdf), str(cover)
        pack.cover_letter = "\n\n".join([letter["recipient"], *letter["paragraphs"]])
        pack.review = {"first_pass": issues, "echo": lifts, "ats": ats, "revised": bool(issues)}

        ref = referral_links(job, m)
        school = (m.get("education") or [{}])[0].get("institution", "RMIT")
        notes = ask_json("referral_note", NOTE_PROMPT.format(company=job.company, title=job.title, school=school),
                         tier="write", cached_context="CANDIDATE PROFILE:\n" + profile_context(m), max_tokens=700)
        if isinstance(notes, dict):
            note, follow = humanize_many([str(notes.get("note", "")), str(notes.get("follow_up", ""))],
                                         "LinkedIn messages", m.get("writing_sample", ""))
            ref.update(note=note[:300], follow_up=follow)
        pack.referral = ref

        for addr in emails_in_ad(job.description)[:1]:
            if db.scalar(select(Outreach).where(Outreach.job_id == job.id, Outreach.kind == "email")):
                break
            mail = ask_json("cold_email", EMAIL_PROMPT.format(to=addr, title=job.title, company=job.company,
                                                              ad=writing._ad(jd, 3000)),
                            tier="write", cached_context="CANDIDATE PROFILE:\n" + profile_context(m), max_tokens=900)
            if isinstance(mail, dict) and mail.get("body"):
                db.add(Outreach(kind="email", job_id=job.id, platform="gmail", target=addr,
                                subject=str(mail.get("subject", ""))[:200],
                                body=humanize(str(mail["body"]), "email", m.get("writing_sample", "")),
                                source_note="address published in the job ad"))
        pack.status = "ready"
        job.status = "pack"
        log_event(db, "pack", f"Review pack ready: {job.title} at {job.company}", job_id=job.id)
    except AIBudgetExceeded:
        pack.status, pack.error = "failed", "AI budget reached"
        db.commit()
        raise
    except Exception as e:
        logger.exception("pack failed")
        pack.status, pack.error = "failed", f"{type(e).__name__}: {e}"[:500]
    db.commit()
    return pack


def build_daily_packs(limit: int | None = None) -> dict:
    """Build today's packs for the best fresh IT roles (up to coach.daily_packs a day)."""
    db = SessionLocal()
    try:
        prefs = get_prefs(db)
        if not prefs.get("lanes", {}).get("coach", True):
            return {"built": 0, "skipped": "IT jobs are switched off"}
        today_start = to_utc_naive(local_now().replace(hour=0, minute=0, second=0, microsecond=0))
        built_today = db.scalar(select(func.count()).select_from(Pack).where(Pack.created_at >= today_start)) or 0
        want = (limit if limit is not None else int(prefs["coach"]["daily_packs"])) - built_today
        if want <= 0 or not is_ready(master(db)):
            return {"built": 0, "already_today": built_today}
        fresh = utcnow() - timedelta(hours=72)
        jobs = list(db.scalars(select(Job).where(Job.lane == "coach", Job.status == "ready")))
        jobs.sort(key=lambda j: (0 if (j.posted_at or j.found_at) >= fresh else 1, -(j.score or 0)))
        built = 0
        seen_companies: set[str] = set()
        for job in jobs:
            if built >= want:
                break
            if job.company_key in seen_companies:
                continue                       # one pack per company per day
            seen_companies.add(job.company_key)
            pack = build_pack(db, job.id)
            built += pack.status == "ready"
        if built:
            from launchpad.notify import notify
            notify("LaunchPAD: IT packs ready", f"{built} review pack(s) are ready for you to check and apply.")
        return {"built": built, "already_today": built_today}
    finally:
        db.close()

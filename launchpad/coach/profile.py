"""
The master profile: the single source of truth every document is built from.

Rule: nothing goes into a resume, cover letter, form answer or message unless it
is in here. If a form asks something the profile can't answer, the Runner pauses
and asks you instead of guessing - and your answer is saved to `answers` so it
never has to ask twice.
"""
from __future__ import annotations

import json
import logging
import sqlite3
from pathlib import Path
from typing import Any

from sqlalchemy.orm import Session

from launchpad.db import Profile

logger = logging.getLogger(__name__)

EMPTY_PROFILE: dict[str, Any] = {
    "name": "", "email": "", "phone": "", "location": "Melbourne, VIC",
    "links": {"linkedin": "", "github": "", "portfolio": "", "website": ""},
    "headline": "", "summary": "",
    "work_rights": "", "availability": "", "notice_period": "",
    "experience": [],      # {title, company, location, start, end, highlights[], tags[]}
    "education": [],       # {degree, institution, location, start, end, notes}
    "skills": {"technical": [], "security": [], "design": [], "customer": [], "tools": []},
    "certifications": [],  # {name, issuer, year, status}
    "projects": [],        # {name, url, description, highlights[], tags[]}
    "volunteering": [],    # {role, organisation, start, end, highlights[]}
    "writing_sample": "",  # a few messages / paragraphs you wrote yourself: the humanizer matches your voice
    "answers": {           # the Runner's answer bank for application questions
        "Do you have the right to work in Australia?": "",
        "Do you require visa sponsorship?": "",
        "What are your work rights / visa conditions?": "",
        "When can you start?": "",
        "How many hours per week are you available?": "",
        "Which days and times are you available?": "",
        "Are you available to work weekends?": "",
        "Do you hold a current driver's licence?": "",
        "Do you have your own transport?": "",
        "What are your salary or pay expectations?": "",
        "How did you hear about this role?": "Job board",
        # "Yes" lets the Runner tick required privacy-policy / declaration boxes on application forms
        "Tick required privacy / consent checkboxes on applications?": "",
    },
}

TAGS = ["it", "security", "support", "design", "retail", "customer", "warehouse", "hospitality", "data", "leadership"]


def get_profile(db: Session) -> Profile:
    row = db.get(Profile, 1)
    if not row:
        row = Profile(id=1, master=json.loads(json.dumps(EMPTY_PROFILE)))
        db.add(row)
        db.commit()
    return row


def master(db: Session) -> dict[str, Any]:
    m = dict(get_profile(db).master or {})
    for k, v in EMPTY_PROFILE.items():
        m.setdefault(k, json.loads(json.dumps(v)))
    return m


def is_ready(m: dict) -> bool:
    return bool(m.get("name") and m.get("email") and (m.get("experience") or m.get("education")))


def profile_context(m: dict, variant: str | None = None, max_chars: int = 12_000) -> str:
    """Compact, stable text of your profile for prompts (sent as a cached block)."""
    lines = [f"NAME: {m.get('name')}", f"LOCATION: {m.get('location')}",
             f"WORK RIGHTS: {m.get('work_rights') or 'not stated'}",
             f"AVAILABILITY: {m.get('availability') or 'not stated'}",
             f"HEADLINE: {m.get('headline')}", f"SUMMARY: {m.get('summary')}", "", "EXPERIENCE:"]
    for e in m.get("experience", []):
        lines.append(f"- {e.get('title')} | {e.get('company')} | {e.get('start')} - {e.get('end') or 'present'}"
                     f" | tags: {', '.join(e.get('tags', []))}")
        lines += [f"    * {h}" for h in e.get("highlights", [])]
    lines.append("EDUCATION:")
    lines += [f"- {e.get('degree')} | {e.get('institution')} | {e.get('start', '')} - {e.get('end', '')}"
              f" {e.get('notes', '')}" for e in m.get("education", [])]
    skills = m.get("skills", {})
    lines.append("SKILLS: " + "; ".join(f"{k}: {', '.join(v)}" for k, v in skills.items() if v))
    lines.append("CERTIFICATIONS: " + "; ".join(f"{c.get('name')} ({c.get('status', 'completed')})"
                                               for c in m.get("certifications", [])))
    if m.get("projects"):
        lines.append("PROJECTS:")
        for p in m["projects"]:
            lines.append(f"- {p.get('name')}: {p.get('description')} {p.get('url', '')}")
            lines += [f"    * {h}" for h in p.get("highlights", [])]
    if m.get("volunteering"):
        lines.append("VOLUNTEERING:")
        lines += [f"- {v.get('role')} | {v.get('organisation')}" for v in m["volunteering"]]
    if variant:
        lines.append(f"\nTARGET RESUME VARIANT: {variant}")
    return "\n".join(str(x) for x in lines)[:max_chars]


BUILD_PROMPT = """Turn this resume into a structured master profile.

Rules:
- Copy facts exactly. Never invent employers, dates, numbers, skills, certifications or achievements.
- Rewrite each experience into 3-6 concise achievement-style highlights using only what the resume says.
- Tag each experience and project with any of: {tags}.
- Leave a field empty ("" or []) when the resume doesn't say it.
- `answers` must be left exactly as given (the person fills those in).

Return JSON with exactly this shape:
{shape}

RESUME:
{resume}"""


def build_from_resume(resume_text: str, existing: dict | None = None) -> dict:
    """Opus turns your resume into the master profile (one-off, a few cents)."""
    from launchpad.ai import ask_json
    shape = json.dumps(EMPTY_PROFILE, indent=1)
    data = ask_json("profile_build", BUILD_PROMPT.format(tags=", ".join(TAGS), shape=shape,
                                                         resume=resume_text[:30_000]),
                    tier="deep", max_tokens=8000)
    if not isinstance(data, dict):
        raise ValueError("profile build returned no JSON object")
    merged = json.loads(json.dumps(EMPTY_PROFILE))
    merged.update({k: v for k, v in data.items() if k in EMPTY_PROFILE and v})
    if existing:
        # keep anything you already typed in Settings
        merged["answers"] = {**merged["answers"], **(existing.get("answers") or {})}
        for k in ("links", "work_rights", "availability", "notice_period"):
            if existing.get(k):
                merged[k] = existing[k]
    return merged


def extract_resume_text(filename: str, content: bytes) -> str:
    name = filename.lower()
    if name.endswith(".pdf"):
        import io

        from pypdf import PdfReader
        reader = PdfReader(io.BytesIO(content))
        return "\n".join((p.extract_text() or "") for p in reader.pages)
    if name.endswith(".docx"):
        import io
        import re
        import zipfile
        with zipfile.ZipFile(io.BytesIO(content)) as z:
            xml = z.read("word/document.xml").decode("utf-8", "ignore")
        xml = re.sub(r"</w:p>", "\n", xml)
        return re.sub(r"<[^>]+>", "", xml)
    return content.decode("utf-8", "ignore")


def import_v1(db: Session, v1_db_path: Path) -> dict:
    """Bring your profile and referral settings across from the v1 jobpilot.db (read-only)."""
    con = sqlite3.connect(f"file:{v1_db_path}?mode=ro", uri=True)
    con.row_factory = sqlite3.Row
    try:
        up = con.execute("select * from user_profile limit 1").fetchone()
        try:
            rp = con.execute("select * from referral_profile limit 1").fetchone()
        except sqlite3.Error:
            rp = None
    finally:
        con.close()
    if not up:
        return {"imported": False, "detail": "no profile in that database"}

    def _j(v):
        if isinstance(v, str):
            try:
                return json.loads(v)
            except ValueError:
                return v
        return v

    row = get_profile(db)
    m = master(db)
    m["name"] = m["name"] or (up["name"] or "")
    m["email"] = m["email"] or (up["email"] or "")
    m["phone"] = m["phone"] or (up["phone"] or "")
    m["location"] = up["location"] or m["location"]
    for k, col in (("linkedin", "linkedin_url"), ("github", "github_url"), ("portfolio", "portfolio_url")):
        if up[col]:
            m["links"][k] = up[col]
    keys = up.keys()
    rights = " / ".join(x for x in ((up["visa_status"] if "visa_status" in keys else ""),
                                    (up["work_rights"] if "work_rights" in keys else "")) if x)
    if rights and not m["work_rights"]:
        m["work_rights"] = rights
    skills = _j(up["skills"]) or []
    if isinstance(skills, list) and not any(m["skills"].values()):
        m["skills"]["technical"] = [str(s) for s in skills][:60]
    row.resume_text = up["resume_text"] or row.resume_text
    row.resume_filename = up["resume_filename"] or row.resume_filename
    row.master = m
    imported_forums = {}
    if rp is not None:
        from launchpad.pipeline.prefs import get_prefs, save_prefs
        prefs = get_prefs(db)
        subs = _j(rp["subreddits"]) or []
        if isinstance(subs, list) and subs:
            prefs["forums"]["subreddits"] = [str(s).removeprefix("r/") for s in subs]
            imported_forums["subreddits"] = prefs["forums"]["subreddits"]
        companies = _j(rp["target_companies"]) or []
        if isinstance(companies, list):
            prefs.setdefault("target_companies", [str(c) for c in companies])
            imported_forums["target_companies"] = prefs["target_companies"]
        save_prefs(db, prefs)
    db.commit()
    return {"imported": True, "resume_chars": len(row.resume_text or ""), **imported_forums,
            "next": "Run 'launchpad profile build' (or Settings -> Build profile from resume) to structure it."}

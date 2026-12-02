"""
Interview prep (structure adapted from career-ops' interview-prep mode and
ai-job-search's /interview, both MIT): what to expect per round and audience,
likely questions mapped to your real stories, what to study, questions to ask -
built from the exact ad and the resume and letter you sent. Plus a mock interview.
"""
from __future__ import annotations

import json

from sqlalchemy.orm import Session

from launchpad.ai import ask_json
from launchpad.coach.profile import master, profile_context
from launchpad.db import Job, Prep, log_event

PREP_PROMPT = """Build an interview prep pack for this role. Use the ad, the documents the candidate sent and their profile.
Be practical and specific to the role; mark anything you're inferring as "likely".

Return JSON:
{{
 "overview": "2-3 sentences: what this interview will test",
 "rounds": [{{"round": "phone screen / technical / panel ...", "audience": "recruiter|hiring manager|technical|panel",
             "focus": "...", "tips": ["..."]}}],
 "questions": [{{"question": "...", "audience": "...", "why_they_ask": "...",
                "answer_plan": "STAR outline using a real profile experience (name it)"}}],
 "technical_topics": [{{"topic": "...", "why": "named in the ad / core to the role", "study": "what to revise",
                       "free_resource": "a well-known free resource (official docs, TryHackMe room type, etc.)"}}],
 "stories": [{{"title": "...", "situation": "...", "task": "...", "action": "...", "result": "only facts from profile"}}],
 "questions_to_ask": ["..."],
 "red_flags_to_check": ["..."],
 "logistics": ["what to bring, how to dress, timing"]
}}

<AD>
Title: {title}
Company: {company}
{description}
</AD>

DOCUMENTS SENT:
{sent}"""


def build_prep(db: Session, job_id: int) -> Prep:
    job = db.get(Job, job_id)
    if not job:
        raise ValueError("job not found")
    m = master(db)
    sent = ""
    if job.pack:
        sent = json.dumps({"resume": job.pack.resume, "cover_letter": job.pack.cover_letter}, ensure_ascii=False)[:8000]
    data = ask_json("interview_prep", PREP_PROMPT.format(title=job.title, company=job.company,
                                                         description=(job.description or "")[:6000],
                                                         sent=sent or "(standard resume)"),
                    tier="write", cached_context="CANDIDATE PROFILE:\n" + profile_context(m), max_tokens=6000,
                    temperature=0.3)
    prep = db.query(Prep).filter_by(job_id=job.id).first() or Prep(job_id=job.id)
    prep.content = data if isinstance(data, dict) else {"overview": str(data)}
    db.add(prep)
    log_event(db, "prep", f"Interview prep ready: {job.title} at {job.company}", job_id=job.id)
    db.commit()
    return prep


MOCK_PROMPT = """You are interviewing the candidate for "{title}" at {company} ({audience} round).
Conversation so far (Q = you, A = candidate):
{history}

{instruction}
Return JSON {{"feedback": "2-4 sentences on the last answer: what worked, what to tighten (STAR, specifics, length)",
 "better_answer_hint": "one line", "score": <1-5 for the last answer, or null if there is none>,
 "next_question": "..."}}"""


def mock_turn(db: Session, job_id: int, history: list[dict], audience: str = "hiring manager") -> dict:
    job = db.get(Job, job_id)
    if not job:
        raise ValueError("job not found")
    m = master(db)
    hist = "\n".join(f"Q: {t.get('q', '')}\nA: {t.get('a', '')}" for t in history[-8:]) or "(nothing yet)"
    instruction = ("Give feedback on the candidate's last answer, then ask the next question."
                   if history and history[-1].get("a") else
                   "Ask the first question. Leave feedback and hint empty.")
    data = ask_json("mock_interview", MOCK_PROMPT.format(title=job.title, company=job.company, audience=audience,
                                                         history=hist, instruction=instruction),
                    tier="write", cached_context="CANDIDATE PROFILE:\n" + profile_context(m), max_tokens=800)
    return data if isinstance(data, dict) else {"next_question": str(data)}


def session_turn(db: Session, session_id: int, answer: str | None = None) -> dict:
    """Interview coach: record an answer, get feedback and a score, and the next question."""
    from launchpad.db import InterviewSession
    s = db.get(InterviewSession, session_id)
    if not s:
        raise ValueError("session not found")
    turns = list(s.turns or [])
    if answer is not None and turns and not turns[-1].get("a"):
        turns[-1] = {**turns[-1], "a": answer[:4000]}
    history = [{"q": t.get("q", ""), "a": t.get("a", "")} for t in turns]
    out = mock_turn(db, s.job_id, history, s.audience) if s.job_id else {}
    if turns and turns[-1].get("a"):
        try:
            score = float(out.get("score")) if out.get("score") is not None else None
        except (TypeError, ValueError):
            score = None
        turns[-1] = {**turns[-1], "feedback": out.get("feedback", ""), "hint": out.get("better_answer_hint", ""),
                     "score": score}
    if out.get("next_question"):
        turns.append({"q": str(out["next_question"])[:1000], "a": ""})
    scores = [t["score"] for t in turns if isinstance(t.get("score"), (int, float))]
    s.turns = turns
    s.score = round(sum(scores) / len(scores), 2) if scores else None
    db.commit()
    return {"id": s.id, "job_id": s.job_id, "audience": s.audience, "turns": turns, "score": s.score}

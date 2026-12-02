"""Model -> JSON for the dashboard (only what it shows)."""
from __future__ import annotations

from launchpad.db import Directory, Event, InboxItem, Job, Outreach, Pack, QueueItem, Reminder
from launchpad.security.urls import safe_http_url
from launchpad.util import to_local


def _t(dt):
    loc = to_local(dt)
    return loc.isoformat() if loc else None


def job(j: Job, full: bool = False) -> dict:
    d = {"id": j.id, "title": j.title, "company": j.company, "location": j.location, "source": j.source,
         "url": safe_http_url(j.url), "apply_url": safe_http_url(j.apply_url) or safe_http_url(j.url), "ats": j.ats,
         "lane": j.lane, "category": j.category, "job_type": j.job_type, "is_it": j.is_it,
         "is_volunteer": j.is_volunteer, "pay_hourly": j.pay_hourly, "pay_min": j.pay_min, "pay_max": j.pay_max,
         "pay_period": j.pay_period, "status": j.status, "filter_reason": j.filter_reason, "score": j.score,
         "reasons": (j.score_detail or {}).get("reasons") or [], "posted_at": _t(j.posted_at),
         "found_at": _t(j.found_at), "applied_at": _t(j.applied_at), "applied_via": j.applied_via,
         "outcome": j.outcome, "safety_flags": j.safety_flags or [], "has_pack": j.pack is not None,
         "route": j.route or "", "route_url": safe_http_url(j.route_url), "route_email": j.route_email or "",
         "route_note": j.route_note or "", "company_site": safe_http_url(j.company_site)}
    if full:
        d.update(description=j.description, score_detail={k: v for k, v in (j.score_detail or {}).items()
                                                          if k != "detail_ref"})
    return d


def queue_item(q: QueueItem) -> dict:
    return {"id": q.id, "job": job(q.job), "planned_for": _t(q.planned_for), "status": q.status, "mode": q.mode,
            "attempts": q.attempts, "message": q.message, "blocker": q.blocker or "", "has_screenshot": bool(q.screenshot),
            "filled": (q.fields or {}).get("filled", []), "unanswered": (q.fields or {}).get("unanswered", []),
            "updated_at": _t(q.updated_at)}


def pack(p: Pack, full: bool = False) -> dict:
    d = {"id": p.id, "job": job(p.job), "status": p.status, "verdict": (p.fit or {}).get("verdict"),
         "summary": (p.fit or {}).get("summary"), "error": p.error, "created_at": _t(p.created_at),
         "has_resume": bool(p.resume_pdf), "has_cover": bool(p.cover_pdf),
         "ats_ok": ((p.review or {}).get("ats") or {}).get("ok")}
    if full:
        d.update(fit=p.fit, resume=p.resume, cover_letter=p.cover_letter, review=p.review, referral=p.referral)
    return d


def outreach(o: Outreach) -> dict:
    return {"id": o.id, "kind": o.kind, "platform": o.platform, "target": o.target, "target_name": o.target_name,
            "subject": o.subject, "body": o.body, "status": o.status, "result": o.result,
            "source_note": o.source_note, "job_id": o.job_id, "created_at": _t(o.created_at), "sent_at": _t(o.sent_at),
            "url": safe_http_url(o.thread_ref) or safe_http_url(o.result) or safe_http_url(o.target),
            "reply_count": o.reply_count or 0, "new_replies": max(0, (o.reply_count or 0) - (o.replies_seen or 0)),
            "last_reply_at": _t(o.last_reply_at), "replies": (o.replies or [])[-20:], "auto": bool(o.auto),
            "post_author": o.post_author, "post_text": (o.post_text or "")[:1500], "checked_at": _t(o.checked_at)}


def inbox_item(i: InboxItem) -> dict:
    return {"id": i.id, "sender": i.sender, "subject": i.subject, "snippet": i.snippet,
            "received_at": _t(i.received_at), "category": i.category, "company": i.company, "job_id": i.job_id,
            "suggestion": i.suggestion, "status": i.status}


def reminder(r: Reminder) -> dict:
    return {"id": r.id, "job_id": r.job_id, "kind": r.kind, "due_at": _t(r.due_at), "note": r.note, "done": r.done}


def directory(d: Directory) -> dict:
    return {"id": d.id, "name": d.name, "kind": d.kind, "config": d.config, "mode": d.mode, "lanes": d.lanes,
            "enabled": d.enabled, "last_run_at": _t(d.last_run_at), "last_count": d.last_count,
            "last_error": d.last_error, "notes": d.notes}


def event(e: Event) -> dict:
    return {"id": e.id, "at": _t(e.at), "kind": e.kind, "message": e.message}


def signal(x) -> dict:
    return {"id": x.id, "company": x.company, "kind": x.kind, "title": x.title, "url": safe_http_url(x.url),
            "source": x.source, "published_at": _t(x.published_at), "score": x.score, "why": x.why,
            "domain": x.domain, "email": x.email, "careers_url": safe_http_url(x.careers_url),
            "outreach_id": x.outreach_id, "status": x.status, "created_at": _t(x.created_at)}


def grad(p, w: dict) -> dict:
    return {"id": p.id, "name": p.name, "org": p.org, "group": p.group, "url": safe_http_url(p.url),
            "opens": p.opens, "closes": p.closes, "confirmed": p.confirmed, "eligibility": p.eligibility,
            "streams": p.streams, "status": p.status, "job_id": p.job_id, "page_state": p.page_state,
            "checked_at": _t(p.checked_at), "notes": p.notes, "window": w}


def agency(a, due: bool) -> dict:
    return {"id": a.id, "name": a.name, "focus": a.focus, "url": safe_http_url(a.url), "search_url": a.search_url,
            "registered_at": _t(a.registered_at), "consultant": a.consultant, "consultant_email": a.consultant_email,
            "refresh_days": a.refresh_days, "last_update_at": _t(a.last_update_at), "watching": bool(a.directory_id),
            "directory_id": a.directory_id, "notes": a.notes, "enabled": a.enabled, "update_due": due}

"""Lane switches, pay range, Human check, social reply tracking, autopilot caps, costs, dashboard, interview coach."""
import asyncio
import json
from datetime import timedelta
from unittest.mock import patch

from launchpad.db import AIUsage, InterviewSession, Job, Outreach, QueueItem
from launchpad.pipeline.filter import full_filter
from launchpad.pipeline.prefs import enabled_categories, get_prefs, save_prefs
from launchpad.runner.engine import ApplyResult
from launchpad.runner.planner import plan_today
from launchpad.runner.worker import blocker_for
from launchpad.util import local_now, utcnow
from tests.conftest import PROFILE


def _ready(db, n=3):
    for i in range(n):
        db.add(Job(key=f"k{i}", source="seek", url=f"https://e.com/{i}", title=f"Retail {i}", company=f"C{i}",
                   company_key=f"c{i}", lane="runner", status="ready", ats="greenhouse", score=0.8,
                   posted_at=utcnow() - timedelta(hours=1)))
    db.commit()


def test_lane_switch_stops_planning_and_classifying(db, client):
    _ready(db)
    r = client.put("/api/settings/lanes", json={"runner": False})
    assert r.status_code == 200 and r.json()["runner"] is False
    prefs = get_prefs(db)
    assert all(c["lane"] == "coach" for c in enabled_categories(prefs))
    res = plan_today(db)
    assert res["planned"] == 0 and "off" in res["skipped"]
    client.put("/api/settings/lanes", json={"runner": True})
    with patch("launchpad.runner.planner.local_now",
               return_value=local_now().replace(hour=9, minute=0, second=0, microsecond=0)):
        assert plan_today(db, seed=1)["auto"] == 3


def test_switching_auto_apply_off_returns_planned_items(db, client):
    _ready(db)
    with patch("launchpad.runner.planner.local_now",
               return_value=local_now().replace(hour=9, minute=0, second=0, microsecond=0)):
        plan_today(db, seed=1)
    client.put("/api/settings/lanes", json={"runner": False})
    db.expire_all()
    assert {q.status for q in db.query(QueueItem)} == {"cancelled"}
    assert {j.status for j in db.query(Job)} == {"ready"}


def test_pay_ceiling_and_it_floor(db):
    prefs = get_prefs(db)
    prefs["pay"].update(max_hourly=60, min_hourly_it=35)
    save_prefs(db, prefs)
    prefs = get_prefs(db)
    hi = Job(key="a", source="t", url="https://e.com/a", title="IT support", company="A", company_key="a",
             lane="coach", is_it=True, job_type="full_time", pay_hourly=80, pay_max=80, pay_period="hour",
             description="IT support role")
    lo = Job(key="b", source="t", url="https://e.com/b", title="IT support", company="B", company_key="b",
             lane="coach", is_it=True, job_type="full_time", pay_hourly=30, pay_max=30, pay_period="hour",
             description="IT support role")
    assert "ceiling" in full_filter(hi, prefs)
    assert "IT floor" in full_filter(lo, prefs)


def test_jobs_filter_by_location_and_pay(db, client):
    for i, (loc, pay) in enumerate((("Melbourne VIC", 32), ("Geelong VIC", 40), ("Sydney NSW", 35))):
        db.add(Job(key=f"j{i}", source="t", url=f"https://e.com/{i}", title="Barista", company=f"C{i}",
                   company_key=f"c{i}", lane="runner", status="ready", location=loc, pay_hourly=pay))
    db.commit()
    r = client.get("/api/jobs", params={"location": "melbourne,geelong", "pay_min": 33}).json()
    assert [j["company"] for j in r["jobs"]] == ["C1"]


def test_blocker_and_human_check_list(db, client):
    assert blocker_for(ApplyResult("needs_you", "A human check (CAPTCHA) appeared and wasn't solved in time.")) \
        == "captcha"
    assert blocker_for(ApplyResult("needs_you", "This site wants you signed in.")) == "login"
    assert blocker_for(ApplyResult("needs_you", "1 question", unanswered=[{"label": "x"}])) == "question"
    _ready(db, 2)
    jobs = db.query(Job).all()
    db.add(QueueItem(job_id=jobs[0].id, planned_for=utcnow(), status="needs_you", blocker="captcha"))
    db.add(QueueItem(job_id=jobs[1].id, planned_for=utcnow(), status="needs_you", blocker="question"))
    db.commit()
    checks = client.get("/api/runner/checks").json()
    assert len(checks) == 1 and checks[0]["blocker"] == "captcha"


def test_reddit_reply_tracking_finds_replies_to_my_comment():
    from launchpad.coach import social
    o = Outreach(kind="forum_reply", platform="reddit", target="https://www.reddit.com/r/x/comments/1/t/",
                 body="Keen on this, I already do cold storage shifts and can start this week.")
    page = [{}, {"data": {"children": [
        {"kind": "t1", "data": {"author": "other", "body": "unrelated", "permalink": "/c/1", "replies": ""}},
        {"kind": "t1", "data": {"author": "me", "body": o.body, "permalink": "/c/2", "replies": {"data": {"children": [
            {"kind": "t1", "data": {"author": "boss", "body": "DM me", "permalink": "/c/3", "replies": ""}}]}}}}]}}]

    class R:
        def raise_for_status(self):
            pass

        def json(self):
            return page

    class C:
        def __init__(self, *a, **k):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *a):
            pass

        async def get(self, *a, **k):
            return R()

    with patch.object(social.httpx, "AsyncClient", C):
        replies = asyncio.run(social._reddit_replies(o))
    assert [r["author"] for r in replies] == ["boss"]


def test_scan_drafts_replies_and_autopilot_respects_cap(db, fake_ai):
    from launchpad.coach import social
    from launchpad.coach.profile import get_profile
    get_profile(db).master = PROFILE
    prefs = get_prefs(db)
    prefs["social"]["autopilot"]["reddit"] = True
    prefs["social"]["daily_cap"]["reddit"] = 1
    save_prefs(db, prefs)
    posts = [{"url": f"https://www.reddit.com/r/m/comments/{i}/", "author": "a", "text": "Hiring casuals"} for i in
             range(3)]
    fake_ai.reply(json.dumps({"keep": [{"i": 0, "why": "fits", "reply": "Keen, I can start now."},
                                       {"i": 2, "why": "fits", "reply": "Happy to help, weekends free."}]}),
                  "Keen, I can start now.", "Happy to help, weekends free.")
    delivered = []

    async def fake_deliver(oid):
        delivered.append(oid)
        s = social.SessionLocal()
        o = s.get(Outreach, oid)
        o.status, o.sent_at = "posted", utcnow()
        s.commit()
        s.close()
        return {"ok": True}

    async def no_posts(prefs):
        return posts

    with patch.object(social, "_reddit_posts", no_posts), \
            patch("launchpad.coach.outreach.deliver", fake_deliver), \
            patch.object(social.asyncio, "sleep", lambda *_: asyncio.sleep(0)), \
            patch("launchpad.coach.social.humanize", lambda t, *a, **k: t):
        res = asyncio.run(social.scan_hiring_posts("reddit"))
    assert res["drafted"] == 2 and res["auto_posted"] == 1 and len(delivered) == 1
    db.expire_all()
    assert db.query(Outreach).filter_by(status="draft").count() == 1


def test_costs_and_dashboard(db, client):
    for d in range(3):
        db.add(AIUsage(created_at=utcnow() - timedelta(days=d), task="coach_tailor", model="claude-sonnet-5-5",
                       cost_usd=0.5))
    db.add(Outreach(kind="email", platform="gmail", target="a@b.com", status="sent", sent_at=utcnow(),
                    reply_count=1))
    db.commit()
    c = client.get("/api/costs").json()
    assert c["by_group"][0]["name"] == "Resumes and letters" and len(c["daily"]) == 30
    d = client.get("/api/dashboard").json()
    assert d["email"]["cold_sent"] == 1 and d["email"]["cold_replied"] == 1
    assert {"lanes", "today", "series", "social", "costs", "insights"} <= set(d)


def test_interview_session_scores_answers(db, client, fake_ai):
    from launchpad.coach.profile import get_profile
    get_profile(db).master = PROFILE
    db.add(Job(key="s", source="t", url="https://e.com/s", title="SOC Analyst", company="CyberCX",
               company_key="cybercx", lane="coach", is_it=True, status="applied"))
    db.commit()
    jid = db.query(Job).first().id
    fake_ai.reply(json.dumps({"feedback": "", "better_answer_hint": "", "score": None,
                              "next_question": "Tell me about yourself."}),
                  json.dumps({"feedback": "Clear.", "better_answer_hint": "Add a number.", "score": 4,
                              "next_question": "How would you triage a phishing alert?"}))
    s = client.post("/api/interview/sessions", json={"job_id": jid, "audience": "recruiter"}).json()
    assert s["turns"][0]["q"] == "Tell me about yourself."
    s = client.post(f"/api/interview/sessions/{s['id']}/answer", json={"answer": "I'm finishing my Master's"}).json()
    assert s["turns"][0]["score"] == 4 and s["score"] == 4 and len(s["turns"]) == 2
    assert db.query(InterviewSession).count() == 1


def test_switched_off_lane_does_not_claim_jobs(db):
    from launchpad.pipeline.normalize import classify
    prefs = get_prefs(db)
    assert classify("SOC Analyst (Graduate)", prefs)[0] == "cyber"
    prefs["lanes"]["coach"] = False
    assert classify("SOC Analyst (Graduate)", prefs) == ("", "", False)
    assert classify("Casual Night Fill", prefs)[0] == "supermarket"


def test_route_finder_prefers_company_careers_then_email(db):
    import httpx

    from launchpad.discovery import route as R
    gh = {"jobs": [{"title": "Casual Barista - Fitzroy", "absolute_url": "https://boards.greenhouse.io/seedco/jobs/1",
                    "location": {"name": "Melbourne"}, "content": "", "updated_at": None}]}

    def handler(req: httpx.Request):
        u = str(req.url)
        if "boards-api.greenhouse.io/v1/boards/seedco/" in u:
            return httpx.Response(200, json=gh)
        if "acmewidgets.com.au/careers" in u:
            return httpx.Response(200, headers={"content-type": "text/html"},
                                  text='<a href="mailto:careers@acmewidgets.com.au">Email us</a>')
        return httpx.Response(404)

    a = Job(key="a", source="Seek", url="https://www.seek.com.au/job/1", apply_url="https://www.seek.com.au/job/1",
            title="Casual Barista", company="Seed Co", company_key="seedco", lane="runner", status="ready")
    b = Job(key="b", source="Seek", url="https://www.seek.com.au/job/2", apply_url="https://www.seek.com.au/job/2",
            title="Picker Packer", company="Acme Widgets", company_key="acmewidgets", lane="runner", status="ready",
            description="Visit https://acmewidgets.com.au to learn more")
    c = Job(key="c", source="LinkedIn", url="https://www.linkedin.com/jobs/view/3", lane="runner", status="ready",
            apply_url="https://jobs.lever.co/zeta/abc", title="Retail Assistant", company="Zeta", company_key="zeta")
    db.add_all([a, b, c])
    db.commit()

    async def public(url):
        return True

    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            for j in (a, b, c):
                await R.resolve(db, j, client)
    with patch.object(R, "is_public_url", public):
        asyncio.run(run())
    assert (a.route, a.ats) == ("ats", "greenhouse") and a.route_url.endswith("/jobs/1")
    assert (b.route, b.route_email) == ("email", "careers@acmewidgets.com.au")
    assert (c.route, c.ats) == ("ats", "lever")


def test_sources_presets_custom_boards_and_lists(client):
    presets = client.get("/api/settings/source-presets").json()
    web3 = next(p for p in presets if p["name"] == "Web3.career")
    assert not web3["added"]
    assert client.post("/api/settings/directories/preset", json={"name": "Web3.career"}).status_code == 200
    assert next(p for p in client.get("/api/settings/source-presets").json() if p["name"] == "Web3.career")["added"]
    r = client.post("/api/settings/directories/board", json={"name": "My board", "url": "https://jobs.example.org/s?q={q}",
                                                            "lanes": ["coach"], "queries": ["soc"]}).json()
    assert r["mode"] == "search" and r["config"]["queries"] == ["soc"]
    r = client.post("/api/settings/directories/bulk", json={"text": "https://jobs.lever.co/canva\nTelstra, https://careers.telstra.com\nnot a url ::"}).json()
    assert r["added"] == 2 and r["feeds"] == 1
    r = client.put(f"/api/settings/directories/{next(d['id'] for d in client.get('/api/settings/directories').json() if d['name'] == 'LinkedIn')}",
                   json={"mode": "auto"})
    assert r.status_code == 422


def test_email_route_writes_application_and_waits_in_test_mode(db, fake_ai):
    from launchpad.coach.profile import get_profile
    from launchpad.runner.worker import process
    get_profile(db).master = PROFILE
    job = Job(key="e", source="Seek", url="https://www.seek.com.au/job/9", title="Casual Barista", company="Bean Co",
              company_key="beanco", lane="runner", status="queued", route="email", route_email="jobs@beanco.com.au",
              route_note="Email address in the ad")
    db.add(job)
    db.commit()
    db.add(QueueItem(job_id=job.id, planned_for=utcnow(), mode="email"))
    db.commit()
    fake_ai.reply(json.dumps({"subject": "Application: Casual Barista - Alex Example", "body": "Hi, I'd like to apply."}),
                  "Hi, I'd like to apply.")
    qid = db.query(QueueItem).first().id
    async def still_open(url):
        return True, ""

    with patch("launchpad.runner.email_apply.humanize", lambda t, *a, **k: t), \
            patch("launchpad.runner.worker.still_open", still_open):
        res = asyncio.run(process(qid, submit=False))
    assert res["status"] == "filled_dry_run"
    o = db.query(Outreach).filter_by(kind="application_email").one()
    assert o.target == "jobs@beanco.com.au" and o.status == "draft"

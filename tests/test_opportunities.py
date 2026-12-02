"""Hiring signals, graduate calendar, agencies, busy seasons, pause, undo window, pipeline, checklist."""
import asyncio
import json
from datetime import date, timedelta
from unittest.mock import patch

from launchpad.coach import agencies as AG
from launchpad.coach import grads as G
from launchpad.coach import signals as SG
from launchpad.db import Agency, GradProgram, Outreach, Signal, SessionLocal
from launchpad.pipeline.prefs import active_season, get_prefs
from launchpad.runner.planner import daily_target
from launchpad.util import utcnow
from tests.conftest import PROFILE


def test_signal_scan_scores_news_and_drafts_cold_email(db, fake_ai):
    from launchpad.coach.profile import get_profile
    get_profile(db).master = PROFILE
    db.commit()
    news = [{"title": "Melbourne cyber startup Acme raises $20m Series A", "url": "https://news.example/a",
             "source": "AFR", "published": utcnow()},
            {"title": "Weather this weekend", "url": "https://news.example/b", "source": "Age", "published": utcnow()}]
    fake_ai.reply(json.dumps({"items": [
        {"i": 0, "company": "Acme Security", "kind": "funding", "score": 9, "why": "Cyber firm hiring after raise",
         "website": "acme.com.au"},
        {"i": 1, "company": "", "kind": "other", "score": 1, "why": ""}]}),
        json.dumps({"subject": "Acme and junior security roles", "body": "Hi team, congratulations on the raise."}))

    async def contacts(db_, company, website):
        return {"domain": "acme.com.au", "careers_url": "https://acme.com.au/careers", "email": "careers@acme.com.au"}

    async def fetch(q):
        return news
    with patch.object(SG, "fetch_news", fetch), patch.object(SG, "_company_contacts", contacts), \
            patch.object(SG, "humanize", lambda t, *a, **k: t, create=True), \
            patch("launchpad.coach.humanize.humanize", lambda t, *a, **k: t):
        r = asyncio.run(SG.scan())
    assert r["strong"] == 1
    s = SessionLocal()
    sig = s.query(Signal).filter_by(company="Acme Security").one()
    assert sig.status == "drafted" and sig.email == "careers@acme.com.au"
    o = s.get(Outreach, sig.outreach_id)
    assert o.status == "draft" and o.target == "careers@acme.com.au" and "Hiring signal" in o.source_note
    assert s.query(Signal).filter_by(status="dismissed").count() == 1
    # a second scan with the same news adds nothing
    with patch.object(SG, "fetch_news", fetch):
        assert asyncio.run(SG.scan())["new"] == 0
    s.close()


def test_signal_email_route_rejects_bad_address(db, client):
    db.add(Signal(key="x", company="Beta", kind="office", title="Beta opens Melbourne office", url="https://n.example/x",
                  score=8, status="new"))
    db.commit()
    sid = db.query(Signal).one().id
    assert client.post(f"/api/signals/{sid}/email", json={"email": "not an email"}).status_code == 422
    assert client.post(f"/api/signals/{sid}/dismiss").json()["status"] == "dismissed"


def test_grad_windows_and_prepare(db, fake_ai):
    G.seed(db)
    p = GradProgram(name="Test Grad", org="Test Org", group="Government", url="https://example.gov.au/grad",
                    opens="03-02", closes="04-14", eligibility=G.CITIZEN_APS)
    db.add(p)
    db.commit()
    assert G.window(p, date(2027, 2, 20)) == {"opens": "2027-03-02", "closes": "2027-04-14", "state": "soon", "days": 10}
    assert G.window(p, date(2027, 3, 10))["state"] == "open"
    assert G.window(p, date(2027, 6, 1))["state"] == "later"     # next year's window
    wrap = GradProgram(name="Wrap", org="X", group="Bank", url="", opens="12-15", closes="01-20")
    assert G.window(wrap, date(2027, 1, 5))["state"] == "open"
    with patch("launchpad.coach.packs.build_pack", lambda *a, **k: None):
        job = G.prepare(db, p)
    assert job.lane == "coach" and job.route == "site" and job.key.startswith(f"grad:{p.id}:")
    assert db.get(GradProgram, p.id).job_id == job.id
    assert db.query(GradProgram).count() >= 18


def test_grad_update_validates_dates(db, client):
    G.seed(db)
    gid = db.query(GradProgram).first().id
    assert client.put(f"/api/grads/{gid}", json={"opens": "13-40"}).status_code == 422
    r = client.put(f"/api/grads/{gid}", json={"opens": "02-01", "closes": "03-01", "status": "hidden"}).json()
    assert r["opens"] == "02-01" and r["status"] == "hidden" and r["confirmed"] is False


def test_agency_watch_due_and_validation(db, client):
    AG.seed(db)
    a = db.query(Agency).filter_by(name="Hays").one()
    assert not AG.due(a)
    r = client.put(f"/api/agencies/{a.id}", json={"registered": True, "watching": True, "refresh_days": 30}).json()
    assert r["watching"] and r["registered_at"] and not r["update_due"]
    assert client.put(f"/api/agencies/{a.id}", json={"consultant_email": "nope"}).status_code == 422
    db.expire_all()
    a = db.get(Agency, a.id)
    a.registered_at = utcnow() - timedelta(days=40)
    db.commit()
    assert AG.due(a)
    # no consultant email: update-now just marks it updated
    r = client.post(f"/api/agencies/{a.id}/update-now").json()
    assert r["detail"] == "Marked as updated" and not r["update_due"]


def test_busy_season_raises_target_within_max(db):
    prefs = get_prefs(db)
    assert active_season(prefs, date(2026, 10, 1))["name"] == "Christmas casuals"
    assert active_season(prefs, date(2026, 8, 1)) is None
    with patch("launchpad.pipeline.prefs.local_now", create=True), \
            patch("launchpad.pipeline.prefs.active_season", lambda p, today=None: {"boost": 1.5}):
        prefs["runner"].update(daily_target=40, max_daily=50, adaptive=False)
        assert daily_target(db, prefs) == 50
        prefs["runner"]["daily_target"] = 20
        assert daily_target(db, prefs) == 30


def test_seasons_validation(client):
    bad = {"seasons": [{"name": "x", "start": "9-1", "end": "10-01", "boost": 1.2, "queries": []}]}
    assert client.put("/api/settings/preferences", json=bad).status_code == 422
    big = {"seasons": [{"name": "x", "start": "09-01", "end": "10-01", "boost": 5, "queries": []}]}
    assert client.put("/api/settings/preferences", json=big).status_code == 422


def test_approve_waits_and_undo_returns_to_draft(db, client):
    db.add(Outreach(kind="email", platform="gmail", target="hr@example.com", subject="Hi", body="Hello", status="draft"))
    db.add(Outreach(kind="email", platform="gmail", target="hr2@example.com", subject="Hi", body="Hello", status="draft"))
    db.commit()
    ids = [o.id for o in db.query(Outreach).all()]
    with patch("launchpad.api.routes_coach.spawn", lambda c: c.close()):
        r = client.post("/api/outreach/approve-batch", json={"ids": ids}).json()
    assert r["approved"] == ids and r["undo_seconds"] == 30
    db.expire_all()
    assert all(o.status == "approved" and o.send_after > utcnow() for o in db.query(Outreach).all())
    assert client.post("/api/outreach/undo", json={"ids": ids[:1]}).json()["undone"] == ids[:1]
    db.expire_all()
    assert db.get(Outreach, ids[0]).status == "draft"
    # once the window has passed, undo is refused
    o = db.get(Outreach, ids[1])
    o.send_after = utcnow() - timedelta(seconds=1)
    db.commit()
    assert client.post("/api/outreach/undo", json={"ids": [ids[1]]}).status_code == 409


def test_pause_holds_due_messages(db, client):
    from launchpad.coach import outreach as OU
    db.add(Outreach(kind="email", platform="gmail", target="hr@example.com", subject="Hi", body="Hello",
                    status="approved", send_after=utcnow() - timedelta(minutes=1)))
    db.commit()
    sent = []

    async def fake_deliver(oid):
        sent.append(oid)
    assert client.put("/api/pause", json={"paused": True, "hours": 2}).json()["paused"]
    assert client.get("/api/pause").json()["paused"]
    with patch.object(OU, "deliver", fake_deliver):
        assert asyncio.run(OU.deliver_due()) == 0
        client.put("/api/pause", json={"paused": False})
        assert asyncio.run(OU.deliver_due()) == 1
    assert sent


def test_pipeline_manual_add_and_move(db, client):
    j = client.post("/api/jobs/manual", json={"title": "Service desk analyst", "company": "Gamma", "lane": "coach"}).json()
    assert client.post("/api/jobs/manual", json={"title": "Service desk analyst", "company": "Gamma"}).status_code == 409
    assert client.post("/api/jobs/manual", json={"title": "", "company": "x"}).status_code == 422
    cols = {c["key"]: c for c in client.get("/api/pipeline").json()}
    assert [x["id"] for x in cols["applied"]["jobs"]] == [j["id"]]
    client.post(f"/api/jobs/{j['id']}/status", json={"outcome": "interview"})
    cols = {c["key"]: c for c in client.get("/api/pipeline").json()}
    assert cols["interview"]["jobs"][0]["id"] == j["id"] and not cols["applied"]["jobs"]


def test_checklist_and_dashboard_opportunities(db, client):
    c = client.get("/api/checklist").json()
    assert c["total"] == 8 and not c["dismissed"]
    client.post("/api/checklist", json={"signins": True})
    assert next(i for i in client.get("/api/checklist").json()["items"] if i["key"] == "signins")["done"]
    d = client.get("/api/dashboard").json()
    assert {"signals", "grads", "agencies_due", "season", "paused"} <= d.keys()

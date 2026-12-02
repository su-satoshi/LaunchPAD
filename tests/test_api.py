from launchpad.db import Job, Outreach, QueueItem
from launchpad.util import utcnow


def test_request_guard(client):
    assert client.post("/api/search", headers={"Origin": "https://evil.example"}).status_code == 403
    assert client.post("/api/search", headers={"Sec-Fetch-Site": "cross-site"}).status_code == 403
    assert client.get("/api/health", headers={"Host": "attacker.example"}).status_code == 403
    assert client.get("/api/health").json()["status"] == "ok"


def test_today_and_settings(client, profile):
    t = client.get("/api/today").json()
    assert t["profile_ready"] and t["runner_mode"] == "dry_run" and "cost" in t
    prefs = client.get("/api/settings/preferences").json()
    assert prefs["pay"]["min_hourly_non_it"] == 30
    bad = client.put("/api/settings/preferences", json={"categories": [{"key": "x", "lane": "nope"}]})
    assert bad.status_code == 422
    dirs = client.get("/api/settings/directories").json()
    assert any(d["name"] == "Seek" and d["kind"] == "seek" for d in dirs)


def test_add_careers_page_detects_ats(client):
    d = client.post("/api/settings/directories", json={"name": "Acme", "url": "https://jobs.lever.co/acme"}).json()
    assert d["kind"] == "ats" and d["mode"] == "auto" and d["config"]["ats"] == "lever"
    seek = next(x for x in client.get("/api/settings/directories").json() if x["name"] == "Seek")
    assert client.put(f"/api/settings/directories/{seek['id']}", json={"mode": "auto"}).status_code == 422


def test_answers_go_to_bank_and_retry(client, db, profile):
    j = Job(key="q", source="t", url="https://e.com/q", title="Retail", company="A", company_key="a",
            lane="runner", status="needs_you")
    db.add(j)
    db.commit()
    q = QueueItem(job_id=j.id, planned_for=utcnow(), status="needs_you")
    db.add(q)
    db.commit()
    r = client.post(f"/api/runner/items/{q.id}/answers",
                    json={"answers": {"Do you hold a forklift licence?": "No"}}).json()
    assert r["status"] == "planned"
    prof = client.get("/api/settings/profile").json()["master"]
    assert prof["answers"]["Do you hold a forklift licence?"] == "No"


def test_outreach_needs_approval(client, db):
    o = Outreach(kind="email", platform="gmail", target="hr@example.com", subject="Hi", body="Hello")
    db.add(o)
    db.commit()
    assert client.get("/api/outreach?status=draft").json()[0]["status"] == "draft"
    r = client.put(f"/api/outreach/{o.id}", json={"body": "Edited"}).json()
    assert r["body"] == "Edited" and r["status"] == "draft"


def test_files_are_confined_to_data_dir(client, db):
    j = Job(key="f", source="t", url="https://e.com/f", title="x", company="A", company_key="a")
    db.add(j)
    db.commit()
    q = QueueItem(job_id=j.id, planned_for=utcnow(), screenshot="/etc/passwd")
    db.add(q)
    db.commit()
    assert client.get(f"/api/files/screenshot/{q.id}").status_code == 404

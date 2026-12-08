"""Site sign-ins: status from the profile's cookie list, manual marks, only known sites."""
import sqlite3
import time

from launchpad.browser import signins
from launchpad.config import get_settings


def _cookies(rows):
    d = get_settings().profile_dir / "Default" / "Network"
    d.mkdir(parents=True, exist_ok=True)
    p = d / "Cookies"
    if p.exists():
        p.unlink()
    con = sqlite3.connect(p)
    con.execute("CREATE TABLE cookies (host_key TEXT, name TEXT, expires_utc INTEGER, encrypted_value BLOB)")
    con.executemany("INSERT INTO cookies VALUES (?,?,?,x'00')", rows)
    con.commit()
    con.close()


def test_status_reads_signin_cookies_and_expiry(db):
    future = int((time.time() + 11644473600 + 86400) * 1_000_000)
    past = int((time.time() + 11644473600 - 86400) * 1_000_000)
    _cookies([(".www.linkedin.com", "li_at", future), (".x.com", "auth_token", past),
              (".evil-linkedin.com", "li_at", future)])
    sites = {s["key"]: s for s in signins.status()["sites"]}
    assert sites["linkedin"]["signed_in"] and sites["linkedin"]["how"] == "checked"
    assert not sites["x"]["signed_in"]                       # expired
    assert not sites["reddit"]["signed_in"]
    assert sites["seek"]["checkable"] is False and not sites["seek"]["signed_in"]


def test_lookalike_domain_does_not_count(db):
    future = int((time.time() + 11644473600 + 86400) * 1_000_000)
    _cookies([(".notlinkedin.com", "li_at", future)])
    assert not next(s for s in signins.status()["sites"] if s["key"] == "linkedin")["signed_in"]


def test_mark_and_routes(db, client):
    assert client.post("/api/settings/login", json={"site": "example"}).status_code == 422
    assert client.post("/api/settings/login", json={"url": "https://evil.example/login"}).status_code == 422
    r = client.post("/api/settings/signins/seek/mark", json={"signed_in": True}).json()
    seek = next(s for s in r["sites"] if s["key"] == "seek")
    assert seek["signed_in"] and seek["how"] == "you"
    assert client.post("/api/settings/signins/nope/mark", json={"signed_in": True}).status_code == 404
    assert client.get("/api/settings/signins").json()["window_open"] is False

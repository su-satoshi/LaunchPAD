"""Easy setup: API key and Gmail from the website, stored safely, never sent back."""
import logging
import os
import stat
from unittest.mock import patch

import pytest

from launchpad.config import get_settings
from launchpad.security import envfile, secrets

KEY = "sk-ant-api03-" + "a" * 40


@pytest.fixture
def env(tmp_path, monkeypatch):
    p = tmp_path / ".env"
    p.write_text("DATA_DIR=./data\nANTHROPIC_API_KEY=\n# a comment\n")
    monkeypatch.chdir(tmp_path)              # Settings reads .env from the folder LaunchPAD runs in
    monkeypatch.setattr(secrets, "_keychain", lambda: None)        # no Keychain here: falls back to .env
    secrets._cache.clear()
    yield p
    secrets._cache.clear()
    os.environ["ANTHROPIC_API_KEY"] = "sk-ant-test-key-not-real-0000000"
    os.environ.pop("GMAIL_APP_PASSWORD", None)
    os.environ.pop("GMAIL_ADDRESS", None)
    get_settings.cache_clear()


def test_env_writer_refuses_injection_and_keeps_other_lines(env):
    for bad in ["sk-ant-abc\nRUNNER_MODE=live", "sk-ant-" + "a" * 30 + " x", "not-a-key"]:
        with pytest.raises(ValueError):
            envfile.set_env({"ANTHROPIC_API_KEY": bad})
    with pytest.raises(ValueError):
        envfile.set_env({"RUNNER_MODE": "live"})                     # only known keys
    envfile.set_env({"ANTHROPIC_API_KEY": KEY})
    text = env.read_text()
    assert f"ANTHROPIC_API_KEY={KEY}" in text and "# a comment" in text and "DATA_DIR=./data" in text
    assert stat.S_IMODE(env.stat().st_mode) == 0o600


def test_key_route_checks_with_anthropic_and_never_echoes(env, client):
    import anthropic
    assert client.put("/api/settings/anthropic-key", json={"key": "hello"}).status_code == 422

    class Bad:
        def __init__(self, **kw):
            self.models = self

        def list(self, **kw):
            raise anthropic.AuthenticationError("bad", response=__import__("httpx").Response(
                401, request=__import__("httpx").Request("GET", "https://x")), body=None)

    class Good(Bad):
        def list(self, **kw):
            return []
    with patch("anthropic.Anthropic", Bad):
        r = client.put("/api/settings/anthropic-key", json={"key": KEY})
    assert r.status_code == 422 and KEY not in r.text
    with patch("anthropic.Anthropic", Good):
        r = client.put("/api/settings/anthropic-key", json={"key": KEY})
    assert r.status_code == 200 and KEY not in r.text
    assert get_settings().anthropic_api_key == KEY
    s = client.get("/api/settings/setup").json()
    assert s["anthropic_key"] is True and KEY not in str(s)
    assert KEY not in client.get("/api/settings/status").text


def test_email_route_tests_login_and_hides_password(env, client):
    pw = "abcd efgh ijkl mnop"
    assert client.put("/api/settings/email", json={"address": "me@gmail.com", "app_password": "short"}).status_code == 422
    with patch("launchpad.inbox.mailbox.test_login", side_effect=ValueError("Gmail didn't accept that")):
        r = client.put("/api/settings/email", json={"address": "me@gmail.com", "app_password": pw})
    assert r.status_code == 422 and "abcdefgh" not in r.text
    with patch("launchpad.inbox.mailbox.test_login", return_value=None):
        r = client.put("/api/settings/email", json={"address": "Me@Gmail.com", "app_password": pw})
    assert r.status_code == 200
    s = client.get("/api/settings/setup").json()
    assert s["email"] == {"connected": True, "mode": "app_password", "address": "me@gmail.com"}
    assert "abcdefghijklmnop" not in str(s)
    from launchpad.inbox.gmail import gmail_ready
    assert gmail_ready()
    client.delete("/api/settings/email")
    assert not client.get("/api/settings/setup").json()["email"]["connected"]


def test_placeholder_key_is_ignored(env, monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-...")
    get_settings.cache_clear()
    assert get_settings().anthropic_api_key == ""


def test_logs_hide_keys(caplog):
    f = secrets.Redact()
    rec = logging.LogRecord("x", logging.INFO, __file__, 1, "calling with %s", (KEY,), None)
    f.filter(rec)
    assert KEY not in rec.getMessage() and "sk-ant-[hidden]" in rec.getMessage()


def test_imap_ids_match_gmail_api_hex():
    from launchpad.inbox.mailbox import _ids
    meta = b'1 (X-GM-THRID 1794852466738000001 X-GM-MSGID 1794852466738000002 UID 5 BODY[] {10}'
    mid, tid = _ids(meta)
    assert mid == format(1794852466738000002, "x") and tid == format(1794852466738000001, "x")

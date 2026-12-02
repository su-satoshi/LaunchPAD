"""Apply engine against local form fixtures in real headless Chrome (skipped when Chrome isn't installed)."""
import os
import threading
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

from launchpad.runner.engine import apply_to_job

from .conftest import PROFILE

pytestmark = pytest.mark.skipif(not os.environ.get("CHROME_PATH"), reason="Google Chrome not installed")
FIX = Path(__file__).parent / "fixtures"


class Quiet(SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


@pytest.fixture(scope="module")
def site():
    srv = ThreadingHTTPServer(("127.0.0.1", 0), partial(Quiet, directory=str(FIX)))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{srv.server_port}/"
    srv.shutdown()


@pytest.fixture
def resume(tmp_path):
    from launchpad.coach.resumes import base_content, render
    return render(PROFILE, base_content(PROFILE, "retail"), "test_resume")


@pytest.fixture(autouse=True)
def allow_local_pages(monkeypatch):
    """The fixtures are served from 127.0.0.1, which the engine refuses in real use (private address)."""
    async def public(url):
        return True
    monkeypatch.setattr("launchpad.security.urls.is_public_url", public)


def _job(url):
    return {"id": 1, "title": "Casual Retail", "company": "Test", "url": url, "apply_url": url, "ats": ""}


async def test_dry_run_fills_but_does_not_submit(site, resume, fake_ai):
    r = await apply_to_job(_job(site + "form_ok.html"), PROFILE, resume, submit=False)
    assert r.status == "filled_dry_run" and "resume" in r.filled and "consent" in r.filled
    assert Path(r.screenshot).exists()


async def test_live_submit_is_confirmed(site, resume, fake_ai):
    r = await apply_to_job(_job(site + "form_ok.html"), PROFILE, resume, submit=True)
    assert r.status == "applied"


async def test_unknown_required_question_pauses(site, resume, fake_ai):
    fake_ai.reply('{"answers": {}}')          # AI can't answer it from the profile either
    r = await apply_to_job(_job(site + "form_unknown.html"), PROFILE, resume, submit=True)
    assert r.status == "needs_you" and "forklift" in r.unanswered[0]["label"].lower()


async def test_consent_needs_your_permission(site, resume, fake_ai):
    p = {**PROFILE, "answers": {k: v for k, v in PROFILE["answers"].items() if "consent" not in k}}
    fake_ai.reply('{"answers": {}}')
    r = await apply_to_job(_job(site + "form_ok.html"), p, resume, submit=True)
    assert r.status == "needs_you" and "privacy" in r.unanswered[0]["label"].lower()

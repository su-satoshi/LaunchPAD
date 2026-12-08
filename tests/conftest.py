"""Isolated data folder, no scheduler, fake AI client, no real network."""
import os
import tempfile
from pathlib import Path
from types import SimpleNamespace

import pytest

_TMP = Path(tempfile.mkdtemp(prefix="launchpad-tests-"))
os.environ.update({
    "DATA_DIR": str(_TMP), "SCHEDULER_ENABLED": "false", "ANTHROPIC_API_KEY": "sk-ant-test-key-not-real-0000000",
    "ALLOWED_HOSTS": "localhost,127.0.0.1,testserver", "NTFY_URL": "", "AI_MONTHLY_BUDGET_USD": "5",
    "AI_USE_BATCH": "false", "RUNNER_HEADLESS": "true",
})
if Path("/usr/bin/google-chrome").exists():
    os.environ["CHROME_PATH"] = "/usr/bin/google-chrome"

from launchpad.ai import client as ai_client  # noqa: E402
from launchpad.db import Base, SessionLocal, engine, init_db  # noqa: E402


class FakeAI:
    """Anthropic stand-in. Push replies with .reply(text); every call is recorded in .calls."""

    def __init__(self):
        self.replies: list = []
        self.calls: list[dict] = []
        self.messages = SimpleNamespace(create=self._create, batches=SimpleNamespace())

    def reply(self, *texts):
        self.replies.extend(texts)

    def _create(self, **kw):
        # Accept exactly what the real SDK accepts, so an unsupported argument fails here, not on your Mac.
        import inspect

        import anthropic
        allowed = set(inspect.signature(anthropic.resources.Messages.create).parameters) - {"self"}
        bad = set(kw) - allowed
        assert not bad, f"messages.create() would reject {sorted(bad)}"
        self.calls.append(kw)
        text = self.replies.pop(0) if self.replies else "{}"
        if callable(text):
            text = text(kw)
        return SimpleNamespace(content=[SimpleNamespace(text=text)], model=kw["model"],
                               usage=SimpleNamespace(input_tokens=1000, output_tokens=200,
                                                     cache_read_input_tokens=0, cache_creation_input_tokens=0))


@pytest.fixture
def fake_ai():
    f = FakeAI()
    ai_client.set_client(f)
    yield f
    ai_client.set_client(None)


@pytest.fixture(autouse=True)
def fresh_db():
    Base.metadata.drop_all(bind=engine())
    init_db()
    yield


@pytest.fixture
def db():
    s = SessionLocal()
    try:
        yield s
    finally:
        s.close()


@pytest.fixture
def client():
    from fastapi.testclient import TestClient

    from launchpad.api.app import app
    with TestClient(app, base_url="http://testserver", headers={"X-LaunchPAD": "1"}) as c:
        yield c


PROFILE = {
    "name": "Alex Example", "email": "alex@example.com", "phone": "0412 345 678", "location": "Melbourne, VIC",
    "links": {"linkedin": "https://linkedin.com/in/alexexample", "github": "", "portfolio": "", "website": ""},
    "summary": "Customer-focused retail team member and cybersecurity student.",
    "work_rights": "Full work rights", "availability": "Weekends and evenings",
    "experience": [
        {"title": "Store Team Member", "company": "Supermarket Co", "start": "Mar 2025", "end": "",
         "highlights": ["Served 200+ customers per shift", "Handled cash and stock rotation"],
         "tags": ["retail", "customer"]},
        {"title": "IT Support Officer", "company": "EdTech Co", "start": "2023-01", "end": "2024-01",
         "highlights": ["Resolved tickets for 10+ staff", "Managed Microsoft 365 accounts"],
         "tags": ["it", "support"]},
    ],
    "education": [{"degree": "Master of Cybersecurity", "institution": "RMIT University", "start": "2025",
                   "end": "2026"}],
    "skills": {"technical": ["Linux", "Networking"], "security": ["Wireshark"], "design": ["Figma"],
               "customer": ["POS", "Customer service"], "tools": ["Excel"]},
    "certifications": [], "projects": [], "volunteering": [],
    "answers": {"Do you have the right to work in Australia?": "Yes",
                "Are you available to work weekends?": "Yes",
                "Tick required privacy / consent checkboxes on applications?": "Yes"},
}


@pytest.fixture
def profile(db):
    from launchpad.coach.profile import get_profile
    row = get_profile(db)
    row.master = dict(PROFILE)
    row.resume_text = "resume text " * 50
    db.commit()
    return PROFILE

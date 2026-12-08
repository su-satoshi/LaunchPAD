"""Regression tests for bugs that reached a real install."""
import asyncio
from unittest.mock import patch

import anthropic
import httpx

from launchpad.ai import client as C


def test_ai_call_with_temperature_is_accepted_by_the_sdk(fake_ai):
    """Every AI step failed on the Mac: 'Messages.create() got an unexpected keyword argument temperature'."""
    fake_ai.reply('{"ok": true}')
    assert C.ask_json("probe", "say ok", tier="fast", temperature=0) == {"ok": True}
    assert "temperature" not in fake_ai.calls[0]


def test_ai_errors_read_as_what_to_do():
    req = httpx.Request("POST", "https://api.anthropic.com/v1/messages")
    auth = anthropic.AuthenticationError("bad key", response=httpx.Response(401, request=req), body=None)
    assert "Set up page" in C._friendly(auth)
    conn = anthropic.APIConnectionError(request=req)
    assert "internet" in C._friendly(conn)


def test_kickoff_keeps_going_when_optimising_fails(db, fake_ai):
    """One failed AI step stopped 'Optimise and start' before it ever searched."""
    from launchpad.coach import kickoff as K
    from launchpad.coach.profile import get_profile
    from launchpad.db import kv_get
    from tests.conftest import PROFILE
    get_profile(db).master = PROFILE
    db.commit()

    async def no_search(**kw):
        return {"new": 3}

    def boom():
        raise C.AIUnavailable("Anthropic didn't accept your API key. Add a new one on the Set up page.")
    with patch.object(K, "optimise_profile", boom), patch("launchpad.pipeline.run.run_search", no_search), \
            patch("launchpad.runner.planner.plan_today", lambda db: {"planned": 0}), \
            patch("launchpad.coach.packs.build_daily_packs", lambda: {"built": 0}):
        asyncio.run(K.kickoff(runner=True, coach=True))
    db.expire_all()
    steps = kv_get(db, "kickoff")["steps"]
    assert steps["optimise"]["state"] == "failed" and "Set up page" in steps["optimise"]["detail"]
    assert steps["search"]["state"] == "done" and steps["packs"]["state"] == "done"

import json
import re

import pytest

from launchpad.ai import AIBudgetExceeded, ask
from launchpad.ai.client import cost_usd, month_spend
from launchpad.db import AIUsage, Job
from launchpad.pipeline.score import score_pending
from launchpad.util import utcnow


def test_cost_model():
    assert cost_usd("claude-haiku-5-5", 100_000, 0) == pytest.approx(0.01)
    assert cost_usd("claude-sonnet-5-5", 0, 1_000_000) == pytest.approx(10.0)
    # Haiku prompts over 100k tokens cost 5x
    assert cost_usd("claude-haiku-5-5", 200_000, 0) == pytest.approx(0.10)
    assert cost_usd("claude-sonnet-5-5", 1_000_000, 0, batch=True) == pytest.approx(1.0)


def test_usage_recorded_and_budget_enforced(fake_ai, db):
    fake_ai.reply("hello")
    assert ask("t", "hi", tier="write") == "hello"
    assert db.query(AIUsage).count() == 1 and month_spend() > 0
    db.add(AIUsage(task="x", model="claude-sonnet-5-5", cost_usd=10.0, created_at=utcnow()))
    db.commit()
    with pytest.raises(AIBudgetExceeded):
        ask("t", "again")


def test_model_routing(fake_ai):
    ask("a", "x", tier="fast")
    ask("b", "x", tier="write")
    ask("c", "x", tier="deep")
    assert [c["model"] for c in fake_ai.calls] == ["claude-haiku-5-5", "claude-sonnet-5-5", "claude-opus-5-5"]


def test_scoring_routes_jobs(fake_ai, db, profile):
    a = Job(key="a", source="t", url="https://e.com/a", title="Casual Retail Assistant", company="Kmart",
            company_key="kmart", lane="runner", category="retail", job_type="casual", status="to_score")
    b = Job(key="b", source="t", url="https://e.com/b", title="Casual Barista", company="Cafe", company_key="cafe",
            lane="runner", category="hospitality", job_type="casual", status="to_score")
    db.add_all([a, b])
    db.commit()
    def by_title(kw):
        blocks = re.findall(r"<JOB i=(\d+)[^>]*>\nTitle: ([^\n]+)", kw["messages"][0]["content"])
        return json.dumps([{"i": int(i), "score": 0.8, "eligible": True} if "Retail" in t else
                           {"i": int(i), "score": 0.7, "eligible": False, "blockers": ["needs RSA"]}
                           for i, t in blocks])
    fake_ai.reply(by_title)
    res = score_pending(db)
    db.refresh(a)
    db.refresh(b)
    assert res["scored"] == 2
    assert a.status == "ready", a.filter_reason
    assert a.score == 0.8
    assert b.status == "skipped" and "RSA" in b.filter_reason
    # profile went in a cached system block
    sys_blocks = fake_ai.calls[0]["system"]
    assert any(blk.get("cache_control") for blk in sys_blocks)

import json
from unittest.mock import patch

from launchpad.db import Job
from launchpad.discovery.base import RawJob
from launchpad.pipeline.run import run_search
from launchpad.util import utcnow

LONG = " Great team, flexible rosters, training provided." * 20


async def fake_fetch(kind, cfg, name, query, location):
    if kind != "seek":
        return []
    return [
        RawJob(title="Casual Retail Assistant", company="Kmart", url="https://www.seek.com.au/job/1",
               location="Melbourne VIC", description="Casual role $34.76 per hour." + LONG, posted_at=utcnow(),
               job_type_hint="Casual/Vacation", ats="seek"),
        RawJob(title="Casual Retail Assistant", company="Kmart Australia", url="https://au.indeed.com/x",
               location="Melbourne, VIC", description="dup" + LONG, posted_at=utcnow()),
        RawJob(title="Senior Accountant", company="Big4", url="https://www.seek.com.au/job/2", location="Melbourne"),
        RawJob(title="Graduate SOC Analyst", company="SecCo", url="https://www.seek.com.au/job/3",
               location="Melbourne VIC", description="Graduate program." + LONG, posted_at=utcnow()),
        RawJob(title="Casual Barista", company="Cafe", url="https://www.seek.com.au/job/4", location="Sydney NSW"),
    ]


async def test_search_cycle_filters_before_ai(fake_ai, db, profile):
    fake_ai.reply(lambda kw: json.dumps([{"i": i, "score": 0.8, "eligible": True} for i in range(10)]))
    fake_ai.reply(lambda kw: json.dumps([{"i": i, "score": 0.8, "eligible": True} for i in range(10)]))
    from launchpad.discovery.directories import seed_directories
    seed_directories(db)
    with patch("launchpad.pipeline.run.fetch_directory", fake_fetch), \
         patch("launchpad.pipeline.run.asyncio.sleep", return_value=None):
        res = await run_search()
    jobs = {j.title + "|" + j.company: j for j in db.query(Job).all()}
    assert len([j for j in jobs.values() if j.title == "Casual Retail Assistant"]) == 1   # deduped across boards
    assert jobs["Senior Accountant|Big4"].status == "filtered"
    assert jobs["Casual Barista|Cafe"].status == "filtered"                               # location
    assert jobs["Casual Retail Assistant|Kmart"].status == "ready"
    assert jobs["Graduate SOC Analyst|SecCo"].lane == "coach"
    # only the 2 survivors were sent to the AI, in one scoring call
    assert res["to_score"] == 2 and len(fake_ai.calls) == 1

"""A search reports its phase, the site it's reading and live counts, then finishes with a summary."""
import asyncio
from unittest.mock import patch

from launchpad.discovery.directories import seed_directories
from launchpad.pipeline import run as R


def test_search_reports_progress_and_finishes(db, client, fake_ai):
    seed_directories(db)
    seen = []

    async def fetch(kind, config, name, query, location):
        seen.append(dict(R.search_status()))
        from launchpad.discovery.base import RawJob
        return [RawJob(title="Casual Pick Packer", company=f"Acme {name}", url=f"https://jobs.example/{len(seen)}",
                       location="Melbourne VIC", description="Casual role, $32 per hour.")]

    async def no_sleep(*a, **k):
        return None
    with patch.object(R, "fetch_directory", fetch), patch.object(R.asyncio, "sleep", no_sleep), \
            patch.object(R, "_hydrate", lambda j, c: no_sleep()), \
            patch("launchpad.discovery.route.resolve_pending", lambda db: no_sleep()), \
            patch("launchpad.api.routes_core.spawn", lambda c: c.close()):
        r = client.post("/api/search").json()
        assert r["started"] and r["status"]["running"]            # shown straight away
        res = asyncio.run(R.run_search(manual=True))
    mid = seen[0]
    assert mid["running"] and mid["phase"] == "sources" and mid["source_total"] >= 1 and mid["source"]
    done = client.get("/api/search/status").json()
    assert not done["running"] and done["phase"] == "done" and done["last"]["found"] == res["found"] > 0
    assert [p["key"] for p in done["phases"]] == ["sources", "reading", "scoring", "routes", "planning"]

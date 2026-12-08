"""Title matching forgives plurals and word forms; old saved groups are upgraded; left-out jobs come back."""
from launchpad.db import Job, Preferences
from launchpad.pipeline.normalize import classify
from launchpad.pipeline.prefs import DEFAULT_PREFS, PREFS_VERSION, get_prefs
from launchpad.pipeline.run import recheck_filtered


def test_real_titles_land_in_a_group():
    for title, cat in [("Pick Packers - Ashwood", "warehouse"), ("Storeman", "warehouse"),
                       ("Casual Forklift Driver – Pathway to Full-Time", "warehouse"),
                       ("Desktop\xa0Engineer\xa0/\xa0Endpoint\xa0Administrator", "it_support"),
                       ("Security Operations Analyst", "cyber"), ("IT Coordinator", "it_support"),
                       ("Receptionist", "customer_service"), ("Junior Subway Sandwich Artist", "hospitality")]:
        assert classify(title, DEFAULT_PREFS)[0] == cat, title
    assert classify("Tele-Health Veterinary Nurse", DEFAULT_PREFS)[0] == ""
    assert classify("Social Media Coordinator", DEFAULT_PREFS)[0] != "cyber"      # 'soc' is a whole word only


def test_old_groups_are_upgraded_keeping_your_extras(db):
    old = {"categories": [
        {"key": "it", "lane": "coach", "enabled": True, "titles": ["it support", "my special title"], "queries": []},
        {"key": "warehouse", "lane": "runner", "enabled": False, "titles": ["picker"], "queries": []},
        {"key": "mine", "label": "Mine", "lane": "runner", "enabled": True, "titles": ["dog walker"], "queries": []}]}
    db.add(Preferences(id=1, data=old))
    db.commit()
    p = get_prefs(db)
    keys = {c["key"]: c for c in p["categories"]}
    assert "cyber" in keys and "supermarket" in keys and "it" not in keys
    assert "my special title" in keys["it_support"]["titles"]
    assert keys["warehouse"]["enabled"] is False and "mine" in keys
    assert db.get(Preferences, 1).data["_version"] == PREFS_VERSION


def test_left_out_jobs_get_a_second_look(db):
    j = Job(key="k1", source="Seek", url="https://e.com/1", title="Pick Packers", company="Acme", company_key="acme",
            location="Melbourne VIC", status="filtered", filter_reason="title outside your categories", description="")
    db.add(j)
    db.commit()
    assert recheck_filtered(db) == 1
    db.refresh(j)
    assert j.status == "to_hydrate" and j.lane == "runner"

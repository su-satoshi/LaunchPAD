from datetime import timedelta
from unittest.mock import patch

from launchpad.db import Job, QueueItem
from launchpad.runner.planner import plan_today
from launchpad.util import local_now, to_local, utcnow


def _ready(db, n, company="Kmart", ats="greenhouse", score=0.8, age_h=1):
    for i in range(n):
        db.add(Job(key=f"{company}{ats}{i}", source="t", url=f"https://e.com/{company}{i}", title=f"Retail {i}",
                   company=company, company_key=company.lower(), lane="runner", status="ready", ats=ats, score=score,
                   posted_at=utcnow() - timedelta(hours=age_h)))
    db.commit()


def _at(hour):
    return local_now().replace(hour=hour, minute=0, second=0, microsecond=0)


def test_spread_caps_and_no_padding(db):
    for c in ("A", "B", "C", "D", "E"):
        _ready(db, 3, company=c)
    with patch("launchpad.runner.planner.local_now", return_value=_at(7)):
        res = plan_today(db, seed=1)
    items = db.query(QueueItem).all()
    # 1 per company per day -> 5 applications, not 15, and no padding to the target of 40
    assert res["auto"] == 5 and len(items) == 5
    hours = sorted(to_local(q.planned_for).hour for q in items)
    assert hours[0] >= 8 and hours[-1] < 20
    assert len(set(hours)) >= 3                       # spread across the day, not a burst


def test_routes_decide_how_to_apply_and_boards_are_never_used(db):
    _ready(db, 1, company="X", ats="seek")          # board only, no route found yet: not planned
    _ready(db, 1, company="Y", ats="lever")         # straight from a company careers feed: auto
    _ready(db, 1, company="W", ats="seek")
    _ready(db, 1, company="V", ats="seek")
    _ready(db, 1, company="U", ats="seek")
    jobs = {j.company: j for j in db.query(Job)}
    jobs["W"].route, jobs["W"].route_email = "email", "jobs@w.com.au"
    jobs["V"].route, jobs["V"].route_url = "site", "https://v.wd3.myworkdayjobs.com/x"
    jobs["U"].route = "none"
    db.commit()
    with patch("launchpad.runner.planner.local_now", return_value=_at(9)):
        res = plan_today(db, seed=2)
    modes = {q.job.company: q.mode for q in db.query(QueueItem)}
    assert modes == {"Y": "auto", "W": "email", "V": "assisted"} and res["assisted"] == 1


def test_weekly_company_cap(db):
    _ready(db, 1, company="Z")
    for i in range(3):   # already 3 this week
        db.add(Job(key=f"old{i}", source="t", url=f"https://e.com/o{i}", title="x", company="Z", company_key="z",
                   lane="runner", status="applied", applied_at=utcnow() - timedelta(days=i + 1)))
    db.commit()
    with patch("launchpad.runner.planner.local_now", return_value=_at(9)):
        assert plan_today(db, seed=3)["planned"] == 0

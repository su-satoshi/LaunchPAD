import httpx
import pytest

from launchpad.discovery.ats import detect_ats, fetch_ats, vendor_of
from launchpad.discovery.seek import parse_page, search_url


def test_detect_ats():
    assert detect_ats("https://boards.greenhouse.io/acme/jobs/1") == {"ats": "greenhouse", "id": "acme"}
    assert detect_ats("https://jobs.lever.co/acme")["ats"] == "lever"
    wd = detect_ats("https://coles.wd3.myworkdayjobs.com/en-US/Careers/job/x")
    assert wd["ats"] == "workday" and wd["site"] == "Careers"
    assert detect_ats("https://example.com/careers") is None
    assert vendor_of("https://careers.pageuppeople.com/1/jobs") == "pageup"
    assert vendor_of("https://evil.com/greenhouse.io") == ""


def test_seek_parse():
    page = ('<script>window.SEEK_REDUX_DATA = {"results":{"results":{"jobs":[{"id":91,"title":"Casual Barista",'
            '"advertiser":{"description":"Cafe Co"},"locations":[{"label":"Melbourne VIC"}],'
            '"salaryLabel":"$32 per hour","listingDate":"2026-12-01T00:00:00Z","workTypes":["Casual/Vacation"],'
            '"teaser":"Coffee","x":undefined}]}}};</script>')
    jobs = parse_page(page)
    assert len(jobs) == 1 and jobs[0].url == "https://www.seek.com.au/job/91" and jobs[0].ats == "seek"
    assert search_url("casual barista") == "https://au.seek.com/casual-barista-jobs/in-Melbourne-VIC?daterange=7"
    with pytest.raises(ValueError):
        parse_page("<html>blocked</html>")


async def test_fetch_greenhouse_and_lever():
    def handler(req: httpx.Request):
        if "greenhouse" in req.url.host:
            return httpx.Response(200, json={"jobs": [{"title": "SOC Analyst", "absolute_url": "https://boards.greenhouse.io/a/jobs/1",
                                                       "location": {"name": "Melbourne"}, "content": "<p>x</p>",
                                                       "updated_at": "2026-12-01T00:00:00Z"}]})
        return httpx.Response(200, json=[{"text": "Retail Assistant", "hostedUrl": "https://jobs.lever.co/a/1",
                                          "applyUrl": "https://jobs.lever.co/a/1/apply",
                                          "categories": {"location": "Melbourne", "commitment": "Casual"},
                                          "descriptionPlain": "desc", "createdAt": 1764547200000}])
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as c:
        gh = await fetch_ats({"ats": "greenhouse", "id": "a"}, "Acme", client=c)
        lv = await fetch_ats({"ats": "lever", "id": "a"}, "Acme", client=c)
    assert gh[0].title == "SOC Analyst" and gh[0].posted_at is not None
    assert lv[0].job_type_hint == "Casual" and lv[0].apply_url.endswith("/apply")

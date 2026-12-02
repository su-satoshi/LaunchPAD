"""
Company careers feeds. Most employers publish their openings through an
applicant-tracking system (ATS) with a public, documented job-list endpoint, so
we read structured data instead of scraping pages:

  greenhouse       boards-api.greenhouse.io/v1/boards/{board}/jobs
  lever            api.lever.co/v0/postings/{company}
  smartrecruiters  api.smartrecruiters.com/v1/companies/{company}/postings
  ashby            api.ashbyhq.com/posting-api/job-board/{org}
  workable         apply.workable.com/api/v1/widget/accounts/{account}
  workday          {tenant}.wd{n}.myworkdayjobs.com/wday/cxs/{tenant}/{site}/jobs

Add a company by pasting its careers-page URL in Settings: detect_ats() works
out which system it uses and the identifier. Anything unrecognised becomes a
browser source instead.
"""
from __future__ import annotations

import logging
import re
from datetime import UTC, datetime
from urllib.parse import urlsplit

import httpx

from launchpad.discovery.base import RawJob, http_client
from launchpad.security.urls import safe_http_url

logger = logging.getLogger(__name__)

# ATS where the Runner can fill and submit the form itself (no account needed)
AUTO_APPLY_ATS = {"greenhouse", "lever", "smartrecruiters", "ashby", "workable"}

# Applicant-tracking systems recognised from a link's host. Host list adapted from
# career-ops' ats-vendor.mjs (MIT) plus systems common in Australia (PageUp, JobAdder,
# LiveHire, Scout Talent, ELMO). Anything not listed here and not in AUTO_APPLY_ATS
# is applied to in assisted mode (you press Submit).
_VENDOR_SUFFIXES: list[tuple[str, tuple[str, ...]]] = [
    ("greenhouse", ("greenhouse.io",)), ("lever", ("lever.co",)), ("ashby", ("ashbyhq.com",)),
    ("workday", ("myworkdayjobs.com", "myworkdaysite.com")), ("icims", ("icims.com",)),
    ("successfactors", ("successfactors.com", "successfactors.eu", "jobs2web.com", "sapsf.com")),
    ("dayforce", ("dayforcehcm.com",)), ("taleo", ("taleo.net",)), ("bamboohr", ("bamboohr.com",)),
    ("smartrecruiters", ("smartrecruiters.com",)), ("csod", ("csod.com",)), ("teamtailor", ("teamtailor.com",)),
    ("recruitee", ("recruitee.com",)), ("breezy", ("breezy.hr",)), ("jazzhr", ("applytojob.com",)),
    ("pinpoint", ("pinpointhq.com",)), ("personio", ("jobs.personio.com", "jobs.personio.de")),
    ("oraclecloud", ("oraclecloud.com",)), ("pageup", ("pageuppeople.com", "pageup.com.au")),
    ("jobadder", ("jobadder.com",)), ("livehire", ("livehire.com",)),
    ("scouttalent", ("applynow.net.au", "scouttalenthq.com")), ("elmo", ("elmotalent.com.au",)),
    ("seek", ("seek.com.au", "seek.com")), ("linkedin", ("linkedin.com",)), ("indeed", ("indeed.com",)),
]


def vendor_of(url: str) -> str:
    """ATS / board id for a link ('' when unknown)."""
    from launchpad.security.urls import hostname
    host = hostname(url)
    if not host:
        return ""
    if host == "apply.workable.com":
        return "workable"
    for vendor, suffixes in _VENDOR_SUFFIXES:
        if any(host == sfx or host.endswith("." + sfx) for sfx in suffixes):
            return vendor
    return ""


def detect_ats(url: str) -> dict | None:
    """Careers URL -> {"ats": ..., "id": ..., (workday: "base", "site")} or None."""
    if not safe_http_url(url):
        return None
    parts = urlsplit(url)
    host = (parts.hostname or "").lower()
    path = [p for p in parts.path.split("/") if p]
    first = path[0] if path else ""
    if host in ("boards.greenhouse.io", "job-boards.greenhouse.io") and first:
        return {"ats": "greenhouse", "id": first}
    if host == "boards-api.greenhouse.io" and len(path) >= 3:
        return {"ats": "greenhouse", "id": path[2]}
    if host == "jobs.lever.co" and first:
        return {"ats": "lever", "id": first}
    if host in ("jobs.smartrecruiters.com", "careers.smartrecruiters.com") and first:
        return {"ats": "smartrecruiters", "id": first}
    if host == "jobs.ashbyhq.com" and first:
        return {"ats": "ashby", "id": first}
    if host == "apply.workable.com" and first:
        return {"ats": "workable", "id": first}
    m = re.match(r"^([a-z0-9-]+)\.(wd\d+)\.myworkdayjobs\.com$", host)
    if m:
        segs = [p for p in path if not re.fullmatch(r"[a-z]{2}-[A-Z]{2}", p)]
        site = segs[0] if segs else ""
        if site:
            return {"ats": "workday", "id": m.group(1), "base": f"https://{host}", "site": site}
    return None


def _ts(value) -> datetime | None:
    if value in (None, ""):
        return None
    try:
        if isinstance(value, (int, float)):
            return datetime.fromtimestamp(value / (1000 if value > 1e11 else 1), UTC).replace(tzinfo=None)
        v = str(value).replace("Z", "+00:00")
        dt = datetime.fromisoformat(v)
        return dt.astimezone(UTC).replace(tzinfo=None) if dt.tzinfo else dt
    except (ValueError, OSError):
        return None


_WORKDAY_AGE = re.compile(r"(\d+)\+?\s+days?\s+ago", re.I)


def _workday_posted(text: str) -> datetime | None:
    from datetime import timedelta
    now = datetime.now(UTC).replace(tzinfo=None)
    t = (text or "").lower()
    if "today" in t:
        return now
    if "yesterday" in t:
        return now - timedelta(days=1)
    m = _WORKDAY_AGE.search(t)
    return now - timedelta(days=int(m.group(1))) if m else None


async def fetch_ats(cfg: dict, company: str, query: str = "", client: httpx.AsyncClient | None = None) -> list[RawJob]:
    """List open jobs for one company. `query` is only used by Workday (server-side search)."""
    own = client is None
    client = client or http_client()
    try:
        ats, ident = cfg["ats"], cfg["id"]
        if ats == "greenhouse":
            r = await client.get(f"https://boards-api.greenhouse.io/v1/boards/{ident}/jobs", params={"content": "true"})
            r.raise_for_status()
            return [RawJob(title=j.get("title", ""), company=company, url=j.get("absolute_url", ""),
                           apply_url=j.get("absolute_url", ""), location=(j.get("location") or {}).get("name", ""),
                           description=j.get("content", ""), posted_at=_ts(j.get("updated_at")), ats="greenhouse")
                    for j in r.json().get("jobs", [])]
        if ats == "lever":
            r = await client.get(f"https://api.lever.co/v0/postings/{ident}", params={"mode": "json"})
            r.raise_for_status()
            out = []
            for j in r.json():
                cats = j.get("categories") or {}
                desc = (j.get("descriptionPlain") or "") + "\n" + "\n".join(
                    f"{lst.get('text', '')}\n{lst.get('content', '')}" for lst in j.get("lists", []) or [])
                out.append(RawJob(title=j.get("text", ""), company=company, url=j.get("hostedUrl", ""),
                                  apply_url=j.get("applyUrl", "") or j.get("hostedUrl", ""),
                                  location=cats.get("location", ""), job_type_hint=cats.get("commitment", ""),
                                  description=desc, posted_at=_ts(j.get("createdAt")), ats="lever",
                                  pay_text=str((j.get("salaryRange") or {}) or "")))
            return out
        if ats == "smartrecruiters":
            r = await client.get(f"https://api.smartrecruiters.com/v1/companies/{ident}/postings",
                                 params={"limit": 100})
            r.raise_for_status()
            out = []
            for j in r.json().get("content", []):
                loc = j.get("location") or {}
                url = f"https://jobs.smartrecruiters.com/{ident}/{j.get('id')}"
                out.append(RawJob(title=j.get("name", ""), company=company, url=url, apply_url=url,
                                  location=", ".join(x for x in (loc.get("city"), loc.get("region")) if x),
                                  remote=bool(loc.get("remote")),
                                  job_type_hint=(j.get("typeOfEmployment") or {}).get("label", ""),
                                  posted_at=_ts(j.get("releasedDate")), ats="smartrecruiters",
                                  detail_ref={"kind": "smartrecruiters", "url": j.get("ref", "")}))
            return out
        if ats == "ashby":
            r = await client.get(f"https://api.ashbyhq.com/posting-api/job-board/{ident}",
                                 params={"includeCompensation": "true"})
            r.raise_for_status()
            return [RawJob(title=j.get("title", ""), company=company, url=j.get("jobUrl", ""),
                           apply_url=j.get("applyUrl", "") or j.get("jobUrl", ""), location=j.get("location", ""),
                           remote=bool(j.get("isRemote")), job_type_hint=j.get("employmentType", ""),
                           description=j.get("descriptionHtml", ""), posted_at=_ts(j.get("publishedAt")),
                           pay_text=str((j.get("compensation") or {}).get("compensationTierSummary") or ""),
                           ats="ashby")
                    for j in r.json().get("jobs", [])]
        if ats == "workable":
            r = await client.get(f"https://apply.workable.com/api/v1/widget/accounts/{ident}")
            r.raise_for_status()
            return [RawJob(title=j.get("title", ""), company=company, url=j.get("url", ""),
                           apply_url=j.get("application_url", "") or j.get("url", ""),
                           location=", ".join(x for x in (j.get("city"), j.get("state")) if x),
                           job_type_hint=j.get("employment_type", ""), posted_at=_ts(j.get("published_on")),
                           ats="workable", detail_ref={"kind": "page", "url": j.get("url", "")})
                    for j in r.json().get("jobs", [])]
        if ats == "workday":
            base, site = cfg["base"], cfg["site"]
            api = f"{base}/wday/cxs/{ident}/{site}"
            out, offset = [], 0
            while offset < 100:
                r = await client.post(f"{api}/jobs", json={"appliedFacets": {}, "limit": 20, "offset": offset,
                                                           "searchText": query})
                r.raise_for_status()
                data = r.json()
                posts = data.get("jobPostings", [])
                for j in posts:
                    path = j.get("externalPath", "")
                    out.append(RawJob(title=j.get("title", ""), company=company, url=f"{base}/{site}{path}",
                                      apply_url=f"{base}/{site}{path}/apply", location=j.get("locationsText", ""),
                                      posted_at=_workday_posted(j.get("postedOn", "")), ats="workday",
                                      detail_ref={"kind": "workday", "url": f"{api}{path}"}))
                offset += 20
                if len(posts) < 20 or offset >= int(data.get("total", 0) or 0):
                    break
            return out
        raise ValueError(f"unknown ATS '{ats}'")
    finally:
        if own:
            await client.aclose()


async def fetch_detail(ref: dict, client: httpx.AsyncClient) -> tuple[str, str]:
    """Full description for listings that don't include it. Returns (html_or_text, job_type_hint)."""
    kind, url = ref.get("kind"), ref.get("url", "")
    if not safe_http_url(url):
        return "", ""
    if kind == "smartrecruiters":
        r = await client.get(url)
        r.raise_for_status()
        sections = ((r.json().get("jobAd") or {}).get("sections") or {})
        return "\n".join((sections.get(k) or {}).get("text", "") for k in
                         ("companyDescription", "jobDescription", "qualifications", "additionalInformation")), ""
    if kind == "workday":
        r = await client.get(url)
        r.raise_for_status()
        info = r.json().get("jobPostingInfo") or {}
        return info.get("jobDescription", ""), info.get("timeType", "")
    return "", ""

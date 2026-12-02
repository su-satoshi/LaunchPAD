"""
Seek search without a browser.

Adapted from career-ops' scan-seek.mjs (MIT License, (c) 2026 Santiago Fernández de
Valderrama - https://github.com/career-ops-hq/career-ops):

  * fetch the SEO search path  https://au.seek.com/<keyword>-jobs/in-Melbourne-VIC?daterange=N
    (www.seek.com.au refuses plain fetches; au.seek.com serves the same results)
  * read the job records out of the page's inlined window.SEEK_REDUX_DATA,
    located by shape (id + title + advertiser) so a re-arranged tree still works
  * postings are recorded under www.seek.com.au/job/<id>; detail pages are never fetched

Seek's terms don't allow automated applying, so Seek jobs are always 'assisted':
the Runner lists them for you to finish, and the Coach links to them.
"""
from __future__ import annotations

import html as html_lib
import json
import re
import unicodedata
from datetime import datetime

import httpx

from launchpad.discovery.base import RawJob

FETCH_BASE = "https://au.seek.com"
POSTING_BASE = "https://www.seek.com.au"
LOCATIONS = {
    "melbourne": "in-Melbourne-VIC", "melbourne-vic": "in-Melbourne-VIC", "victoria": "in-Victoria",
    "vic": "in-VIC", "geelong": "in-Geelong-VIC", "remote": "in-Remote", "sydney": "in-Sydney-NSW",
    "brisbane": "in-Brisbane-QLD", "perth": "in-Perth-WA", "adelaide": "in-Adelaide-SA",
    "canberra": "in-Canberra-ACT", "hobart": "in-Hobart-TAS",
}
BROWSER_UA = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) "
              "Chrome/142.0 Safari/537.36")


def slugify(text: str) -> str:
    t = unicodedata.normalize("NFKD", str(text or "")).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "-", t).strip("-")


def search_url(keyword: str, location: str = "melbourne", daterange: int | None = 7, page: int = 1) -> str:
    kw = slugify(keyword)
    if not kw:
        raise ValueError("empty Seek keyword")
    loc = LOCATIONS.get(slugify(location), "") if location else ""
    params = []
    if daterange:
        params.append(f"daterange={int(daterange)}")
    if page > 1:
        params.append(f"page={int(page)}")
    base = f"{FETCH_BASE}/{kw}-jobs" + (f"/{loc}" if loc else "")
    return base + ("?" + "&".join(params) if params else "")


def extract_redux_json(page: str) -> str | None:
    marker = page.find("window.SEEK_REDUX_DATA")
    if marker == -1:
        return None
    start = page.find("{", marker)
    if start == -1:
        return None
    depth, in_str, i = 0, False, start
    while i < len(page):
        c = page[i]
        if in_str:
            if c == "\\":
                i += 1
            elif c == '"':
                in_str = False
        elif c == '"':
            in_str = True
        elif c == "{":
            depth += 1
        elif c == "}":
            depth -= 1
            if depth == 0:
                return page[start:i + 1]
        i += 1
    return None


def _walk(node):
    if isinstance(node, list):
        for x in node:
            yield from _walk(x)
    elif isinstance(node, dict):
        if node.get("id") is not None and isinstance(node.get("title"), str) and node.get("advertiser"):
            yield node
        else:
            for v in node.values():
                yield from _walk(v)


def _arr(v):
    return v if isinstance(v, list) else [v] if v else []


def _location(job: dict) -> str:
    flat = job.get("location") or job.get("locationLabel")
    if isinstance(flat, str) and flat.strip():
        return html_lib.unescape(flat)
    return " / ".join(html_lib.unescape((loc or {}).get("label", "")) for loc in _arr(job.get("locations"))
                      if (loc or {}).get("label"))


def parse_page(page: str) -> list[RawJob]:
    raw = extract_redux_json(page)
    if not raw:
        raise ValueError("Seek results not found on the page (blocked, or Seek changed its layout)")
    data = json.loads(re.sub(r":\s*undefined\b", ":null", raw))
    seen: set[str] = set()
    out: list[RawJob] = []
    for j in _walk(data):
        jid = str(j["id"])
        if jid in seen:
            continue
        seen.add(jid)
        listed = j.get("listingDate") if isinstance(j.get("listingDate"), str) else ""
        posted = None
        if re.match(r"^\d{4}-\d{2}-\d{2}", listed or ""):
            posted = datetime.fromisoformat(listed[:10])
        work_types = ", ".join(str(w) for w in _arr(j.get("workTypes")))
        url = f"{POSTING_BASE}/job/{jid}"
        company = html_lib.unescape(((j.get("advertiser") or {}).get("description")) or j.get("companyName") or "")
        out.append(RawJob(title=html_lib.unescape(j["title"]), company=company or "Unknown", url=url,
                          apply_url=url, location=_location(j), description=html_lib.unescape(j.get("teaser") or ""),
                          posted_at=posted, job_type_hint=work_types,
                          pay_text=html_lib.unescape(j.get("salaryLabel") or ""), ats="seek"))
    return out


async def seek_search(keyword: str, location: str = "melbourne", daterange: int = 7, max_pages: int = 2,
                      client: httpx.AsyncClient | None = None) -> list[RawJob]:
    own = client is None
    client = client or httpx.AsyncClient(timeout=25, follow_redirects=True,
                                         headers={"User-Agent": BROWSER_UA, "Accept": "text/html",
                                                  "Accept-Language": "en-AU,en;q=0.9"})
    try:
        jobs: list[RawJob] = []
        seen: set[str] = set()
        for page in range(1, max_pages + 1):
            r = await client.get(search_url(keyword, location, daterange, page))
            r.raise_for_status()
            found = [j for j in parse_page(r.text) if j.url not in seen]
            if not found:
                break
            seen.update(j.url for j in found)
            jobs += found
        return jobs
    finally:
        if own:
            await client.aclose()

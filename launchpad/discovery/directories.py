"""
The default directory list, seeded on first run and editable in Settings.

Modes
  search    find jobs here; you apply through the link (Coach packs, or manual)
  auto      the Runner may fill and submit applications here itself
  assisted  the Runner opens the form prefilled and you press Submit
  off       ignored

Job boards whose terms forbid automated applying (LinkedIn, Seek, Indeed) are
'assisted' at most - losing your account there would cost far more than it saves.
Search-page templates use {q} for the URL-encoded query and {slug} for
"words-joined-by-dashes". If a board changes its URLs, edit the template in Settings;
the directory shows the error from its last run.
"""
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from launchpad.db import Directory

DEFAULT_DIRECTORIES: list[dict] = [
    {"name": "LinkedIn", "kind": "jobspy", "config": {"site": "linkedin", "results": 25}, "mode": "search",
     "lanes": ["runner", "coach"]},
    {"name": "Indeed", "kind": "jobspy", "config": {"site": "indeed", "results": 30}, "mode": "search",
     "lanes": ["runner", "coach"]},
    {"name": "Seek", "kind": "seek", "mode": "search", "lanes": ["runner", "coach"],
     "config": {"location": "melbourne", "daterange": 7, "max_pages": 2}},
    {"name": "Jora", "kind": "browser", "mode": "search", "lanes": ["runner"],
     "config": {"search_url": "https://au.jora.com/j?sp=search&q={q}&l=Melbourne+VIC"}},
    {"name": "Prosple", "kind": "browser", "mode": "search", "lanes": ["coach"],
     "config": {"search_url": "https://au.prosple.com/search-jobs?keywords={q}"}},
    {"name": "GradConnection", "kind": "browser", "mode": "search", "lanes": ["coach"],
     "config": {"search_url": "https://au.gradconnection.com/jobs/?title={q}"}},
    {"name": "Careers Victoria (government)", "kind": "browser", "mode": "search", "lanes": ["coach"],
     "config": {"search_url": "https://www.careers.vic.gov.au/jobs?keywords={q}"}},
    {"name": "SEEK Volunteer", "kind": "browser", "mode": "assisted", "lanes": ["runner"],
     "config": {"search_url": "https://www.seekvolunteer.com.au/volunteering/search?keywords={q}&location=Melbourne",
                "queries": ["IT volunteer", "website volunteer", "cyber security volunteer"]}},
    {"name": "GoVolunteer", "kind": "browser", "mode": "assisted", "lanes": ["runner"],
     "config": {"search_url": "https://govolunteer.com.au/volunteering?keywords={q}&location=Melbourne",
                "queries": ["IT", "technology", "website"]}},
    # One-time sign-ups (shown as a checklist, never searched)
    {"name": "Outlier", "kind": "platform", "mode": "off", "lanes": ["runner"],
     "config": {"url": "https://outlier.ai"}, "notes": "AI training / data annotation platform"},
    {"name": "Alignerr", "kind": "platform", "mode": "off", "lanes": ["runner"],
     "config": {"url": "https://www.alignerr.com"}, "notes": "AI training / data annotation platform"},
    {"name": "DataAnnotation", "kind": "platform", "mode": "off", "lanes": ["runner"],
     "config": {"url": "https://www.dataannotation.tech"}, "notes": "AI training / data annotation platform"},
]


# Boards you can add with one click (Settings > Job sites > Add a source). Search pages are read by the
# browser agent; {q} is replaced with each search term. Use Test after adding: sites change their URLs.
PRESET_SOURCES: list[dict] = [
    {"group": "Volunteering", "name": "GoVolunteer", "lanes": ["runner"],
     "url": "https://govolunteer.com.au/volunteering?keywords={q}&location=Melbourne",
     "queries": ["IT", "technology", "website", "design"]},
    {"group": "Volunteering", "name": "SEEK Volunteer", "lanes": ["runner"],
     "url": "https://www.seekvolunteer.com.au/volunteering/search?keywords={q}&location=Melbourne",
     "queries": ["IT volunteer", "website volunteer", "cyber security volunteer"]},
    {"group": "Graduate and internships", "name": "Prosple", "lanes": ["coach"],
     "url": "https://au.prosple.com/search-jobs?keywords={q}"},
    {"group": "Graduate and internships", "name": "GradConnection", "lanes": ["coach"],
     "url": "https://au.gradconnection.com/jobs/?title={q}"},
    {"group": "Graduate and internships", "name": "GradAustralia", "lanes": ["coach"],
     "url": "https://gradaustralia.com.au/search-jobs?keywords={q}"},
    {"group": "Web3 and crypto", "name": "Web3.career", "lanes": ["coach"],
     "url": "https://web3.career/{slug}-jobs", "queries": ["security", "cyber-security", "support", "design"]},
    {"group": "Web3 and crypto", "name": "CryptoJobsList", "lanes": ["coach"],
     "url": "https://cryptojobslist.com/search?keyword={q}", "queries": ["security", "support", "designer"]},
    {"group": "Government", "name": "Careers Victoria (government)", "lanes": ["coach"],
     "url": "https://www.careers.vic.gov.au/jobs?keywords={q}"},
    {"group": "Government", "name": "APS Jobs (federal)", "lanes": ["coach"],
     "url": "https://www.apsjobs.gov.au/s/job-search?searchString={q}"},
    {"group": "Government", "name": "Workforce Australia", "lanes": ["runner", "coach"],
     "url": "https://www.workforceaustralia.gov.au/individuals/jobs/search?searchText={q}&locationText=Melbourne"},
    {"group": "General", "name": "Jora", "lanes": ["runner"],
     "url": "https://au.jora.com/j?sp=search&q={q}&l=Melbourne+VIC"},
    {"group": "General", "name": "Ethical Jobs (not-for-profit)", "lanes": ["runner", "coach"],
     "url": "https://www.ethicaljobs.com.au/members?keywords={q}"},
    {"group": "General", "name": "Glassdoor", "lanes": ["runner", "coach"],
     "url": "https://www.glassdoor.com.au/Job/melbourne-{slug}-jobs-SRCH_IL.0,9_IC2264754_KO10,40.htm"},
]


def board_directory(name: str, url: str, lanes: list[str], queries: list[str] | None = None) -> Directory:
    """A job board's search page (with {q} or {slug}) or a fixed listing page, read by the browser agent.
    Boards are only used to find jobs; LaunchPAD applies on the employer's own site or by email."""
    cfg: dict = {"search_url": url}
    if "{q}" not in url and "{slug}" not in url:
        cfg["fixed"] = True
    if queries:
        cfg["queries"] = [q.strip() for q in queries if q.strip()][:12]
    return Directory(name=name, kind="browser", config=cfg, mode="search", lanes=lanes,
                     notes="job board search page" if not cfg.get("fixed") else "listing page")


# Sources whose site has closed: switched off on existing installs, with the reason.
RETIRED = {"Volunteering Victoria (Volunteer Connect)":
           "Volunteer Connect has closed. Volunteering Victoria now points to SEEK Volunteer and GoVolunteer."}


def seed_directories(db: Session) -> int:
    for d in db.scalars(select(Directory).where(Directory.name.in_(list(RETIRED)))):
        if d.enabled:
            d.enabled, d.last_error = False, RETIRED[d.name]
    existing = {d.name for d in db.scalars(select(Directory))}
    added = 0
    for d in DEFAULT_DIRECTORIES:
        if d["name"] not in existing:
            db.add(Directory(name=d["name"], kind=d["kind"], config=d.get("config", {}), mode=d["mode"],
                             lanes=d.get("lanes", []), notes=d.get("notes", "")))
            added += 1
    db.commit()
    return added


def directory_for_careers_url(name: str, url: str, lanes: list[str]) -> Directory:
    """Build a directory from a company careers URL (ATS feed when recognised, else a browser page)."""
    from launchpad.discovery.ats import AUTO_APPLY_ATS, detect_ats
    found = detect_ats(url)
    if found:
        mode = "auto" if found["ats"] in AUTO_APPLY_ATS else "assisted"
        return Directory(name=name, kind="ats", config=found, mode=mode, lanes=lanes,
                         notes=f"{found['ats']} careers feed")
    return Directory(name=name, kind="browser", config={"search_url": url, "fixed": True}, mode="assisted",
                     lanes=lanes, notes="careers page read by the browser agent")

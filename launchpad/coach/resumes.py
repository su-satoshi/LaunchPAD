"""
Resumes as data -> PDF with Typst (templates/resume.typ). No LaTeX, no Word templates,
nothing downloaded at run time.

  base variants  one resume per kind of work (it, retail, warehouse, annotation, design),
                 built from your master profile by choosing and ordering what's relevant.
                 The Runner attaches these.
  tailored       the Coach's per-job version (coach/packs.py) - same template.

Truthfulness: the renderer only ever prints what the content dict holds, and the
content dict is built from your profile (tailoring may reorder and reword, and
the reviewer checks every line against the profile).
"""
from __future__ import annotations

import logging
import re
import json
from datetime import datetime
from pathlib import Path

from launchpad.config import get_settings

logger = logging.getLogger(__name__)

VARIANT_TAGS: dict[str, list[str]] = {
    "it": ["security", "it", "support", "data"],
    "retail": ["retail", "customer", "hospitality", "leadership", "warehouse"],
    "warehouse": ["warehouse", "retail", "customer"],
    "annotation": ["data", "it", "design", "security"],
    "design": ["design", "it", "customer"],
}
VARIANT_SKILLS: dict[str, list[str]] = {
    "it": ["security", "technical", "tools"],
    "retail": ["customer", "tools"],
    "warehouse": ["customer", "tools"],
    "annotation": ["technical", "tools", "design"],
    "design": ["design", "tools", "technical"],
}
SKILL_LABELS = {"technical": "Technical", "security": "Security", "design": "Design", "customer": "Customer service",
                "tools": "Tools"}


def _relevance(entry: dict, tags: list[str]) -> int:
    etags = entry.get("tags") or []
    return sum(len(tags) - i for i, t in enumerate(tags) if t in etags)


def base_content(m: dict, variant: str) -> dict:
    """Variant resume content chosen from the profile (no AI)."""
    tags = VARIANT_TAGS.get(variant, VARIANT_TAGS["it"])
    exps = sorted(m.get("experience", []), key=lambda e: -_relevance(e, tags))
    # keep chronology among equally relevant roles, drop clearly irrelevant ones beyond the first 5
    exps = [e for e in exps if _relevance(e, tags) > 0][:5] or m.get("experience", [])[:4]
    skills = m.get("skills", {})
    summary = (m.get("variant_summaries") or {}).get(variant) or m.get("summary", "")
    projects = [p for p in m.get("projects", []) if _relevance(p, tags) > 0][:3] if variant in ("it", "design",
                                                                                              "annotation") else []
    return {
        "variant": variant,
        "summary": summary,
        "experience": [{**e, "highlights": (e.get("highlights") or [])[:5]} for e in exps],
        "education": m.get("education", []),
        "skills": {k: skills.get(k, []) for k in VARIANT_SKILLS.get(variant, []) if skills.get(k)},
        "certifications": [c for c in m.get("certifications", []) if variant in ("it", "annotation", "design")
                           or c.get("relevant_everywhere")],
        "projects": projects,
        "volunteering": m.get("volunteering", [])[:2],
    }


def _dates_text(entry: dict) -> str:
    start, end = str(entry.get("start") or "").strip(), str(entry.get("end") or "").strip()
    if start and not end:
        end = "Present"
    return " - ".join(x for x in (start, end) if x)


def _contacts(m: dict) -> list[str]:
    links = m.get("links") or {}
    items = [m.get("location"), m.get("email"), m.get("phone"),
             *(links.get(k) for k in ("linkedin", "github", "portfolio", "website"))]
    return [str(x).replace("https://", "").replace("http://", "").rstrip("/") for x in items if x]


def typst_data(m: dict, content: dict) -> dict:
    """The JSON the Typst template reads. Typst treats it as data, so nothing in it can become markup."""
    return {
        "name": m.get("name") or "Your Name",
        "contacts": _contacts(m),
        "summary": content.get("summary") or "",
        "experience": [{"title": e.get("title", ""), "company": e.get("company", ""),
                        "location": e.get("location", ""), "dates": _dates_text(e),
                        "highlights": [h for h in e.get("highlights", []) if h]}
                       for e in content.get("experience", [])],
        "projects": [{"name": p.get("name", ""), "description": p.get("description", ""),
                      "highlights": [h for h in p.get("highlights", []) if h][:3]}
                     for p in content.get("projects", [])],
        "education": [{"degree": e.get("degree", ""), "institution": e.get("institution", ""),
                       "location": e.get("location", ""), "dates": _dates_text(e),
                       "notes": [e["notes"]] if e.get("notes") else []}
                      for e in content.get("education", [])],
        "certifications": [f"{c.get('name')}" + (f" ({c.get('issuer')})" if c.get("issuer") else "")
                           + (f", {c.get('year')}" if c.get("year") else "")
                           + (" - in progress" if c.get("status") == "in progress" else "")
                           for c in content.get("certifications", []) if c.get("name")],
        "skills": [{"label": SKILL_LABELS.get(k, k.title()), "items": ", ".join(v)}
                   for k, v in (content.get("skills") or {}).items() if v],
        "volunteering": [{"title": v.get("role", ""), "company": v.get("organisation", ""),
                          "dates": _dates_text(v), "highlights": v.get("highlights", [])[:3]}
                         for v in content.get("volunteering", [])],
    }


def _safe_name(text: str) -> str:
    return re.sub(r"[^A-Za-z0-9]+", "_", text or "").strip("_")[:60] or "resume"


TEMPLATES = Path(__file__).parent / "templates"


def compile_typst(template: str, data: dict, out_pdf: Path) -> Path:
    """Compile a template with `data` (written to a JSON file next to it) into out_pdf."""
    import typst
    out_pdf.parent.mkdir(parents=True, exist_ok=True)
    build = out_pdf.parent / ".build"
    build.mkdir(exist_ok=True)
    (build / f"{template}.typ").write_text((TEMPLATES / f"{template}.typ").read_text())
    data_file = build / f"{out_pdf.stem}.json"
    data_file.write_text(json.dumps(data, ensure_ascii=False))
    typst.compile(str(build / f"{template}.typ"), output=str(out_pdf), root=str(build),
                  sys_inputs={"data": data_file.name})
    return out_pdf


def render(m: dict, content: dict, stem: str) -> Path:
    """Render resume content to PDF; returns the path."""
    out = get_settings().docs_dir / "resumes" / f"{_safe_name(stem)}.pdf"
    return compile_typst("resume", typst_data(m, content), out)


def render_letter(m: dict, paragraphs: list[str], recipient: str, stem: str) -> Path:
    data = {"name": m.get("name") or "", "contacts": _contacts(m), "paragraphs": paragraphs,
            "recipient": recipient or "Hiring team", "date": datetime.now().strftime("%-d %B %Y")}
    out = get_settings().docs_dir / "letters" / f"{_safe_name(stem)}.pdf"
    return compile_typst("letter", data, out)


def variant_pdf(m: dict, variant: str, rebuild: bool = False) -> Path:
    """The base resume for a kind of work (built once, rebuilt when the profile changes)."""
    stem = f"{_safe_name(m.get('name', ''))}_Resume_{variant}"
    pdf = get_settings().docs_dir / "resumes" / f"{stem}.pdf"
    stamp = str(m.get("_updated", ""))
    marker = pdf.with_suffix(".stamp")
    if pdf.exists() and not rebuild and marker.exists() and marker.read_text() == stamp:
        return pdf
    path = render(m, base_content(m, variant), stem)
    marker.write_text(stamp)
    return path


# ── ATS readability check ────────────────────────────────────────────────────

def ats_check(pdf: Path, m: dict, keywords: list[str]) -> dict:
    """Read the PDF back the way an applicant-tracking system would and report problems."""
    from pypdf import PdfReader
    try:
        text = "\n".join((p.extract_text() or "") for p in PdfReader(str(pdf)).pages)
    except Exception as e:
        return {"ok": False, "problems": [f"PDF text could not be read: {e}"], "keyword_coverage": 0}
    low = text.lower()
    problems = []
    if m.get("name") and m["name"].split()[0].lower() not in low:
        problems.append("name not readable")
    if m.get("email") and m["email"].lower() not in low.replace(" ", ""):
        problems.append("email not readable")
    for heading in ("experience", "education"):
        if heading not in low:
            problems.append(f"'{heading}' heading not found")
    found = [k for k in keywords if k and k.lower() in low]
    missing = [k for k in keywords if k and k.lower() not in low]
    pages = len(PdfReader(str(pdf)).pages)
    if pages > 2:
        problems.append(f"{pages} pages (aim for 1-2)")
    cov = round(len(found) / len(keywords), 2) if keywords else 1.0
    return {"ok": not problems, "problems": problems, "pages": pages, "keyword_coverage": cov,
            "keywords_found": found, "keywords_missing": missing, "checked_at": datetime.now().isoformat()}

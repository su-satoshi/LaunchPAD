"""
The apply engine: open the application in the LaunchPAD Chrome profile, fill it,
and (in live mode) submit it.

Stops and hands over to you - with a phone alert - when it meets:
  * a CAPTCHA / human check     -> waits up to RUNNER_HANDOFF_MINUTES for you to solve it
                                   in the open window, then carries on
  * a sign-in wall              -> sign in once with `launchpad login <url>`
  * a required question it can't answer from your profile or answer bank
  * anything that looks like an error after Submit

RUNNER_MODE=dry_run (the default) fills everything and stops before Submit, so
you can watch a few runs and check the screenshots before switching to live.
Every attempt leaves a screenshot in data/audit/<date>/.
"""
from __future__ import annotations

import asyncio
import logging
import re
from dataclasses import dataclass, field
from pathlib import Path

from launchpad.browser.agent import BrowserAgent, BrowserAgentError
from launchpad.config import get_settings
from launchpad.runner import forms
from launchpad.security.urls import safe_http_url
from launchpad.util import local_now

logger = logging.getLogger(__name__)

APPLY_BUTTON = re.compile(r"^\s*(?:apply(?: now| for this job| for this position)?|i'?m interested|start application"
                          r"|easy apply)\s*$", re.I)
SUBMIT_BUTTON = re.compile(r"^\s*(?:submit(?: application| your application)?|send application|apply|"
                           r"complete application|finish)\s*$", re.I)


@dataclass
class ApplyResult:
    status: str                  # applied | filled_dry_run | needs_you | failed | closed
    message: str = ""
    screenshot: str = ""
    filled: list[str] = field(default_factory=list)
    unanswered: list[dict] = field(default_factory=list)   # [{label, options}]


def _audit_path(job_id: int, stage: str) -> Path:
    s = get_settings()
    day = local_now().strftime("%Y-%m-%d")
    d = s.audit_dir / day
    d.mkdir(parents=True, exist_ok=True)
    return d / f"job{job_id}_{local_now().strftime('%H%M%S')}_{stage}.png"


async def _shot(page, job_id: int, stage: str) -> str:
    try:
        p = _audit_path(job_id, stage)
        await page.screenshot(path=str(p), full_page=True)
        p.chmod(0o600)
        return str(p)
    except Exception as e:
        logger.debug(f"screenshot failed: {e}")
        return ""


async def _text(page, n: int = 8000) -> str:
    try:
        return (await page.evaluate("document.body ? document.body.innerText : ''"))[:n]
    except Exception:
        return ""


async def has_challenge(page) -> bool:
    try:
        return bool(await page.evaluate(forms.CHALLENGE_JS))
    except Exception:
        return False


async def _has_password(page) -> bool:
    try:
        return await page.locator("input[type=password]:visible").count() > 0
    except Exception:
        return False


async def _click_text(page, rx: re.Pattern, scope: str = "button, a, [role=button], input[type=submit]") -> bool:
    loc = page.locator(scope)
    n = await loc.count()
    for i in range(min(n, 80)):
        el = loc.nth(i)
        try:
            if not await el.is_visible():
                continue
            label = (await el.inner_text() or "") if await el.evaluate("e => e.tagName") != "INPUT" else \
                (await el.get_attribute("value") or "")
            if rx.match(label.strip()):
                await el.click()
                await asyncio.sleep(2.5)
                return True
        except Exception:  # noqa: S112 - stale or detached element: try the next one
            continue
    return False


async def _open_form(page, job: dict) -> None:
    url = job["apply_url"] or job["url"]
    ats = job.get("ats", "")
    if ats == "lever" and not url.rstrip("/").endswith("/apply"):
        url = url.rstrip("/") + "/apply"
    elif ats == "ashby" and not url.rstrip("/").endswith("/application"):
        url = url.rstrip("/") + "/application"
    if not safe_http_url(url):
        raise BrowserAgentError("application link is not a web address")
    from launchpad.security.urls import is_public_url
    if not await is_public_url(url):       # never type your details into a page on the local network
        raise BrowserAgentError("application link points at a private or local address")
    await page.goto(url, wait_until="domcontentloaded", timeout=45_000)
    if not await is_public_url(page.url):
        raise BrowserAgentError("the application page redirected to a private or local address")
    await asyncio.sleep(2.5)
    fields = await page.evaluate(forms.FIELDS_JS)
    if len([f for f in fields if f["type"] not in ("checkbox",)]) < 3:
        await _click_text(page, APPLY_BUTTON)
        try:
            await page.wait_for_load_state("domcontentloaded", timeout=15_000)
        except Exception:
            pass
        await asyncio.sleep(2)


async def _fill(page, f: forms.Field, value: str | bool | Path) -> bool:
    try:
        if f.type == "file":
            await page.locator(f'[data-lp-id="{f.id}"]').set_input_files(str(value))
        elif f.type == "radio":
            choice = forms.option_for(str(value), f.options)
            if not choice:
                return False
            idx = f.options.index(choice)
            await page.locator(f'[data-lp-id="{f.ids[idx]}"]').check(force=True)
        elif f.type == "checkbox":
            if value:
                await page.locator(f'[data-lp-id="{f.id}"]').check(force=True)
        elif f.tag == "select":
            choice = forms.option_for(str(value), f.options)
            if not choice:
                return False
            await page.locator(f'[data-lp-id="{f.id}"]').select_option(label=choice)
        else:
            loc = page.locator(f'[data-lp-id="{f.id}"]')
            await loc.fill(str(value))
            # Some location fields are autocompletes: accept the first suggestion if one appears
            if re.search(r"location|city|suburb", f.label, re.I):
                await asyncio.sleep(1.0)
                opt = page.locator("[role=option]:visible, .pac-item:visible").first
                if await opt.count():
                    await opt.click()
        await asyncio.sleep(0.25)
        return True
    except Exception as e:
        logger.debug(f"fill failed for {f.label!r}: {e}")
        return False


async def fill_form(page, m: dict, resume_pdf: Path | None, cover_pdf_factory=None) -> tuple[list[str], list[dict]]:
    """Fill every field we can answer. Returns (filled labels, unanswered required [{label, options}])."""
    raw = await page.evaluate(forms.FIELDS_JS)
    fields = forms.group_fields(raw)
    values = forms.profile_values(m)
    bank = m.get("answers") or {}
    consent_ok = str(bank.get(forms.CONSENT_KEY, "")).strip().lower().startswith("y")
    filled: list[str] = []
    pending: list[forms.Field] = []
    for f in fields:
        if f.type == "file":
            if forms.is_resume_input(f) and resume_pdf:
                if await _fill(page, f, resume_pdf):
                    filled.append("resume")
                continue
            if forms.is_cover_input(f) and f.required and cover_pdf_factory:
                path = await asyncio.to_thread(cover_pdf_factory)
                if path and await _fill(page, f, path):
                    filled.append("cover letter")
                continue
            if f.required:
                pending.append(f)
            continue
        if f.type == "checkbox":
            if forms.is_consent(f):
                if f.required and consent_ok and await _fill(page, f, True):
                    filled.append("consent")
                elif f.required:
                    pending.append(f)
            continue
        answer = forms.profile_answer(f, values) or forms.bank_answer(f, bank)
        if answer and await _fill(page, f, answer):
            filled.append(f.label[:60])
        elif f.required:
            pending.append(f)

    if pending:
        ai = await asyncio.to_thread(forms.ai_answers, [p for p in pending if p.type != "file"], m, bank)
        still: list[forms.Field] = []
        for f in pending:
            a = ai.get(f.id)
            if a and await _fill(page, f, a):
                filled.append(f.label[:60])
            else:
                still.append(f)
        pending = still
    unanswered = [{"label": f.label[:300] or f.name, "options": f.options[:20], "type": f.type} for f in pending]
    return filled, unanswered


async def _wait_for_human(page, job_id: int, title: str, minutes: int) -> bool:
    """Alert you and wait for the human check to disappear. True if it cleared."""
    from launchpad.notify import notify
    notify("LaunchPAD needs you", f"Human check on: {title}. Solve it in the LaunchPAD Chrome window "
                                  f"within {minutes} min and I'll carry on.", priority="high", tags="warning")
    for _ in range(minutes * 12):
        await asyncio.sleep(5)
        if page.is_closed():
            return False
        if not await has_challenge(page):
            await asyncio.sleep(2)
            return True
    return False


async def _submit(page) -> bool:
    for sel in ("button[type=submit]:visible", "input[type=submit]:visible"):
        loc = page.locator(sel)
        if await loc.count():
            await loc.last.click()
            return True
    return await _click_text(page, SUBMIT_BUTTON)


async def _outcome(page) -> tuple[str, str]:
    """After Submit: ('applied'|'challenge'|'error'|'unknown', detail)."""
    for _ in range(12):
        await asyncio.sleep(2.5)
        body = await _text(page)
        if forms.CONFIRM_RX.search(body):
            return "applied", ""
        if await has_challenge(page):
            return "challenge", ""
        try:
            errs = await page.locator("[aria-invalid=true]:visible, .error:visible, .field-error:visible, "
                                      "[role=alert]:visible").all_inner_texts()
        except Exception:
            errs = []
        errs = [e.strip() for e in errs if e.strip()]
        if errs:
            return "error", "; ".join(errs)[:300]
    return "unknown", ""


async def apply_to_job(job: dict, m: dict, resume_pdf: Path | None, *, submit: bool,
                       cover_pdf_factory=None, keep_open_minutes: int = 0, handoff_minutes: int = 0) -> ApplyResult:
    """
    job: {id, title, company, url, apply_url, ats}. submit=False fills and stops (dry run / assisted).
    keep_open_minutes > 0 leaves the window open for you to finish (assisted mode).
    handoff_minutes > 0 is the Human check flow: the window opens on your screen, waits that long for you
    to clear the CAPTCHA or sign in, then carries on filling and submitting by itself.
    """
    s = get_settings()
    wait = handoff_minutes or s.runner_handoff_minutes
    visible = bool(keep_open_minutes or handoff_minutes)
    async with BrowserAgent(headless=False if visible else None, wait_for_lock=False) as agent:
        page = agent.page
        try:
            await _open_form(page, job)
        except Exception as e:
            return ApplyResult("failed", f"could not open the application: {e}", await _shot(page, job["id"], "open"))

        if await _has_password(page) and handoff_minutes:
            await _wait_for_signin(page, handoff_minutes)
        if await _has_password(page):
            return ApplyResult("needs_you", "This site wants you signed in. Run `launchpad login "
                                            f"{job['apply_url'] or job['url']}` once, then retry.",
                               await _shot(page, job["id"], "login"))
        if await has_challenge(page):
            if not await _wait_for_human(page, job["id"], job["title"], wait):
                return ApplyResult("needs_you", "A human check (CAPTCHA) appeared and wasn't solved in time.",
                                   await _shot(page, job["id"], "challenge"))

        filled, unanswered = await fill_form(page, m, resume_pdf, cover_pdf_factory)
        shot = await _shot(page, job["id"], "filled")
        if not filled:
            return ApplyResult("needs_you", "No application form was found on that page.", shot)
        if unanswered:
            res = ApplyResult("needs_you", ("1 question needs your answer." if len(unanswered) == 1
                                            else f"{len(unanswered)} questions need your answer."), shot,
                              filled, unanswered)
            if keep_open_minutes:
                await _keep_open(agent, keep_open_minutes)
            return res
        if keep_open_minutes:
            await _keep_open(agent, keep_open_minutes)
            return ApplyResult("needs_you", "Form filled - check it and press Submit in the window.", shot, filled)
        if not submit:
            return ApplyResult("filled_dry_run", "Dry run: everything filled, Submit not pressed.", shot, filled)

        if not await _submit(page):
            return ApplyResult("needs_you", "Couldn't find the Submit button.", shot, filled)
        state, detail = await _outcome(page)
        if state == "challenge":
            if await _wait_for_human(page, job["id"], job["title"], wait):
                state, detail = await _outcome(page)
            else:
                return ApplyResult("needs_you", "A human check appeared after Submit and wasn't solved in time.",
                                   await _shot(page, job["id"], "challenge"), filled)
        final = await _shot(page, job["id"], "submitted")
        if state == "applied":
            return ApplyResult("applied", "Submitted and confirmed by the site.", final, filled)
        if state == "error":
            return ApplyResult("needs_you", f"The site reported a problem: {detail}", final, filled)
        return ApplyResult("needs_you", "Submitted, but the site showed no confirmation - check the screenshot "
                                        "and your email.", final, filled)


async def _wait_for_signin(page, minutes: int) -> None:
    """Human check: give you time to sign in on the page, checking every few seconds."""
    deadline = asyncio.get_event_loop().time() + minutes * 60
    while asyncio.get_event_loop().time() < deadline:
        await asyncio.sleep(4)
        try:
            if not await _has_password(page):
                await asyncio.sleep(3)
                return
        except Exception:
            return


async def _keep_open(agent: BrowserAgent, minutes: int) -> None:
    try:
        await asyncio.wait_for(agent.context.wait_for_event("close", timeout=0), timeout=minutes * 60)
    except Exception:
        pass

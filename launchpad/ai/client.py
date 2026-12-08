"""
Every model call goes through here.

  tier "fast"  -> Haiku   (scoring, extraction, sorting email, mapping form questions)
  tier "write" -> Sonnet  (resumes, cover letters, outreach, interview prep, reviewer)
  tier "deep"  -> Opus    (building the master profile, weekly review)

Cost rules enforced in code, not by convention:
  * a monthly spending cap: calls raise AIBudgetExceeded once it's reached, and you
    get a phone alert at 80% and 100%;
  * every call is recorded with its tokens and cost (ai_usage table);
  * Haiku prompts are kept under 100k tokens (above that, every rate is 5x);
  * long fixed context (your profile) is sent as a cached system block;
  * scoring can run through the Batch API at half price (see submit_batch/collect_batch).
"""
from __future__ import annotations

import logging
import threading
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from sqlalchemy import func, select

from launchpad.config import get_settings
from launchpad.db import AIUsage, SessionLocal, kv_get, kv_set
from launchpad.util import local_now, parse_llm_json, to_utc_naive

logger = logging.getLogger(__name__)


class AIBudgetExceeded(RuntimeError):
    """The monthly AI spending cap has been reached."""


class AIUnavailable(RuntimeError):
    """No API key configured, or the API failed."""


@dataclass(frozen=True)
class Price:
    input: float          # USD per million tokens
    output: float
    long_context_multiplier: float = 1.0   # applied when the prompt is over 100k tokens


# USD per million tokens. Cache writes cost 1.25x input, cache reads 5% of input,
# Batch API halves everything. Update here if Anthropic's prices change.
PRICES: dict[str, Price] = {
    "haiku": Price(0.10, 0.50, long_context_multiplier=5.0),
    "sonnet": Price(2.00, 10.00),
    "opus": Price(4.00, 20.00),
}
CACHE_WRITE_X = 1.25
CACHE_READ_X = 0.05
BATCH_X = 0.5
LONG_CONTEXT_TOKENS = 100_000
HAIKU_SAFE_CHARS = 300_000      # ~75k tokens: keeps Haiku prompts well under the 100k price step


def model_for(tier: str) -> str:
    s = get_settings()
    return {"fast": s.model_fast, "write": s.model_write, "deep": s.model_deep}.get(tier, s.model_fast)


def _family(model: str) -> str:
    for fam in PRICES:
        if fam in model:
            return fam
    return "sonnet"   # unknown model: price conservatively


def cost_usd(model: str, input_tokens: int, output_tokens: int, cache_read: int = 0,
             cache_write: int = 0, batch: bool = False) -> float:
    p = PRICES[_family(model)]
    prompt_total = input_tokens + cache_read + cache_write
    mult = p.long_context_multiplier if prompt_total > LONG_CONTEXT_TOKENS else 1.0
    usd = (input_tokens * p.input + cache_write * p.input * CACHE_WRITE_X
           + cache_read * p.input * CACHE_READ_X + output_tokens * p.output) * mult / 1_000_000
    return usd * (BATCH_X if batch else 1.0)


# ── client (swappable in tests) ──────────────────────────────────────────────

_client = None
_client_lock = threading.Lock()


def set_client(client) -> None:
    """Tests: inject a fake Anthropic client."""
    global _client
    _client = client


def _get_client():
    global _client
    with _client_lock:
        if _client is None:
            key = get_settings().anthropic_api_key
            if not key:
                raise AIUnavailable("No Anthropic API key yet. Add one on the Set up page (step 1).")
            import anthropic
            _client = anthropic.Anthropic(api_key=key, timeout=anthropic.Timeout(120.0, connect=10.0),
                                          max_retries=3)
        return _client


# ── budget ───────────────────────────────────────────────────────────────────

def _month_start_utc() -> datetime:
    now = local_now()
    return to_utc_naive(now.replace(day=1, hour=0, minute=0, second=0, microsecond=0))


def month_spend(db=None) -> float:
    own = db is None
    db = db or SessionLocal()
    try:
        return float(db.scalar(select(func.coalesce(func.sum(AIUsage.cost_usd), 0.0))
                               .where(AIUsage.created_at >= _month_start_utc())) or 0.0)
    finally:
        if own:
            db.close()


def check_budget() -> None:
    cap = get_settings().ai_monthly_budget_usd
    if cap > 0 and month_spend() >= cap:
        raise AIBudgetExceeded(f"Monthly AI budget of ${cap:.2f} reached - AI work paused until next month "
                               f"(raise AI_MONTHLY_BUDGET_USD to continue)")


def _record(task: str, model: str, usage: Any, batch: bool = False) -> float:
    inp = int(getattr(usage, "input_tokens", 0) or 0)
    out = int(getattr(usage, "output_tokens", 0) or 0)
    cr = int(getattr(usage, "cache_read_input_tokens", 0) or 0)
    cw = int(getattr(usage, "cache_creation_input_tokens", 0) or 0)
    usd = cost_usd(model, inp, out, cr, cw, batch)
    db = SessionLocal()
    try:
        db.add(AIUsage(task=task, model=model, input_tokens=inp, output_tokens=out,
                       cache_read=cr, cache_write=cw, batch=batch, cost_usd=usd))
        db.commit()
        _maybe_alert(db)
    except Exception:
        logger.exception("could not record AI usage")
        db.rollback()
    finally:
        db.close()
    return usd


def _maybe_alert(db) -> None:
    cap = get_settings().ai_monthly_budget_usd
    if cap <= 0:
        return
    spent = month_spend(db)
    month = local_now().strftime("%Y-%m")
    state = kv_get(db, "budget_alerts")
    for level in (0.8, 1.0):
        tag = f"{month}:{level}"
        if spent >= cap * level and tag not in state.get("sent", []):
            state.setdefault("sent", []).append(tag)
            kv_set(db, "budget_alerts", state)
            db.commit()
            from launchpad.notify import notify
            notify("AI budget", f"${spent:.2f} of ${cap:.2f} used this month"
                   + (" - AI work is paused" if level >= 1.0 else ""), priority="high")


# ── calls ────────────────────────────────────────────────────────────────────

def _system_blocks(system: str | None, cached_context: str | None) -> list[dict] | None:
    blocks: list[dict] = []
    if system:
        blocks.append({"type": "text", "text": system})
    if cached_context:
        blocks.append({"type": "text", "text": cached_context, "cache_control": {"type": "ephemeral"}})
    return blocks or None


def build_params(tier: str, prompt: str, *, system: str | None = None, cached_context: str | None = None,
                 max_tokens: int = 2000, temperature: float | None = None) -> dict:
    model = model_for(tier)
    if _family(model) == "haiku" and len(prompt) + len(cached_context or "") > HAIKU_SAFE_CHARS:
        prompt = prompt[: max(10_000, HAIKU_SAFE_CHARS - len(cached_context or ""))]
    params: dict[str, Any] = {"model": model, "max_tokens": max_tokens,
                              "messages": [{"role": "user", "content": prompt}]}
    sys_blocks = _system_blocks(system, cached_context)
    if sys_blocks:
        params["system"] = sys_blocks
    # temperature is accepted for older call sites but not sent: current models and this SDK
    # version don't take sampling settings, and sending one fails every call.
    return {k: v for k, v in params.items() if k in _create_params()}


_CREATE_PARAMS: frozenset[str] | None = None


def _create_params() -> frozenset[str]:
    """The arguments messages.create() accepts in the installed SDK (so a stray one can't break calls)."""
    global _CREATE_PARAMS
    if _CREATE_PARAMS is None:
        try:
            import inspect

            import anthropic
            _CREATE_PARAMS = frozenset(inspect.signature(anthropic.resources.Messages.create).parameters) - {"self"}
        except Exception:  # noqa: BLE001
            _CREATE_PARAMS = frozenset({"model", "max_tokens", "messages", "system", "metadata", "stop_sequences"})
    return _CREATE_PARAMS


def _text(resp) -> str:
    return "".join(getattr(b, "text", "") for b in (resp.content or []))


def _friendly(e: Exception) -> str:
    """Say what went wrong in words that tell you what to do."""
    import anthropic
    if isinstance(e, anthropic.AuthenticationError):
        return "Anthropic didn't accept your API key. Add a new one on the Set up page."
    if isinstance(e, anthropic.PermissionDeniedError):
        return "Your Anthropic key can't use this model. Check your plan and billing in the Console."
    if isinstance(e, anthropic.RateLimitError):
        return "Anthropic is rate-limiting requests. LaunchPAD will try again shortly."
    if isinstance(e, (anthropic.APIConnectionError, anthropic.APITimeoutError)):
        return "Couldn't reach Anthropic. Check your internet connection."
    if isinstance(e, anthropic.BadRequestError) and "credit" in str(e).lower():
        return "Your Anthropic account is out of credit. Top it up in the Console."
    return f"The AI request failed: {str(e)[:200]}"


def ask(task: str, prompt: str, *, tier: str = "fast", system: str | None = None,
        cached_context: str | None = None, max_tokens: int = 2000, temperature: float | None = None) -> str:
    """One model call. Raises AIBudgetExceeded / AIUnavailable."""
    check_budget()
    params = build_params(tier, prompt, system=system, cached_context=cached_context,
                          max_tokens=max_tokens, temperature=temperature)
    try:
        resp = _get_client().messages.create(**params)
    except (AIBudgetExceeded, AIUnavailable):
        raise
    except Exception as e:
        raise AIUnavailable(_friendly(e)) from e
    _record(task, params["model"], getattr(resp, "usage", None))
    return _text(resp)


def ask_json(task: str, prompt: str, **kw) -> Any:
    """ask() and parse the reply as JSON (one retry asking for valid JSON)."""
    reply = ask(task, prompt, **kw)
    try:
        return parse_llm_json(reply)
    except ValueError:
        reply = ask(task, prompt + "\n\nYour previous reply was not valid JSON. Reply with JSON only.", **kw)
        return parse_llm_json(reply)


# ── Batch API (50% off; results usually within the hour) ─────────────────────

def submit_batch(task: str, requests: list[tuple[str, dict]]) -> str:
    """requests: [(custom_id, params from build_params)]. Returns the batch id."""
    check_budget()
    client = _get_client()
    batch = client.messages.batches.create(
        requests=[{"custom_id": cid, "params": params} for cid, params in requests])
    db = SessionLocal()
    try:
        state = kv_get(db, "batches")
        state[batch.id] = {"task": task, "count": len(requests)}
        kv_set(db, "batches", state)
        db.commit()
    finally:
        db.close()
    return batch.id


def collect_batch(batch_id: str) -> dict[str, str] | None:
    """None while still running; else {custom_id: reply text} for the requests that succeeded."""
    client = _get_client()
    batch = client.messages.batches.retrieve(batch_id)
    if getattr(batch, "processing_status", "") != "ended":
        return None
    db = SessionLocal()
    try:
        task = kv_get(db, "batches").get(batch_id, {}).get("task", "batch")
    finally:
        db.close()
    out: dict[str, str] = {}
    for item in client.messages.batches.results(batch_id):
        result = item.result
        if getattr(result, "type", "") == "succeeded":
            msg = result.message
            _record(task, msg.model, msg.usage, batch=True)
            out[item.custom_id] = _text(msg)
    return out

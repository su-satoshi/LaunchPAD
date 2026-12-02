"""
Rule filter: decide for free which jobs are worth an AI score.

v1 scored 8,568 jobs and 96% came back as poor fits. These rules drop most of
those before any model sees them. Each rejection keeps its reason so you can
see on the dashboard why something was left out.

Two passes:
  prefilter(job)   - title, location, age, excluded words. Runs on listing data only,
                     before we spend a request fetching the full ad.
  full_filter(job) - job type, pay rule and lane routing, once the description is in.
"""
from __future__ import annotations

from datetime import timedelta

from launchpad.db import Job
from launchpad.pipeline.normalize import classify, detect_job_type, location_ok, parse_pay
from launchpad.util import norm_text, utcnow

_IT_VOLUNTEER_LANE = "runner"


def _age_days(job: Job) -> float | None:
    ref = job.posted_at or job.found_at
    return (utcnow() - ref).total_seconds() / 86400 if ref else None


def _excluded(text: str, prefs: dict) -> str | None:
    t = norm_text(text)
    for kw in prefs.get("exclude_keywords", []):
        k = norm_text(kw)
        if k and f" {k} " in f" {t} ":
            return kw
    return None


def prefilter(job: Job, prefs: dict) -> str | None:
    """Return a rejection reason, or None if the job should go on."""
    cat, lane, is_it = classify(job.title, prefs)
    if not cat:
        return "title outside your categories"
    job.category, job.lane, job.is_it = cat, lane, is_it
    if not location_ok(job.location, prefs, remote="remote" in (job.location or "").lower()):
        return f"location '{job.location}' outside your area"
    hit = _excluded(job.title, prefs)
    if hit:
        return f"excluded keyword '{hit}'"
    lane_prefs = prefs[job.lane]
    age = _age_days(job)
    if age is not None and job.posted_at and age > lane_prefs["max_job_age_days"]:
        return f"posted {int(age)} days ago"
    return None


def full_filter(job: Job, prefs: dict) -> str | None:
    """Return a rejection reason, or None. Sets job_type, pay and the final lane."""
    if job.lane not in ("runner", "coach"):
        return "title outside your categories"
    hit = _excluded(f"{job.title} {job.description[:4000]}", prefs)
    if hit:
        return f"excluded keyword '{hit}'"

    if not job.job_type:
        job.job_type = detect_job_type(job.title, "", job.description)
    job.is_volunteer = job.job_type == "volunteer"

    if job.pay_hourly is None:
        pay = parse_pay(f"{job.title}\n{job.description[:6000]}", prefs["pay"]["hours_per_year"])
        job.pay_min, job.pay_max, job.pay_period, job.pay_hourly = pay.min, pay.max, pay.period, pay.hourly

    from launchpad.pipeline.rules import years_required
    yrs = years_required(job.description)
    if yrs is not None:
        job.score_detail = {**(job.score_detail or {}), "years_required": yrs}

    # IT volunteer roles go to the Runner (it applies for you); other IT roles to the Coach
    if job.is_it and job.is_volunteer:
        job.lane = _IT_VOLUNTEER_LANE
    lane = prefs[job.lane]

    if job.lane == "runner":
        if not job.is_it and job.is_volunteer:
            return "volunteer role outside IT"
        if job.job_type and job.job_type not in lane["job_types"]:
            return f"{job.job_type.replace('_', ' ')} role (Runner takes casual / part-time)"
        if not job.job_type:
            return "job type not stated (Runner only applies to clearly casual / part-time roles)"
        if not job.is_volunteer:
            reason = _pay_rule(job, prefs)
            if reason:
                return reason
    else:
        if job.job_type and job.job_type not in lane["job_types"]:
            return f"{job.job_type.replace('_', ' ')} role not in your Coach job types"
        it_floor = float(prefs["pay"].get("min_hourly_it") or 0)
        if it_floor and job.pay_hourly is not None and _top_hourly(job, prefs) < it_floor:
            return f"pay about ${_top_hourly(job, prefs):.2f}/hr is under your ${it_floor:.0f}/hr IT floor"
    ceiling = float(prefs["pay"].get("max_hourly") or 0)
    if ceiling and job.pay_hourly is not None and job.pay_hourly > ceiling:
        return f"pay about ${job.pay_hourly:.2f}/hr is above your ${ceiling:.0f}/hr ceiling"
    if yrs is not None and yrs > int(lane.get("max_years_required", 3)):
        return f"asks for {yrs}+ years of experience"
    return None


def _top_hourly(job: Job, prefs: dict) -> float:
    top = job.pay_max if job.pay_period == "hour" and job.pay_max else (job.pay_hourly or 0)
    if job.pay_period == "year" and job.pay_max:
        top = job.pay_max / prefs["pay"]["hours_per_year"]
    return float(top or 0)


def _pay_rule(job: Job, prefs: dict) -> str | None:
    pay = prefs["pay"]
    floor = float(pay["min_hourly_non_it"])
    if job.pay_hourly is not None:
        top = job.pay_max if job.pay_period == "hour" and job.pay_max else job.pay_hourly
        if job.pay_period == "year" and job.pay_max:
            top = job.pay_max / pay["hours_per_year"]
        if top < floor:
            return f"pay about ${top:.2f}/hr is under your ${floor:.0f}/hr floor"
        return None
    if job.job_type == "casual" and pay.get("casual_unknown_pay_ok", True):
        return None          # casual award rates include the 25% loading
    if job.job_type == "part_time" and pay.get("part_time_unknown_pay_ok", True):
        return None
    return "pay not stated"


def is_stale(job: Job, prefs: dict) -> bool:
    lane = prefs.get(job.lane or "runner", prefs["runner"])
    ref = job.posted_at or job.found_at
    return bool(ref) and utcnow() - ref > timedelta(days=lane["max_job_age_days"])

"""
The daily rhythm (Melbourne time by default):

  every N hours     search -> rule filter -> score            (N = SEARCH_EVERY_HOURS, default 4)
  every 10 min      collect Batch API scores
  every minute      Runner: send the next due application (inside your window only)
  07:30 + searches  Runner: top up today's plan
  06:00 + searches  Coach: build today's IT review packs
  every 30 min      Inbox sync; reminders every 15 min
  09:00             follow-up reminders / drafts
  12:00             referral-thread replies (drafts)
  every 20 min      find where to apply (company careers system, company site or email), then plan
  every 6 hours     Social: find hiring posts, draft replies (autopilot posts where you switched it on)
  every 12 hours    hiring signals from the news (funding, offices, acquisitions) -> cold email drafts
  08:20             graduate programs: reminders 14 days ahead + prepared application; page watcher
  10:10             recruitment agencies: profile refresh reminders / update email drafts
  every 2 hours     replies to your posts, comments and cold emails
  00:05             roll yesterday's unsent items back into the pool
  03:00             expire stale jobs
  Sunday 20:00      adapt the Runner's daily target to its interview rate
"""
from __future__ import annotations

import asyncio
import logging

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger
from apscheduler.triggers.interval import IntervalTrigger

from launchpad.ai import AIBudgetExceeded, AIUnavailable
from launchpad.config import get_settings
from launchpad.db import SessionLocal

logger = logging.getLogger(__name__)
scheduler: AsyncIOScheduler | None = None


def _db_job(fn):
    def run():
        db = SessionLocal()
        try:
            return fn(db)
        except (AIBudgetExceeded, AIUnavailable) as e:
            logger.warning(f"{fn.__name__}: {e}")
        except Exception:
            logger.exception(f"{fn.__name__} failed")
        finally:
            db.close()
    run.__name__ = fn.__name__
    return run


async def search_cycle(manual: bool = False) -> dict:
    from launchpad.pipeline.run import finish_status, run_search, search_status, set_phase
    res = await run_search(keep_open=True, manual=manual)
    if res.get("skipped"):
        return res
    try:
        set_phase("planning")
        await asyncio.to_thread(_db_job(_plan))
        set_phase("planning", "Preparing your IT applications")
        await asyncio.to_thread(_packs)
    finally:
        if search_status().get("running"):
            finish_status()
    return res


def _plan(db):
    from launchpad.runner.planner import plan_today
    return plan_today(db)


def _packs():
    from launchpad.coach.packs import build_daily_packs
    try:
        return build_daily_packs()
    except (AIBudgetExceeded, AIUnavailable) as e:
        logger.warning(f"packs: {e}")
    except Exception:
        logger.exception("packs failed")


def _collect(db):
    from launchpad.pipeline.score import collect_score_batches
    n = collect_score_batches(db)
    if n:
        _plan(db)
    return n


def _inbox():
    from launchpad.inbox.sync import sync_inbox
    try:
        return sync_inbox()
    except Exception as e:
        logger.warning(f"inbox sync: {e}")


def _reminders(db):
    from launchpad.inbox.sync import due_reminders
    return due_reminders(db)


def _follow_ups(db):
    from launchpad.coach.outreach import schedule_follow_ups
    return schedule_follow_ups(db)


def _roll(db):
    from launchpad.runner.planner import roll_over
    return roll_over(db)


def _expire(db):
    from launchpad.pipeline.run import expire_stale
    return expire_stale(db)


def _adapt(db):
    from launchpad.runner.worker import adapt_target
    return adapt_target(db)


async def _tick():
    from launchpad.runner.worker import run_due
    try:
        await run_due()
    except Exception:
        logger.exception("runner tick failed")


async def _referral_replies():
    from launchpad.coach.outreach import discover_referral_replies
    try:
        await discover_referral_replies()
    except Exception as e:
        logger.warning(f"referral replies: {e}")


async def _routes():
    """Jobs scored since the last search: find where to apply, then top up today's plan."""
    from launchpad.discovery.route import resolve_pending
    db = SessionLocal()
    try:
        counts = await resolve_pending(db)
        if counts:
            _plan(db)
    except Exception as e:
        logger.warning(f"routes: {e}")
    finally:
        db.close()


async def _deliver_due():
    from launchpad.coach.outreach import deliver_due
    try:
        await deliver_due()
    except Exception as e:
        logger.warning(f"deliver: {e}")


async def _signals():
    from launchpad.coach.signals import scan
    try:
        await scan()
    except Exception as e:
        logger.warning(f"signals: {e}")


async def _grads():
    from launchpad.coach.grads import daily
    try:
        await daily()
    except Exception as e:
        logger.warning(f"grads: {e}")


async def _agencies():
    from launchpad.coach.agencies import daily
    try:
        await daily()
    except Exception as e:
        logger.warning(f"agencies: {e}")


async def _social_scan():
    from launchpad.coach.social import scan_all
    try:
        await scan_all()
    except Exception as e:
        logger.warning(f"social scan: {e}")


async def _reply_check():
    from launchpad.coach.social import check_replies
    try:
        await check_replies()
    except Exception as e:
        logger.warning(f"reply check: {e}")


def start() -> None:
    global scheduler
    s = get_settings()
    if not s.scheduler_enabled or scheduler is not None:
        return
    tz = s.tz
    sch = AsyncIOScheduler(timezone=tz)
    # plain functions run in APScheduler's thread pool; coroutines on the event loop
    sch.add_job(search_cycle, IntervalTrigger(hours=s.search_every_hours, jitter=600), id="search",
                max_instances=1, coalesce=True)
    sch.add_job(_db_job(_collect), IntervalTrigger(minutes=10), id="collect", max_instances=1)
    sch.add_job(_tick, IntervalTrigger(minutes=1), id="runner", max_instances=1, coalesce=True)
    sch.add_job(_db_job(_plan), CronTrigger(hour=7, minute=30, timezone=tz), id="plan")
    sch.add_job(_packs, CronTrigger(hour=6, minute=0, timezone=tz), id="packs", max_instances=1)
    sch.add_job(_inbox, IntervalTrigger(minutes=30), id="inbox", max_instances=1)
    sch.add_job(_db_job(_reminders), IntervalTrigger(minutes=15), id="reminders")
    sch.add_job(_db_job(_follow_ups), CronTrigger(hour=9, minute=0, timezone=tz), id="follow_ups")
    sch.add_job(_referral_replies, CronTrigger(hour=12, minute=0, timezone=tz), id="referral_replies")
    sch.add_job(_routes, IntervalTrigger(minutes=20), id="routes", max_instances=1, coalesce=True)
    sch.add_job(_social_scan, IntervalTrigger(hours=6, jitter=900), id="social_scan", max_instances=1)
    sch.add_job(_reply_check, IntervalTrigger(hours=2, jitter=300), id="reply_check", max_instances=1)
    sch.add_job(_deliver_due, IntervalTrigger(minutes=1), id="deliver_due", max_instances=1, coalesce=True)
    sch.add_job(_signals, IntervalTrigger(hours=12, jitter=1200), id="signals", max_instances=1)
    sch.add_job(_grads, CronTrigger(hour=8, minute=20, timezone=tz), id="grads", max_instances=1)
    sch.add_job(_agencies, CronTrigger(hour=10, minute=10, timezone=tz), id="agencies", max_instances=1)
    sch.add_job(_db_job(_roll), CronTrigger(hour=0, minute=5, timezone=tz), id="rollover")
    sch.add_job(_db_job(_expire), CronTrigger(hour=3, minute=0, timezone=tz), id="expire")
    sch.add_job(_db_job(_adapt), CronTrigger(day_of_week="sun", hour=20, minute=0, timezone=tz),
                id="adapt")
    sch.start()
    scheduler = sch
    logger.info("Scheduler started")


def stop() -> None:
    global scheduler
    if scheduler is not None:
        scheduler.shutdown(wait=False)
        scheduler = None


def next_runs() -> dict:
    if scheduler is None:
        return {}
    return {j.id: j.next_run_time.isoformat() if j.next_run_time else None for j in scheduler.get_jobs()}

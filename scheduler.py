"""
Simple daily scheduler for the TIF scraper.

Usage:
    from scheduler import run_on_schedule
    run_on_schedule("06:30", scrape_function)

This uses a simple sleep loop — for production use, prefer cron (Linux)
or Task Scheduler (Windows).  See README.md for setup instructions.
"""

from __future__ import annotations

import logging
import time
from datetime import datetime, timedelta
from typing import Callable

logger = logging.getLogger(__name__)


def _seconds_until(target_time: str) -> float:
    """
    Calculate seconds until the next occurrence of target_time (HH:MM format).

    If the target time has already passed today, returns seconds until
    that time tomorrow.
    """
    now = datetime.now()
    hour, minute = map(int, target_time.split(":"))
    target = now.replace(hour=hour, minute=minute, second=0, microsecond=0)

    if target <= now:
        target += timedelta(days=1)

    return (target - now).total_seconds()


def run_on_schedule(target_time: str, func: Callable[[], None]) -> None:
    """
    Run `func` daily at `target_time` (HH:MM format, 24-hour clock).

    This blocks the calling thread indefinitely.  Press Ctrl+C to stop.

    Args:
        target_time: Time to run, e.g. "06:30".
        func: Callable that performs the scraping work.
    """
    logger.info("Scheduler started. Will run daily at %s.", target_time)

    while True:
        wait = _seconds_until(target_time)
        next_run = datetime.now() + timedelta(seconds=wait)
        logger.info("Next run at %s (in %.0f seconds)", next_run.strftime("%Y-%m-%d %H:%M"), wait)

        try:
            time.sleep(wait)
        except KeyboardInterrupt:
            logger.info("Scheduler interrupted by user.")
            break

        logger.info("Starting scheduled run at %s", datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
        try:
            func()
        except Exception:
            logger.exception("Scheduled run failed.")

        # Sleep a bit to avoid re-triggering within the same minute
        time.sleep(61)

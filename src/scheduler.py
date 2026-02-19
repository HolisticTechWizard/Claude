"""
10 PM nightly scheduler.

Run this as a long-running background process:
    python -m src.scheduler

Or use the cron entry printed by `python main.py --install-cron`.
"""
import logging
import time
from datetime import datetime

import schedule

from src.config import SCHEDULE_TIME

log = logging.getLogger(__name__)


def _run_debrief() -> None:
    """Import here to avoid circular imports and to surface errors cleanly."""
    from main import run_debrief
    log.info("Scheduler triggered at %s", datetime.now().isoformat())
    run_debrief()


def start_scheduler() -> None:
    """Block forever, running the debrief every day at SCHEDULE_TIME."""
    log.info("Scheduler started. Debrief will run daily at %s.", SCHEDULE_TIME)
    schedule.every().day.at(SCHEDULE_TIME).do(_run_debrief)

    while True:
        schedule.run_pending()
        time.sleep(30)


def cron_entry() -> str:
    """Return a crontab line that runs main.py at the configured time."""
    import shutil
    import sys
    import os

    hour, minute = SCHEDULE_TIME.split(":")
    python = shutil.which("python3") or shutil.which("python") or sys.executable
    cwd = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    return (
        f"{minute} {hour} * * * cd {cwd} && {python} main.py >> {cwd}/debrief.log 2>&1"
    )

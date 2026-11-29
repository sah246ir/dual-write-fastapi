from datetime import UTC, datetime

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.interval import IntervalTrigger

from .main import renew_expiring_channels


def add_job(scheduler: AsyncIOScheduler) -> None:
    """Check for expiring watch channels every hour."""
    scheduler.add_job(
        renew_expiring_channels,
        IntervalTrigger(hours=1),
        id="renew_expiring_channels",
        next_run_time=datetime.now(UTC),
        max_instances=1,
        replace_existing=True,
    )

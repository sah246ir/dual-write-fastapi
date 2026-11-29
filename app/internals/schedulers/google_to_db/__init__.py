from datetime import UTC, datetime

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.interval import IntervalTrigger

from app.internals.settings import settings

from .main import sync_all_accounts


def add_job(scheduler: AsyncIOScheduler) -> None:
    """Schedule the fallback poll every SYNC_INTERVAL_MINUTES."""
    scheduler.add_job(
        sync_all_accounts,
        IntervalTrigger(minutes=settings.sync_interval_minutes),
        id="sync_all_accounts",
        next_run_time=datetime.now(UTC),
        max_instances=1,
        replace_existing=True,
    )

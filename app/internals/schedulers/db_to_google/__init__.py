from datetime import UTC, datetime

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.interval import IntervalTrigger

from app.internals.settings import settings

from .main import process_pending_events


def add_job(scheduler: AsyncIOScheduler) -> None:
    """Schedule the outbox push every PUSH_INTERVAL_SECONDS."""
    scheduler.add_job(
        process_pending_events,
        IntervalTrigger(seconds=settings.push_interval_seconds),
        id="process_pending_events",
        next_run_time=datetime.now(UTC),
        max_instances=1,
        replace_existing=True,
    )

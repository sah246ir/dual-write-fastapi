from apscheduler.schedulers.asyncio import AsyncIOScheduler

from . import db_to_google, google_to_db, watch_channels

scheduler = AsyncIOScheduler()


def register_jobs() -> None:
    """Add all background jobs to the scheduler."""
    for job in (watch_channels, google_to_db, db_to_google):
        job.add_job(scheduler)


__all__ = ["register_jobs", "scheduler"]

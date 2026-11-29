from apscheduler.schedulers.asyncio import AsyncIOScheduler

from . import google_to_db, watch_channels

scheduler = AsyncIOScheduler()


def register_jobs() -> None:
    for job in (watch_channels, google_to_db):
        job.add_job(scheduler)


__all__ = ["register_jobs", "scheduler"]

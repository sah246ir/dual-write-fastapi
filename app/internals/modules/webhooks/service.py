import logging
from datetime import UTC, datetime, time, timedelta
from zoneinfo import ZoneInfo

import httpx
from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.internals.database import SessionLocal
from app.internals.models import Event, GoogleAccount, SyncStatus
from app.internals.modules.auth.exceptions import GoogleAuthExpiredError
from app.internals.modules.auth.service import get_access_token, subscribe_to_calendar
from app.internals.services.google_calendar import (
    GoogleCalendarService,
    GoogleEvent,
    GoogleEventDateTime,
)

logger = logging.getLogger(__name__)


async def get_account_by_channel(session: AsyncSession, channel_id: str) -> GoogleAccount | None:
    return await session.scalar(
        select(GoogleAccount).where(GoogleAccount.watch_channel_id == channel_id)
    )


def to_datetime(value: GoogleEventDateTime | None, timezone: str) -> datetime | None:
    if value is None:
        return None
    if value.date_time is not None:
        if value.date_time.tzinfo is None:
            return value.date_time.replace(tzinfo=ZoneInfo(timezone))
        return value.date_time
    if value.date is not None:
        return datetime.combine(value.date, time(), ZoneInfo(timezone))
    return None


async def apply_google_event(session: AsyncSession, google_event: GoogleEvent, calendar_timezone: str) -> None:
    if google_event.recurring_event_id:
        return

    event = await session.scalar(select(Event).where(Event.google_event_id == google_event.id))

    if google_event.status == "cancelled":
        if event is not None and event.deleted_at is None:
            event.deleted_at = datetime.now(UTC)
            event.etag = google_event.etag
            event.sync_status = SyncStatus.synced
            logger.info("Deleted event %s from Google change", event.id)
        return

    if event is not None and (event.etag == google_event.etag or event.deleted_at is not None):
        return

    timezone = (google_event.start and google_event.start.time_zone) or calendar_timezone
    start_time = to_datetime(google_event.start, timezone)
    end_time = to_datetime(google_event.end, timezone)
    if start_time is None or end_time is None:
        return

    if event is None:
        event = Event(google_event_id=google_event.id)
        session.add(event)

    event.title = google_event.summary or "(No title)"
    event.description = google_event.description
    event.location = google_event.location
    event.timezone = timezone
    event.start_time = start_time
    event.end_time = end_time
    event.recurrence = google_event.recurrence
    event.etag = google_event.etag
    event.sync_status = SyncStatus.synced
    logger.info("Saved event %s from Google change", google_event.id)


async def sync_account(account_id: int) -> None:
    async with SessionLocal() as session:
        account = await session.get(GoogleAccount, account_id)
        if account is None:
            return
        try:
            calendar = GoogleCalendarService(await get_access_token(session, account))
        except GoogleAuthExpiredError:
            logger.warning("Skipping sync for %s: Google access expired, user must sign in again", account.email)
            return

        await session.refresh(account, with_for_update=True)
        sync_token = account.sync_token
        page_token = None

        while True:
            try:
                page = await calendar.list_events(sync_token=sync_token, page_token=page_token)
            except httpx.HTTPStatusError as e:
                if e.response.status_code == 410 and sync_token:
                    logger.warning("Sync token expired for %s, running a full sync", account.email)
                    sync_token, page_token = None, None
                    continue
                raise

            for google_event in page.items:
                await apply_google_event(session, google_event, page.time_zone or "UTC")

            if page.next_page_token:
                page_token = page.next_page_token
                continue

            account.sync_token = page.next_sync_token
            break

        await session.commit()
        logger.info("Synced Google Calendar changes for %s", account.email)


def needs_renewal():
    return or_(
        GoogleAccount.watch_channel_id.is_(None),
        GoogleAccount.watch_expires_at.is_(None),
        GoogleAccount.watch_expires_at < datetime.now(UTC) + timedelta(hours=24),
    )


async def renew_channel(account_id: int) -> None:
    async with SessionLocal() as session:
        account = await session.get(GoogleAccount, account_id)
        if account is None:
            return
        await get_access_token(session, account)

        account = await session.scalar(
            select(GoogleAccount)
            .where(GoogleAccount.id == account_id, needs_renewal())
            .with_for_update(skip_locked=True)
            .execution_options(populate_existing=True)
        )
        if account is None:
            return
        await subscribe_to_calendar(session, account)


async def renew_expiring_channels() -> None:
    async with SessionLocal() as session:
        account_ids = list(await session.scalars(select(GoogleAccount.id).where(needs_renewal())))

    logger.info("Channel renewal: %d account(s) due", len(account_ids))
    for account_id in account_ids:
        try:
            await renew_channel(account_id)
        except GoogleAuthExpiredError:
            logger.warning("Skipping channel renewal for account %s: Google access expired", account_id)
        except Exception:
            logger.exception("Channel renewal failed for account %s", account_id)


async def sync_all_accounts() -> None:
    async with SessionLocal() as session:
        account_ids = list(await session.scalars(select(GoogleAccount.id)))

    for account_id in account_ids:
        try:
            await sync_account(account_id)
        except Exception:
            logger.exception("Scheduled sync failed for account %s", account_id)

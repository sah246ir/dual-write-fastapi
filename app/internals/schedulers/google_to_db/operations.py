import logging
from datetime import UTC, datetime, time
from enum import StrEnum
from typing import NamedTuple
from zoneinfo import ZoneInfo

import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.internals.database import SessionLocal
from app.internals.models import Event, GoogleAccount, SyncStatus
from app.internals.modules.auth.exceptions import GoogleAuthExpiredError
from app.internals.modules.auth.service import get_access_token
from app.internals.services.google_calendar import (
    GoogleCalendarService,
    GoogleEvent,
    GoogleEventDateTime,
)

logger = logging.getLogger(__name__)


def to_datetime(value: GoogleEventDateTime | None, timezone: str) -> datetime | None:
    """Convert Google's dateTime or all-day date to an aware datetime."""
    if value is None:
        return None
    if value.date_time is not None:
        if value.date_time.tzinfo is None:
            return value.date_time.replace(tzinfo=ZoneInfo(timezone))
        return value.date_time
    if value.date is not None:
        return datetime.combine(value.date, time(), ZoneInfo(timezone))
    return None


class InboundOperation(StrEnum):
    skip = "skip"
    create = "create"
    update = "update"
    delete = "delete"


class EventContext(NamedTuple):
    operation: InboundOperation
    event: Event | None


async def get_event_context(session: AsyncSession, google_event: GoogleEvent) -> EventContext:
    """Decide what an incoming Google change should do to the local row."""
    if google_event.recurring_event_id:
        return EventContext(InboundOperation.skip, None)

    event = await session.scalar(select(Event).where(Event.google_event_id == google_event.id))

    if event is None:
        if google_event.status == "cancelled":
            return EventContext(InboundOperation.skip, None)
        return EventContext(InboundOperation.create, None)

    # Local changes not yet pushed win over Google's older version.
    if event.pending_operation is not None or event.deleted_at is not None:
        return EventContext(InboundOperation.skip, event)
    if google_event.status == "cancelled":
        return EventContext(InboundOperation.delete, event)
    if event.etag == google_event.etag:
        return EventContext(InboundOperation.skip, event)
    return EventContext(InboundOperation.update, event)


def save_google_fields(event: Event, google_event: GoogleEvent, calendar_timezone: str) -> bool:
    """Copy Google's fields onto the row; False if start or end is missing."""
    timezone = (google_event.start and google_event.start.time_zone) or calendar_timezone
    start_time = to_datetime(google_event.start, timezone)
    end_time = to_datetime(google_event.end, timezone)
    if start_time is None or end_time is None:
        return False

    event.title = google_event.summary or "(No title)"
    event.description = google_event.description
    event.location = google_event.location
    event.timezone = timezone
    event.start_time = start_time
    event.end_time = end_time
    event.recurrence = google_event.recurrence
    event.etag = google_event.etag
    event.sync_status = SyncStatus.synced
    return True


async def apply_google_event(
    session: AsyncSession, account_id: int, google_event: GoogleEvent, calendar_timezone: str
) -> None:
    """Apply one Google change to the database."""
    operation, event = await get_event_context(session, google_event)

    match operation:
        case InboundOperation.skip:
            return
        case InboundOperation.delete:
            event.deleted_at = datetime.now(UTC)
            event.etag = google_event.etag
            event.sync_status = SyncStatus.synced
            logger.info("Deleted event %s from Google change", event.id)
        case InboundOperation.create:
            event = Event(google_event_id=google_event.id, google_account_id=account_id)
            if save_google_fields(event, google_event, calendar_timezone):
                session.add(event)
                logger.info("Created event from Google event %s", google_event.id)
        case InboundOperation.update:
            if save_google_fields(event, google_event, calendar_timezone):
                logger.info("Updated event %s from Google change", event.id)


async def sync_account(account_id: int) -> None:
    """Fetch changes since the last sync token and apply them; full sync if the token expired."""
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
                await apply_google_event(session, account.id, google_event, page.time_zone or "UTC")

            if page.next_page_token:
                page_token = page.next_page_token
                continue

            account.sync_token = page.next_sync_token
            break

        await session.commit()
        logger.info("Synced Google Calendar changes for %s", account.email)


async def sync_account_safely(account_id: int) -> None:
    """Run sync_account for background callers, logging failures instead of raising them."""
    try:
        await sync_account(account_id)
    except Exception:
        logger.exception("Sync failed for account %s", account_id)

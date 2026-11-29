import logging
import uuid
from zoneinfo import ZoneInfo

import httpx
from sqlalchemy import or_, select

from app.internals.database import SessionLocal
from app.internals.models import Event, GoogleAccount, PendingOperation, SyncStatus
from app.internals.modules.auth.exceptions import GoogleAuthExpiredError
from app.internals.modules.auth.service import get_access_token
from app.internals.services.google_calendar import (
    GoogleCalendarService,
    GoogleEventCreate,
    GoogleEventDateTime,
    GoogleEventUpdate,
)

logger = logging.getLogger(__name__)


def to_google_fields(event: Event) -> dict:
    """Map an Event row to the fields Google Calendar expects."""
    tz = ZoneInfo(event.timezone)
    return {
        "summary": event.title,
        "description": event.description,
        "location": event.location,
        "start": GoogleEventDateTime(date_time=event.start_time.astimezone(tz), time_zone=event.timezone),
        "end": GoogleEventDateTime(date_time=event.end_time.astimezone(tz), time_zone=event.timezone),
        "recurrence": event.recurrence,
    }


def is_due():
    """Filter for rows that still have an operation to push and attempts left."""
    return (
        Event.pending_operation.is_not(None),
        Event.remaining_attempts > 0,
        or_(Event.sync_status == SyncStatus.pending, Event.sync_status == SyncStatus.failed),
    )


def is_retryable(error: Exception) -> bool:
    """True for errors that may succeed later: 429, 5xx, network errors, expired auth."""
    if isinstance(error, httpx.HTTPStatusError):
        code = error.response.status_code
        return code == 429 or code >= 500
    return isinstance(error, (httpx.RequestError, GoogleAuthExpiredError))


async def send_to_google(calendar: GoogleCalendarService, event: Event) -> None:
    """Send the row's pending operation to Google Calendar."""
    google_event_id = event.google_event_id or event.id.hex

    match event.pending_operation:
        case PendingOperation.delete:
            try:
                await calendar.delete_event(google_event_id)
            except httpx.HTTPStatusError as e:
                if e.response.status_code not in (404, 410):
                    raise
            return
        case PendingOperation.create:
            try:
                google_event = await calendar.create_event(
                    GoogleEventCreate(id=google_event_id, **to_google_fields(event))
                )
            except httpx.HTTPStatusError as e:
                # Already created by an earlier attempt whose response was lost.
                if e.response.status_code != 409:
                    raise
                google_event = await calendar.update_event(
                    google_event_id, GoogleEventUpdate(**to_google_fields(event))
                )
        case PendingOperation.update:
            google_event = await calendar.update_event(
                google_event_id, GoogleEventUpdate(**to_google_fields(event))
            )

    event.google_event_id = google_event.id
    event.etag = google_event.etag


async def push_event(event_id: uuid.UUID) -> None:
    """Lock one queued event, push it and record success or failure."""
    async with SessionLocal() as session:
        event = await session.get(Event, event_id)
        if event is None:
            return
        account = await session.get(GoogleAccount, event.google_account_id) if event.google_account_id else None

        try:
            if account is None:
                raise LookupError("Event has no connected Google account")
            calendar = GoogleCalendarService(await get_access_token(session, account))

            event = await session.scalar(
                select(Event)
                .where(Event.id == event_id, *is_due())
                .with_for_update(skip_locked=True)
                .execution_options(populate_existing=True)
            )
            if event is None:
                return

            operation = event.pending_operation
            await send_to_google(calendar, event)
        except Exception as error:
            if event is None:
                return
            event.remaining_attempts -= 1
            event.sync_status = SyncStatus.failed
            event.last_error = str(error)[:1000]
            if is_retryable(error) and event.remaining_attempts > 0:
                logger.warning(
                    "Push of event %s failed (%d attempts left), retrying: %s",
                    event.id, event.remaining_attempts, error,
                )
            else:
                event.remaining_attempts = 0
                logger.error("Push of event %s failed permanently: %s", event.id, error)
            await session.commit()
            return

        event.sync_status = SyncStatus.synced
        event.pending_operation = None
        event.last_error = None
        await session.commit()
        logger.info("Pushed %s for event %s to Google Calendar", operation, event.id)

import logging
import uuid
from datetime import UTC, datetime
from zoneinfo import ZoneInfo

import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.internals.models import Event, SyncStatus
from app.internals.services.google_calendar import (
    GoogleCalendarService,
    GoogleEventCreate,
    GoogleEventDateTime,
    GoogleEventUpdate,
)

from .exceptions import EventNotFoundError, InvalidEventError
from .recurrence import to_rrule
from .schema import EventCreate, EventUpdate

logger = logging.getLogger(__name__)


def to_google_fields(event: Event) -> dict:
    tz = ZoneInfo(event.timezone)
    return {
        "summary": event.title,
        "description": event.description,
        "location": event.location,
        "start": GoogleEventDateTime(date_time=event.start_time.astimezone(tz), time_zone=event.timezone),
        "end": GoogleEventDateTime(date_time=event.end_time.astimezone(tz), time_zone=event.timezone),
        "recurrence": event.recurrence,
    }


async def push_to_google(calendar: GoogleCalendarService, event: Event) -> None:
    try:
        if event.deleted_at:
            if event.google_event_id:
                try:
                    await calendar.delete_event(event.google_event_id)
                except httpx.HTTPStatusError as e:
                    if e.response.status_code not in (404, 410):
                        raise
        elif event.google_event_id:
            google_event = await calendar.update_event(
                event.google_event_id, GoogleEventUpdate(**to_google_fields(event))
            )
            event.etag = google_event.etag
        else:
            google_event = await calendar.create_event(GoogleEventCreate(**to_google_fields(event)))
            event.google_event_id = google_event.id
            event.etag = google_event.etag
        event.sync_status = SyncStatus.synced
        logger.info("Synced event %s to Google Calendar", event.id)
    except httpx.HTTPError:
        event.sync_status = SyncStatus.failed
        logger.exception("Failed to sync event %s to Google Calendar", event.id)


async def save_and_push(session: AsyncSession, calendar: GoogleCalendarService, event: Event) -> Event:
    event.sync_status = SyncStatus.pending
    await session.commit()
    await session.refresh(event)

    await push_to_google(calendar, event)
    await session.commit()
    await session.refresh(event)
    return event


async def create_event(
    session: AsyncSession, calendar: GoogleCalendarService, data: EventCreate
) -> Event:
    event = Event(
        **data.model_dump(exclude={"recurrence"}),
        recurrence=to_rrule(data.recurrence, data.timezone) if data.recurrence else None,
    )
    session.add(event)
    return await save_and_push(session, calendar, event)


async def get_event(session: AsyncSession, event_id: uuid.UUID) -> Event:
    event = await session.get(Event, event_id)
    if event is None or event.deleted_at is not None:
        raise EventNotFoundError
    return event


async def list_events(session: AsyncSession, limit: int, offset: int) -> list[Event]:
    result = await session.scalars(
        select(Event)
        .where(Event.deleted_at.is_(None))
        .order_by(Event.start_time)
        .limit(limit)
        .offset(offset)
    )
    return list(result.all())


async def update_event(
    session: AsyncSession, calendar: GoogleCalendarService, event_id: uuid.UUID, data: EventUpdate
) -> Event:
    event = await get_event(session, event_id)

    changes = data.model_dump(exclude_unset=True, exclude={"recurrence"})
    if "recurrence" in data.model_fields_set:
        timezone = changes.get("timezone", event.timezone)
        changes["recurrence"] = to_rrule(data.recurrence, timezone) if data.recurrence else None
    for field, value in changes.items():
        setattr(event, field, value)

    tz = ZoneInfo(event.timezone)
    if event.start_time.tzinfo is None:
        event.start_time = event.start_time.replace(tzinfo=tz)
    if event.end_time.tzinfo is None:
        event.end_time = event.end_time.replace(tzinfo=tz)
    if event.end_time <= event.start_time:
        raise InvalidEventError("`end_time` must be after `start_time`")

    return await save_and_push(session, calendar, event)


async def delete_event(
    session: AsyncSession, calendar: GoogleCalendarService, event_id: uuid.UUID
) -> None:
    event = await get_event(session, event_id)
    event.deleted_at = datetime.now(UTC)
    await save_and_push(session, calendar, event)

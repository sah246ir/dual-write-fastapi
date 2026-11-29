import logging
import uuid
from datetime import UTC, datetime
from zoneinfo import ZoneInfo

from sqlalchemy import literal_column, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.internals.models import Event, GoogleAccount, PendingOperation, SyncStatus

from .exceptions import EventNotFoundError, InvalidEventError
from .schema import EventCreate, EventUpdate
from .utils import to_rrule

logger = logging.getLogger(__name__)


async def create_event(session: AsyncSession, account: GoogleAccount, data: EventCreate) -> Event:
    """Save a new event and queue it for creation in Google."""
    event_id = uuid.uuid4()
    event = Event(
        id=event_id,
        google_event_id=event_id.hex,
        google_account_id=account.id,
        **data.model_dump(exclude={"recurrence"}),
        recurrence=to_rrule(data.recurrence, data.timezone) if data.recurrence else None,
        sync_status=SyncStatus.pending,
        pending_operation=PendingOperation.create,
    )
    session.add(event)
    await session.commit()
    await session.refresh(event)
    logger.info("Queued create for event %s", event.id)
    return event


async def get_event(session: AsyncSession, event_id: uuid.UUID) -> Event:
    """Fetch an event that is not deleted, or raise EventNotFoundError."""
    event = await session.get(Event, event_id)
    if event is None or event.deleted_at is not None:
        raise EventNotFoundError
    return event


async def list_events(session: AsyncSession, limit: int, offset: int) -> list[Event]:
    """Return one page of events that are not deleted."""
    result = await session.scalars(
        select(Event)
        .where(Event.deleted_at.is_(None))
        .order_by(Event.start_time)
        .limit(limit)
        .offset(offset)
    )
    return list(result.all())


async def update_event(session: AsyncSession, event_id: uuid.UUID, data: EventUpdate) -> Event:
    """Apply the changed fields and queue an update (or create, if never pushed)."""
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

    operation = PendingOperation.create if event.etag is None else PendingOperation.update
    event.sync_status = SyncStatus.pending
    event.pending_operation = operation
    event.remaining_attempts = literal_column("DEFAULT")
    event.last_error = None
    await session.commit()
    await session.refresh(event)
    logger.info("Queued %s for event %s", operation, event.id)
    return event


async def delete_event(session: AsyncSession, event_id: uuid.UUID) -> None:
    """Mark the event deleted and queue its deletion in Google."""
    event = await get_event(session, event_id)
    event.deleted_at = datetime.now(UTC)
    event.sync_status = SyncStatus.pending
    event.pending_operation = PendingOperation.delete
    event.remaining_attempts = literal_column("DEFAULT")
    event.last_error = None
    await session.commit()
    logger.info("Queued delete for event %s", event.id)

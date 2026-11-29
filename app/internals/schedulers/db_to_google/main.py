import logging

from sqlalchemy import select

from app.internals.database import SessionLocal
from app.internals.models import Event

from .operations import is_due, push_event

logger = logging.getLogger(__name__)


async def process_pending_events() -> None:
    """Push up to 50 queued events to Google, oldest change first."""
    async with SessionLocal() as session:
        event_ids = list(
            await session.scalars(
                select(Event.id).where(*is_due()).order_by(Event.updated_at).limit(50)
            )
        )

    for event_id in event_ids:
        try:
            await push_event(event_id)
        except Exception:
            logger.exception("Unexpected error pushing event %s", event_id)

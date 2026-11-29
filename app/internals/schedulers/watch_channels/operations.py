import logging
import uuid
from datetime import UTC, datetime, timedelta

import httpx
from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.internals.database import SessionLocal
from app.internals.models import GoogleAccount
from app.internals.modules.auth.service import get_access_token
from app.internals.modules.webhooks.utils import channel_token
from app.internals.services.google_calendar import GoogleCalendarService, GoogleWatchChannel
from app.internals.settings import settings

logger = logging.getLogger(__name__)


async def subscribe_to_calendar(session: AsyncSession, account: GoogleAccount) -> GoogleWatchChannel:
    """Open a new watch channel, save it, then stop the old one."""
    calendar = GoogleCalendarService(await get_access_token(session, account))
    old_channel_id, old_resource_id = account.watch_channel_id, account.watch_resource_id

    channel_id = str(uuid.uuid4())
    channel = await calendar.watch_events(
        channel_id, webhook_url=settings.google_calendar_webhook, token=channel_token(channel_id)
    )

    # Commit before any other Google call: Google sends a "sync" notification as soon as the
    # channel opens, and the webhook ignores channels that are not saved yet.
    account.watch_channel_id = channel.id
    account.watch_resource_id = channel.resource_id
    account.watch_expires_at = (
        datetime.fromtimestamp(channel.expiration / 1000, UTC) if channel.expiration else None
    )
    await session.commit()
    logger.info(
        "Subscribed %s to calendar changes: old channel %s, new channel %s, expires %s",
        account.email, old_channel_id, channel.id, account.watch_expires_at,
    )

    if old_channel_id and old_resource_id:
        try:
            await calendar.stop_channel(old_channel_id, old_resource_id)
        except httpx.HTTPStatusError as e:
            if e.response.status_code != 404:
                logger.warning("Could not stop old watch channel %s: %s", old_channel_id, e.response.text)
        except httpx.RequestError:
            logger.warning("Could not reach Google to stop old watch channel %s", old_channel_id)

    return channel


def needs_renewal():
    """Filter for accounts with no channel or one expiring within 24 hours."""
    return or_(
        GoogleAccount.watch_channel_id.is_(None),
        GoogleAccount.watch_expires_at.is_(None),
        GoogleAccount.watch_expires_at < datetime.now(UTC) + timedelta(hours=24),
    )


async def renew_channel(account_id: int) -> None:
    """Lock the account and renew its channel if it is still due."""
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

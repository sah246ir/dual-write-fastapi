import logging
import secrets
import uuid
from datetime import UTC, datetime, timedelta

import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.internals.models import GoogleAccount
from app.internals.modules.webhooks.utils import channel_token
from app.internals.services.google_calendar import GoogleCalendarService, GoogleWatchChannel
from app.internals.services.google_oauth import (
    GoogleOAuthService,
    GoogleTokenResponse,
    GoogleUserInfo,
)
from app.internals.settings import settings

from .exceptions import GoogleAuthExpiredError, MissingRefreshTokenError
from .utils import hash_token

logger = logging.getLogger(__name__)


async def save_google_account(
    session: AsyncSession, tokens: GoogleTokenResponse, user: GoogleUserInfo
) -> GoogleAccount:
    expires_at = datetime.now(UTC) + timedelta(seconds=tokens.expires_in)
    account = await session.scalar(select(GoogleAccount).where(GoogleAccount.google_sub == user.sub))

    if account is None:
        if not tokens.refresh_token:
            raise MissingRefreshTokenError
        account = GoogleAccount(google_sub=user.sub, refresh_token=tokens.refresh_token)
        session.add(account)
    elif tokens.refresh_token:
        account.refresh_token = tokens.refresh_token

    account.email = user.email
    account.access_token = tokens.access_token
    account.scope = tokens.scope
    account.token_expires_at = expires_at

    await session.commit()
    await session.refresh(account)
    return account


async def subscribe_to_calendar(session: AsyncSession, account: GoogleAccount) -> GoogleWatchChannel:
    calendar = GoogleCalendarService(await get_access_token(session, account))
    old_channel_id, old_resource_id = account.watch_channel_id, account.watch_resource_id

    channel_id = str(uuid.uuid4())
    channel = await calendar.watch_events(
        channel_id, webhook_url=settings.google_calendar_webhook, token=channel_token(channel_id)
    )

    if old_channel_id and old_resource_id:
        try:
            await calendar.stop_channel(old_channel_id, old_resource_id)
        except httpx.HTTPStatusError as e:
            if e.response.status_code != 404:
                logger.warning("Could not stop old watch channel %s: %s", old_channel_id, e.response.text)
        except httpx.RequestError:
            logger.warning("Could not reach Google to stop old watch channel %s", old_channel_id)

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
    return channel


async def issue_api_token(session: AsyncSession, account: GoogleAccount) -> str:
    token = secrets.token_urlsafe(32)
    account.api_token_hash = hash_token(token)
    await session.commit()
    return token


async def get_account_by_api_token(session: AsyncSession, token: str) -> GoogleAccount | None:
    return await session.scalar(
        select(GoogleAccount).where(GoogleAccount.api_token_hash == hash_token(token))
    )


async def get_access_token(session: AsyncSession, account: GoogleAccount) -> str:
    if account.token_expires_at > datetime.now(UTC) + timedelta(minutes=1):
        return account.access_token

    try:
        tokens = await GoogleOAuthService().refresh_access_token(account.refresh_token)
    except httpx.HTTPStatusError as e:
        if e.response.status_code in (400, 401) and "invalid_grant" in e.response.text:
            logger.warning("Google refresh token for %s is expired or revoked", account.email)
            raise GoogleAuthExpiredError from e
        raise
    account.access_token = tokens.access_token
    account.token_expires_at = datetime.now(UTC) + timedelta(seconds=tokens.expires_in)
    if tokens.refresh_token:
        account.refresh_token = tokens.refresh_token
    await session.commit()
    return account.access_token

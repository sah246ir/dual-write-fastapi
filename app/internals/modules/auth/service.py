import logging
import secrets
from datetime import UTC, datetime, timedelta

import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.internals.models import GoogleAccount
from app.internals.services.google_oauth import (
    GoogleOAuthService,
    GoogleTokenResponse,
    GoogleUserInfo,
)

from .exceptions import GoogleAuthExpiredError, MissingRefreshTokenError
from .utils import hash_token

logger = logging.getLogger(__name__)


async def save_google_account(
    session: AsyncSession, tokens: GoogleTokenResponse, user: GoogleUserInfo
) -> GoogleAccount:
    """Create or update the Google account with fresh OAuth tokens."""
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


async def issue_api_token(session: AsyncSession, account: GoogleAccount) -> str:
    """Generate a new API token for the account and store only its hash."""
    token = secrets.token_urlsafe(32)
    account.api_token_hash = hash_token(token)
    await session.commit()
    return token


async def get_account_by_api_token(session: AsyncSession, token: str) -> GoogleAccount | None:
    """Look up the account that owns this API token."""
    return await session.scalar(
        select(GoogleAccount).where(GoogleAccount.api_token_hash == hash_token(token))
    )


async def get_access_token(session: AsyncSession, account: GoogleAccount) -> str:
    """Return a valid Google access token, refreshing it when it is about to expire."""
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

from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.internals.models import GoogleAccount
from app.internals.services.google_oauth import (
    GoogleOAuthService,
    GoogleTokenResponse,
    GoogleUserInfo,
)

from .exceptions import GoogleNotConnectedError, MissingRefreshTokenError
from .schema import ConnectionStatus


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


async def get_connected_account(session: AsyncSession) -> GoogleAccount | None:
    return await session.scalar(
        select(GoogleAccount).order_by(GoogleAccount.updated_at.desc()).limit(1)
    )


async def get_access_token(session: AsyncSession) -> str:
    account = await get_connected_account(session)
    if account is None:
        raise GoogleNotConnectedError

    if account.token_expires_at > datetime.now(UTC) + timedelta(minutes=1):
        return account.access_token

    tokens = await GoogleOAuthService().refresh_access_token(account.refresh_token)
    account.access_token = tokens.access_token
    account.token_expires_at = datetime.now(UTC) + timedelta(seconds=tokens.expires_in)
    if tokens.refresh_token:
        account.refresh_token = tokens.refresh_token
    await session.commit()
    return account.access_token


def to_connection_status(account: GoogleAccount | None) -> ConnectionStatus:
    if account is None:
        return ConnectionStatus(connected=False)
    return ConnectionStatus(
        connected=True,
        email=account.email,
        scope=account.scope,
        connected_at=account.created_at,
    )

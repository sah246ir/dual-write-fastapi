import secrets
from typing import Annotated

import httpx
from fastapi import APIRouter, Cookie, Depends, HTTPException, Response, status
from fastapi.responses import RedirectResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.internals.database import get_session
from app.internals.services.google_oauth import GoogleOAuthService

from .schema import ConnectionStatus
from .service import (
    MissingRefreshTokenError,
    get_connected_account,
    save_google_account,
    to_connection_status,
)

router = APIRouter(
    prefix="/auth/google",
    tags=["auth"]
)

STATE_COOKIE = "google_oauth_state"

oauth = GoogleOAuthService()

Session = Annotated[AsyncSession, Depends(get_session)]


@router.get("/login")
def login():
    state = secrets.token_urlsafe(32)
    response = RedirectResponse(oauth.get_authorization_url(state))
    response.set_cookie(STATE_COOKIE, state, max_age=600, httponly=True, samesite="lax")
    return response


@router.get("/callback", response_model=ConnectionStatus)
async def callback(
    session: Session,
    response: Response,
    code: str | None = None,
    state: str | None = None,
    error: str | None = None,
    saved_state: str | None = Cookie(default=None, alias=STATE_COOKIE),
):
    if error:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, f"Google authorization failed: {error}")
    if not code or not state or not saved_state or not secrets.compare_digest(state, saved_state):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Invalid OAuth state")

    try:
        tokens = await oauth.exchange_code(code)
        user = await oauth.get_user_info(tokens.access_token)
    except httpx.HTTPStatusError as e:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, f"Google OAuth failed: {e.response.text}")
    except httpx.RequestError:
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, "Could not reach Google")

    try:
        account = await save_google_account(session, tokens, user)
    except MissingRefreshTokenError:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Google did not return a refresh token")

    response.delete_cookie(STATE_COOKIE)
    return to_connection_status(account)


@router.get("/status", response_model=ConnectionStatus)
async def connection_status(session: Session):
    return to_connection_status(await get_connected_account(session))

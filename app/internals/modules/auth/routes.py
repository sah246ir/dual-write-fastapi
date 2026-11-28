import secrets

import httpx
from fastapi import APIRouter, Cookie, HTTPException, status
from fastapi.responses import JSONResponse, RedirectResponse

from app.internals.services.google_oauth import GoogleOAuthService

router = APIRouter(
    prefix="/auth/google",
    tags=["auth"]
)

STATE_COOKIE = "google_oauth_state"

oauth = GoogleOAuthService()


@router.get("/login")
def login():
    state = secrets.token_urlsafe(32)
    response = RedirectResponse(oauth.get_authorization_url(state))
    response.set_cookie(STATE_COOKIE, state, max_age=600, httponly=True, samesite="lax")
    return response


@router.get("/callback")
async def callback(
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

    response = JSONResponse({"connected": True, "email": user.email, "scope": tokens.scope})
    response.delete_cookie(STATE_COOKIE)
    return response

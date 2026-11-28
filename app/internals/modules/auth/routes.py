import secrets
import uuid

from fastapi import APIRouter, Cookie, HTTPException, Response, status
from fastapi.responses import RedirectResponse

from app.internals.database import SessionDep
from app.internals.middlewares.api_auth import CurrentAccountDep
from app.internals.services.google_oauth import GoogleOAuthService
from app.internals.services.google_calendar import GoogleCalendarService
from app.internals.settings import settings

from .schema import ConnectionStatus, LoginResponse
from .service import issue_api_token, save_google_account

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


@router.get("/callback", response_model=LoginResponse)
async def callback(
    session: SessionDep,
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

    tokens = await oauth.exchange_code(code)
    user = await oauth.get_user_info(tokens.access_token)
    account = await save_google_account(session, tokens, user)
    api_token = await issue_api_token(session, account)
    
    calendar = GoogleCalendarService(
        tokens.access_token
    )
    await calendar.watch_events(
        str(uuid.uuid4()),
        webhook_url=settings.google_calendar_webhook
    )
    response.delete_cookie(STATE_COOKIE)
    return LoginResponse(access_token=api_token, email=account.email)


@router.get("/status", response_model=ConnectionStatus)
async def connection_status(account: CurrentAccountDep):
    return ConnectionStatus(
        connected=True,
        email=account.email,
        scope=account.scope,
        connected_at=account.created_at,
    )

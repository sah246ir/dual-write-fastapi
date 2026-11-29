import secrets

from fastapi import APIRouter, Cookie, HTTPException, Response, status
from fastapi.responses import RedirectResponse

from app.internals.database import SessionDep
from app.internals.middlewares.api_auth import CurrentAccountDep
from app.internals.services.google_oauth import GoogleOAuthService
from app.internals.schedulers.watch_channels.operations import subscribe_to_calendar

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
    """Redirect to Google's consent screen with a CSRF state cookie."""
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
    """Finish OAuth: store tokens, subscribe to calendar changes and issue an API token."""
    if error:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, f"Google authorization failed: {error}")
    if not code or not state or not saved_state or not secrets.compare_digest(state, saved_state):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Invalid OAuth state")

    tokens = await oauth.exchange_code(code)
    user = await oauth.get_user_info(tokens.access_token)
    account = await save_google_account(session, tokens, user)

    await subscribe_to_calendar(session, account)

    api_token = await issue_api_token(session, account)

    response.delete_cookie(STATE_COOKIE)
    return LoginResponse(access_token=api_token, email=account.email)


@router.get("/status", response_model=ConnectionStatus)
async def connection_status(account: CurrentAccountDep):
    """Show which Google account the API token belongs to."""
    return ConnectionStatus(
        connected=True,
        email=account.email,
        scope=account.scope,
        connected_at=account.created_at,
    )

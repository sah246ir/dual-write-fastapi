from urllib.parse import urlencode

import httpx

from app.internals.settings import settings

from .schema import GoogleTokenResponse, GoogleUserInfo

GOOGLE_AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
GOOGLE_TOKEN_URL = "https://oauth2.googleapis.com/token"
GOOGLE_REVOKE_URL = "https://oauth2.googleapis.com/revoke"
GOOGLE_USERINFO_URL = "https://www.googleapis.com/oauth2/v3/userinfo"

DEFAULT_SCOPES = [
    # Read/write access to events only: enough for event CRUD, incremental sync and
    # push notifications (events.watch), without access to calendar settings or sharing.
    "https://www.googleapis.com/auth/calendar.events",
    # The connected account's email, to show the connection status.
    "email",
]


class GoogleOAuthService:
    """Thin async wrapper around Google's OAuth 2.0 endpoints."""

    def __init__(
        self,
        client_id: str = settings.google_client_id,
        client_secret: str = settings.google_client_secret,
        redirect_uri: str = settings.google_redirect,
        scopes: list[str] | None = None,
        timeout: float = 10.0,
    ):
        self.client_id = client_id
        self.client_secret = client_secret
        self.redirect_uri = redirect_uri
        self.scopes = scopes or DEFAULT_SCOPES
        self.timeout = timeout

    def get_authorization_url(self, state: str) -> str:
        """Build the Google consent-screen URL to redirect the user to.

        `access_type=offline` + `prompt=consent` makes Google return a refresh token,
        which we need to keep calling the Calendar API after the access token expires.
        """
        params = {
            "client_id": self.client_id,
            "redirect_uri": self.redirect_uri,
            "response_type": "code",
            "scope": " ".join(self.scopes),
            "access_type": "offline",
            "prompt": "consent",
            "include_granted_scopes": "true",
            "state": state,
        }
        return f"{GOOGLE_AUTH_URL}?{urlencode(params)}"

    async def exchange_code(self, code: str) -> GoogleTokenResponse:
        """Exchange the authorization code from the callback for tokens."""
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            response = await client.post(
                GOOGLE_TOKEN_URL,
                data={
                    "code": code,
                    "client_id": self.client_id,
                    "client_secret": self.client_secret,
                    "redirect_uri": self.redirect_uri,
                    "grant_type": "authorization_code",
                },
            )
        response.raise_for_status()
        return GoogleTokenResponse.model_validate(response.json())

    async def refresh_access_token(self, refresh_token: str) -> GoogleTokenResponse:
        """Get a new access token using a stored refresh token."""
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            response = await client.post(
                GOOGLE_TOKEN_URL,
                data={
                    "refresh_token": refresh_token,
                    "client_id": self.client_id,
                    "client_secret": self.client_secret,
                    "grant_type": "refresh_token",
                },
            )
        response.raise_for_status()
        return GoogleTokenResponse.model_validate(response.json())

    async def revoke_token(self, token: str) -> None:
        """Revoke an access or refresh token (revoking a refresh token revokes both)."""
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            response = await client.post(GOOGLE_REVOKE_URL, data={"token": token})
        response.raise_for_status()

    async def get_user_info(self, access_token: str) -> GoogleUserInfo:
        """Fetch the connected account's email (requires the `email` scope)."""
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            response = await client.get(
                GOOGLE_USERINFO_URL,
                headers={"Authorization": f"Bearer {access_token}"},
            )
        response.raise_for_status()
        return GoogleUserInfo.model_validate(response.json())

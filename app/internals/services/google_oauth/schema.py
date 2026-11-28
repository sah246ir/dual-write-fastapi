from pydantic import BaseModel


class GoogleTokenResponse(BaseModel):
    """Response from Google's token endpoint (code exchange or refresh)."""

    access_token: str
    expires_in: int
    token_type: str
    scope: str
    # Only returned on the first consent (or when prompt=consent is used).
    refresh_token: str | None = None


class GoogleUserInfo(BaseModel):
    """Response from Google's userinfo endpoint with only the `email` scope."""

    sub: str
    email: str
    email_verified: bool | None = None

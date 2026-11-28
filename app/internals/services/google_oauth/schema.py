from pydantic import BaseModel


class GoogleTokenResponse(BaseModel):
    access_token: str
    expires_in: int
    token_type: str
    scope: str
    refresh_token: str | None = None


class GoogleUserInfo(BaseModel):
    sub: str
    email: str
    email_verified: bool | None = None

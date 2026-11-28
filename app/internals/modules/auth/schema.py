from datetime import datetime

from pydantic import BaseModel


class LoginResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    email: str
    message: str = "Send this token in the Authorization header as: Bearer <access_token>"


class ConnectionStatus(BaseModel):
    connected: bool
    email: str | None = None
    scope: str | None = None
    connected_at: datetime | None = None

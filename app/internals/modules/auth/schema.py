from datetime import datetime

from pydantic import BaseModel


class ConnectionStatus(BaseModel):
    connected: bool
    email: str | None = None
    scope: str | None = None
    connected_at: datetime | None = None

from datetime import datetime

from pydantic import BaseModel


class SubscriptionResponse(BaseModel):
    channel_id: str
    expires_at: datetime | None
    warning: str | None = None

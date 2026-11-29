import hashlib
import hmac

from app.internals.settings import settings


def channel_token(channel_id: str) -> str:
    """HMAC of the channel ID, used to verify that notifications come from our channel."""
    key = settings.google_client_secret.encode()
    return hmac.new(key, channel_id.encode(), hashlib.sha256).hexdigest()

import hmac
import logging
from datetime import UTC, datetime

from fastapi import APIRouter, BackgroundTasks, Header, HTTPException, status

from app.internals.database import SessionDep
from app.internals.middlewares.api_auth import CurrentAccountDep
from app.internals.schedulers.google_to_db.operations import sync_account_safely
from app.internals.schedulers.watch_channels.operations import subscribe_to_calendar

from .schema import SubscriptionResponse
from .service import get_account_by_channel
from .utils import channel_token

router = APIRouter(
    prefix="/webhooks",
    tags=["webhooks"]
)

logger = logging.getLogger(__name__)


@router.post("/google-calendar", status_code=status.HTTP_200_OK)
async def google_webhook(
    session: SessionDep,
    background_tasks: BackgroundTasks,
    x_goog_channel_id: str = Header(),
    x_goog_channel_token: str | None = Header(default=None),
):
    """Receive any Google notification for the channel and run an incremental sync in the background."""
    expected_token = channel_token(x_goog_channel_id)
    if not x_goog_channel_token or not hmac.compare_digest(x_goog_channel_token, expected_token):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Invalid channel token")

    account = await get_account_by_channel(session, x_goog_channel_id)
    if account is None:
        logger.info("Ignoring notification for channel %s: not an account's current channel", x_goog_channel_id)
        return

    # Includes the initial "sync" notification Google sends when a channel opens,
    # so a newly connected calendar is imported right away.
    background_tasks.add_task(sync_account_safely, account.id)


@router.post("/google-calendar/subscribe", response_model=SubscriptionResponse)
async def subscribe(session: SessionDep, account: CurrentAccountDep):
    """Start a watch channel for the account's calendar, unless a live one exists."""
    if (
        account.watch_channel_id
        and account.watch_expires_at
        and account.watch_expires_at > datetime.now(UTC)
    ):
        return SubscriptionResponse(
            channel_id=account.watch_channel_id,
            expires_at=account.watch_expires_at,
            warning=f"Already subscribed. Current channel expires at {account.watch_expires_at.isoformat()}",
        )

    channel = await subscribe_to_calendar(session, account)
    return SubscriptionResponse(channel_id=channel.id, expires_at=account.watch_expires_at)

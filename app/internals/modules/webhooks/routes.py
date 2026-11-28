import hmac

from fastapi import APIRouter, BackgroundTasks, Header, HTTPException, status

from app.internals.database import SessionDep

from .service import get_account_by_channel, sync_account
from .utils import channel_token

router = APIRouter(
    prefix="/webhooks",
    tags=["webhooks"]
)


@router.post("/google-calendar", status_code=status.HTTP_204_NO_CONTENT)
async def google_webhook(
    session: SessionDep,
    background_tasks: BackgroundTasks,
    x_goog_channel_id: str = Header(),
    x_goog_resource_state: str = Header(),
    x_goog_channel_token: str | None = Header(default=None),
):
    expected_token = channel_token(x_goog_channel_id)
    if not x_goog_channel_token or not hmac.compare_digest(x_goog_channel_token, expected_token):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Invalid channel token")

    account = await get_account_by_channel(session, x_goog_channel_id)
    if account is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Unknown channel")

    if x_goog_resource_state == "sync":
        return

    background_tasks.add_task(sync_account, account.id)

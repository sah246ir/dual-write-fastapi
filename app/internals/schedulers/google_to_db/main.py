import logging

from sqlalchemy import select

from app.internals.database import SessionLocal
from app.internals.models import GoogleAccount

from .operations import sync_account

logger = logging.getLogger(__name__)


async def sync_all_accounts() -> None:
    """Run an incremental sync for every connected account."""
    async with SessionLocal() as session:
        account_ids = list(await session.scalars(select(GoogleAccount.id)))

    for account_id in account_ids:
        try:
            await sync_account(account_id)
        except Exception:
            logger.exception("Scheduled sync failed for account %s", account_id)

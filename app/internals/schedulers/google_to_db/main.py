from sqlalchemy import select

from app.internals.database import SessionLocal
from app.internals.models import GoogleAccount

from .operations import sync_account_safely


async def sync_all_accounts() -> None:
    """Run an incremental sync for every connected account."""
    async with SessionLocal() as session:
        account_ids = list(await session.scalars(select(GoogleAccount.id)))

    for account_id in account_ids:
        await sync_account_safely(account_id)

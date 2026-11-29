from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.internals.models import GoogleAccount


async def get_account_by_channel(session: AsyncSession, channel_id: str) -> GoogleAccount | None:
    return await session.scalar(
        select(GoogleAccount).where(GoogleAccount.watch_channel_id == channel_id)
    )

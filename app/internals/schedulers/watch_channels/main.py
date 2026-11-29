import logging

from sqlalchemy import select

from app.internals.database import SessionLocal
from app.internals.models import GoogleAccount
from app.internals.modules.auth.exceptions import GoogleAuthExpiredError

from .operations import needs_renewal, renew_channel

logger = logging.getLogger(__name__)


async def renew_expiring_channels() -> None:
    """Renew watch channels that are missing or expire within 24 hours."""
    async with SessionLocal() as session:
        account_ids = list(await session.scalars(select(GoogleAccount.id).where(needs_renewal())))

    logger.info("Channel renewal: %d account(s) due", len(account_ids))
    for account_id in account_ids:
        try:
            await renew_channel(account_id)
        except GoogleAuthExpiredError:
            logger.warning("Skipping channel renewal for account %s: Google access expired", account_id)
        except Exception:
            logger.exception("Channel renewal failed for account %s", account_id)

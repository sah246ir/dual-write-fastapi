from typing import Annotated

from fastapi import Depends

from app.internals.database import SessionDep
from app.internals.middlewares.api_auth import CurrentAccountDep
from app.internals.modules.auth.service import get_access_token
from app.internals.services.google_calendar import GoogleCalendarService


async def require_google_auth(session: SessionDep, account: CurrentAccountDep) -> GoogleCalendarService:
    """Return a Calendar client authorised as the current account."""
    return GoogleCalendarService(await get_access_token(session, account))


GoogleCalendarDep = Annotated[GoogleCalendarService, Depends(require_google_auth)]

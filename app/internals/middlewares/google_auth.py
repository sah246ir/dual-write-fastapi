from typing import Annotated

from fastapi import Depends

from app.internals.database import SessionDep
from app.internals.modules.auth.service import get_access_token
from app.internals.services.google_calendar import GoogleCalendarService


async def require_google_auth(session: SessionDep) -> GoogleCalendarService:
    return GoogleCalendarService(await get_access_token(session))


GoogleCalendarDep = Annotated[GoogleCalendarService, Depends(require_google_auth)]

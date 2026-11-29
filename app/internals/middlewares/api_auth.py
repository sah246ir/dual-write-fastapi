from typing import Annotated

from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.internals.database import SessionDep
from app.internals.models import GoogleAccount
from app.internals.modules.auth.exceptions import InvalidApiTokenError
from app.internals.modules.auth.service import get_account_by_api_token

bearer = HTTPBearer(auto_error=False)


async def require_auth(
    session: SessionDep,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
) -> GoogleAccount:
    """Resolve the bearer API token to its Google account, or raise 401."""
    if credentials is None:
        raise InvalidApiTokenError
    account = await get_account_by_api_token(session, credentials.credentials)
    if account is None:
        raise InvalidApiTokenError
    return account


CurrentAccountDep = Annotated[GoogleAccount, Depends(require_auth)]

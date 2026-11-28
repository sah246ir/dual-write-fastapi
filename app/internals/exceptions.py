import httpx
from fastapi import FastAPI, Request, status
from fastapi.responses import JSONResponse

from app.internals.modules.auth.exceptions import GoogleNotConnectedError, MissingRefreshTokenError
from app.internals.modules.events.exceptions import EventNotFoundError, InvalidEventError


async def httpx_status_exception_handler(request: Request, exc: httpx.HTTPStatusError):
    return JSONResponse(
        status_code=status.HTTP_400_BAD_REQUEST,
        content={"detail": f"Google OAuth failed: {exc.response.text}"},
    )


async def httpx_request_exception_handler(request: Request, exc: httpx.RequestError):
    return JSONResponse(
        status_code=status.HTTP_502_BAD_GATEWAY,
        content={"detail": "Could not reach Google"},
    )


async def missing_refresh_token_handler(request: Request, exc: MissingRefreshTokenError):
    return JSONResponse(
        status_code=status.HTTP_400_BAD_REQUEST,
        content={"detail": "Google did not return a refresh token"},
    )


async def google_not_connected_handler(request: Request, exc: GoogleNotConnectedError):
    return JSONResponse(
        status_code=status.HTTP_409_CONFLICT,
        content={"detail": "Google account not connected. Visit /auth/google/login first"},
    )


async def event_not_found_handler(request: Request, exc: EventNotFoundError):
    return JSONResponse(
        status_code=status.HTTP_404_NOT_FOUND,
        content={"detail": "Event not found"},
    )


async def invalid_event_handler(request: Request, exc: InvalidEventError):
    return JSONResponse(
        status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
        content={"detail": str(exc)},
    )


def register_exception_handlers(app: FastAPI) -> None:
    app.add_exception_handler(httpx.HTTPStatusError, httpx_status_exception_handler)
    app.add_exception_handler(httpx.RequestError, httpx_request_exception_handler)
    app.add_exception_handler(MissingRefreshTokenError, missing_refresh_token_handler)
    app.add_exception_handler(GoogleNotConnectedError, google_not_connected_handler)
    app.add_exception_handler(EventNotFoundError, event_not_found_handler)
    app.add_exception_handler(InvalidEventError, invalid_event_handler)

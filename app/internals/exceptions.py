import httpx
from fastapi import FastAPI, Request, status
from fastapi.responses import JSONResponse

from app.internals.modules.auth.exceptions import (
    GoogleAuthExpiredError,
    InvalidApiTokenError,
    MissingRefreshTokenError,
)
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


async def invalid_api_token_handler(request: Request, exc: InvalidApiTokenError):
    return JSONResponse(
        status_code=status.HTTP_401_UNAUTHORIZED,
        content={
            "error": "invalid_api_token",
            "detail": "Missing or invalid token. Sign in at /auth/google/login to get one",
        },
        headers={"WWW-Authenticate": "Bearer"},
    )


async def google_auth_expired_handler(request: Request, exc: GoogleAuthExpiredError):
    return JSONResponse(
        status_code=status.HTTP_401_UNAUTHORIZED,
        content={
            "error": "google_auth_expired",
            "detail": "Google access expired or was revoked. Sign in again at /auth/google/login",
        },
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
    """Map domain and Google errors to HTTP responses."""
    app.exception_handler(httpx.HTTPStatusError)(httpx_status_exception_handler)
    app.exception_handler(httpx.RequestError)(httpx_request_exception_handler)
    app.exception_handler(MissingRefreshTokenError)(missing_refresh_token_handler)
    app.exception_handler(InvalidApiTokenError)(invalid_api_token_handler)
    app.exception_handler(GoogleAuthExpiredError)(google_auth_expired_handler)
    app.exception_handler(EventNotFoundError)(event_not_found_handler)
    app.exception_handler(InvalidEventError)(invalid_event_handler)

import httpx
from fastapi import FastAPI, Request, status
from fastapi.responses import JSONResponse

from app.internals.modules.auth.service import MissingRefreshTokenError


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


def register_exception_handlers(app: FastAPI) -> None:
    app.add_exception_handler(httpx.HTTPStatusError, httpx_status_exception_handler)
    app.add_exception_handler(httpx.RequestError, httpx_request_exception_handler)
    app.add_exception_handler(MissingRefreshTokenError, missing_refresh_token_handler)

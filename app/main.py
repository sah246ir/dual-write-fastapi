import asyncio
from contextlib import asynccontextmanager
from datetime import UTC, datetime

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from .internals.exceptions import register_exception_handlers
from .internals.migrations import run_migrations
from .internals.modules.auth.routes import router as authRouter
from .internals.modules.events.routes import router as eventsRouter
from .internals.modules.webhooks.routes import router as webhooksRouter
from .internals.modules.webhooks.service import renew_expiring_channels, sync_all_accounts
from .internals.scheduler import scheduler
from .internals.settings import settings


@asynccontextmanager
async def lifespan(app: FastAPI):
    await asyncio.to_thread(run_migrations)

    scheduler.add_job(
        renew_expiring_channels,
        "interval",
        hours=1,
        next_run_time=datetime.now(UTC),
        max_instances=1,
        id="renew_expiring_channels",
        replace_existing=True,
    )
    scheduler.add_job(
        sync_all_accounts,
        "interval",
        minutes=settings.sync_interval_minutes,
        next_run_time=datetime.now(UTC),
        max_instances=1,
        id="sync_all_accounts",
        replace_existing=True,
    )
    scheduler.start()
    yield
    scheduler.shutdown(wait=False)


app = FastAPI(lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
    allow_private_network=True,
)
register_exception_handlers(app)
app.include_router(router=authRouter)
app.include_router(router=eventsRouter)
app.include_router(router=webhooksRouter)

@app.get("/")
def read_root():
    return {"Hello": "World"}
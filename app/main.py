import asyncio
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from .internals.exceptions import register_exception_handlers
from .internals.migrations import run_migrations
from .internals.modules.auth.routes import router as authRouter
from .internals.modules.events.routes import router as eventsRouter
from .internals.modules.webhooks.routes import router as webhooksRouter
from .internals.schedulers import register_jobs, scheduler
from .internals.settings import settings

logging.basicConfig(
    level=logging.DEBUG if settings.debug else logging.INFO,
    format="%(asctime)s %(levelname)-7s %(name)s: %(message)s",
)
# These log every HTTP call and every job run at INFO, which buries the app's own logs.
logging.getLogger("httpx").setLevel(logging.WARNING)
logging.getLogger("apscheduler").setLevel(logging.WARNING)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Apply migrations and start the background jobs; stop them on shutdown."""
    await asyncio.to_thread(run_migrations)

    register_jobs()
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
    """Health check."""
    return {"Hello": "World"}
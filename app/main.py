from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from .internals.exceptions import register_exception_handlers
from .internals.modules.auth.routes import router as authRouter
from .internals.modules.events.routes import router as eventsRouter
from .internals.modules.events.routes import webhook_router as eventsWebhookRouter

app = FastAPI()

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
app.include_router(router=eventsWebhookRouter)

@app.get("/")
def read_root():
    return {"Hello": "World"}
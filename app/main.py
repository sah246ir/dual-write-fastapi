from fastapi import FastAPI
from .internals.exceptions import register_exception_handlers
from .internals.modules.auth.routes import router as authRouter
from .internals.modules.events.routes import router as eventsRouter

app = FastAPI()

register_exception_handlers(app)
app.include_router(router=authRouter)
app.include_router(router=eventsRouter)

@app.get("/")
def read_root():
    return {"Hello": "World"}
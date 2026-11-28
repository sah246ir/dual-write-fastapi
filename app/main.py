from fastapi import FastAPI
from .internals.exceptions import register_exception_handlers
from .internals.modules.auth.routes import router as authRouter

app = FastAPI()

register_exception_handlers(app)
app.include_router(router=authRouter)

@app.get("/")
def read_root():
    return {"Hello": "World"}
from fastapi import FastAPI
from .internals.modules.auth.routes import router as authRouter

app = FastAPI()

app.include_router(router=authRouter)

@app.get("/")
def read_root():
    return {"Hello": "World"}
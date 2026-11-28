from fastapi import APIRouter

router = APIRouter(
    prefix="/auth/google",
    tags=["auth"]
)

@router.get("/google/login")
def login():
    pass

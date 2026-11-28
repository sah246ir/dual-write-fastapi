from fastapi import APIRouter, status

router = APIRouter(
    prefix="/webhooks",
    tags=["webhooks"]
)


@router.post("/google-calendar", status_code=status.HTTP_204_NO_CONTENT)
async def google_webhook():
    pass

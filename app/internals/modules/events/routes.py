import uuid

from fastapi import APIRouter, Depends, Query, status

from app.internals.database import SessionDep
from app.internals.middlewares.api_auth import require_auth
from app.internals.middlewares.google_auth import GoogleCalendarDep

from . import service
from .schema import EventCreate, EventResponse, EventUpdate

router = APIRouter(
    prefix="/events",
    tags=["events"],
    dependencies=[Depends(require_auth)],
)

webhook_router = APIRouter(
    prefix="/events",
    tags=["events"]
)


@webhook_router.post("/webhook", status_code=status.HTTP_204_NO_CONTENT)
async def google_webhook():
    pass


@router.post("", response_model=EventResponse, status_code=status.HTTP_201_CREATED)
async def create_event(data: EventCreate, session: SessionDep, calendar: GoogleCalendarDep):
    return await service.create_event(session, calendar, data)


@router.get("", response_model=list[EventResponse])
async def list_events(
    session: SessionDep,
    limit: int = Query(default=50, ge=1, le=250),
    offset: int = Query(default=0, ge=0),
):
    return await service.list_events(session, limit, offset)


@router.get("/{event_id}", response_model=EventResponse)
async def get_event(event_id: uuid.UUID, session: SessionDep):
    return await service.get_event(session, event_id)


@router.patch("/{event_id}", response_model=EventResponse)
async def update_event(
    event_id: uuid.UUID, data: EventUpdate, session: SessionDep, calendar: GoogleCalendarDep
):
    return await service.update_event(session, calendar, event_id, data)


@router.delete("/{event_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_event(event_id: uuid.UUID, session: SessionDep, calendar: GoogleCalendarDep):
    await service.delete_event(session, calendar, event_id)

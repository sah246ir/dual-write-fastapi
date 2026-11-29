import uuid

from fastapi import APIRouter, Depends, Query, status

from app.internals.database import SessionDep
from app.internals.middlewares.api_auth import CurrentAccountDep, require_auth

from . import service
from .schema import EventCreate, EventResponse, EventUpdate

router = APIRouter(
    prefix="/events",
    tags=["events"],
    dependencies=[Depends(require_auth)],
)


@router.post("", response_model=EventResponse, status_code=status.HTTP_201_CREATED)
async def create_event(data: EventCreate, session: SessionDep, account: CurrentAccountDep):
    """Create a single or recurring event; it is pushed to Google in the background."""
    return await service.create_event(session, account, data)


@router.get("", response_model=list[EventResponse])
async def list_events(
    session: SessionDep,
    limit: int = Query(default=50, ge=1, le=250),
    offset: int = Query(default=0, ge=0),
):
    """List events that are not deleted, ordered by start time."""
    return await service.list_events(session, limit, offset)


@router.get("/{event_id}", response_model=EventResponse)
async def get_event(event_id: uuid.UUID, session: SessionDep):
    """Get one event by its local ID."""
    return await service.get_event(session, event_id)


@router.patch("/{event_id}", response_model=EventResponse)
async def update_event(event_id: uuid.UUID, data: EventUpdate, session: SessionDep):
    """Update only the fields sent; the change is pushed to Google in the background."""
    return await service.update_event(session, event_id, data)


@router.delete("/{event_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_event(event_id: uuid.UUID, session: SessionDep):
    """Soft-delete an event; the deletion is pushed to Google in the background."""
    await service.delete_event(session, event_id)

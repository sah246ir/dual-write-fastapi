import datetime as dt

from pydantic import BaseModel, ConfigDict
from pydantic.alias_generators import to_camel


class GoogleModel(BaseModel):
    model_config = ConfigDict(
        alias_generator=to_camel,
        validate_by_name=True,
        validate_by_alias=True,
    )


class GoogleEventDateTime(GoogleModel):
    date_time: dt.datetime | None = None
    date: dt.date | None = None
    time_zone: str | None = None


class GoogleEventCreate(GoogleModel):
    id: str | None = None
    summary: str
    description: str | None = None
    location: str | None = None
    start: GoogleEventDateTime
    end: GoogleEventDateTime
    recurrence: list[str] | None = None


class GoogleEventUpdate(GoogleModel):
    summary: str | None = None
    description: str | None = None
    location: str | None = None
    start: GoogleEventDateTime | None = None
    end: GoogleEventDateTime | None = None
    recurrence: list[str] | None = None


class GoogleEvent(GoogleModel):
    id: str
    status: str | None = None
    etag: str | None = None
    summary: str | None = None
    description: str | None = None
    location: str | None = None
    start: GoogleEventDateTime | None = None
    end: GoogleEventDateTime | None = None
    recurrence: list[str] | None = None
    recurring_event_id: str | None = None
    original_start_time: GoogleEventDateTime | None = None
    updated: dt.datetime | None = None
    html_link: str | None = None


class GoogleEventList(GoogleModel):
    items: list[GoogleEvent] = []
    time_zone: str | None = None
    next_page_token: str | None = None
    next_sync_token: str | None = None


class GoogleWatchChannel(GoogleModel):
    id: str
    resource_id: str
    resource_uri: str | None = None
    expiration: int | None = None

import uuid
from datetime import date, datetime
from enum import StrEnum
from typing import Self
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.internals.models import SyncStatus


class Frequency(StrEnum):
    daily = "daily"
    weekly = "weekly"
    monthly = "monthly"
    yearly = "yearly"


class Recurrence(BaseModel):
    frequency: Frequency
    interval: int = Field(default=1, ge=1)
    until: date | None = None
    count: int | None = Field(default=None, ge=1)

    @model_validator(mode="after")
    def check_end(self) -> Self:
        """Allow only one way to end a series: `until` or `count`."""
        if self.until and self.count:
            raise ValueError("Set either `until` or `count`, not both")
        return self


def validate_timezone(value: str) -> str:
    """Reject time zone names that are not in the IANA database."""
    try:
        ZoneInfo(value)
    except (ZoneInfoNotFoundError, ValueError):
        raise ValueError(f"Unknown time zone: {value}")
    return value


class EventCreate(BaseModel):
    title: str = Field(min_length=1, max_length=1024)
    description: str | None = None
    start_time: datetime
    end_time: datetime
    timezone: str
    location: str | None = None
    recurrence: Recurrence | None = None

    _check_timezone = field_validator("timezone")(validate_timezone)

    @model_validator(mode="after")
    def localize_and_check_times(self) -> Self:
        """Treat naive times as the event's time zone and require end after start."""
        tz = ZoneInfo(self.timezone)
        if self.start_time.tzinfo is None:
            self.start_time = self.start_time.replace(tzinfo=tz)
        if self.end_time.tzinfo is None:
            self.end_time = self.end_time.replace(tzinfo=tz)
        if self.end_time <= self.start_time:
            raise ValueError("`end_time` must be after `start_time`")
        return self


class EventUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=1024)
    description: str | None = None
    start_time: datetime | None = None
    end_time: datetime | None = None
    timezone: str | None = None
    location: str | None = None
    recurrence: Recurrence | None = None

    @field_validator("timezone")
    @classmethod
    def check_timezone(cls, value: str | None) -> str | None:
        """Validate the time zone only when one is sent."""
        return value if value is None else validate_timezone(value)

    @model_validator(mode="after")
    def check_required_not_null(self) -> Self:
        """Required fields may be omitted but not set to null."""
        for field in ("title", "start_time", "end_time", "timezone"):
            if field in self.model_fields_set and getattr(self, field) is None:
                raise ValueError(f"`{field}` cannot be null")
        return self


class EventResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    google_event_id: str | None
    sync_status: SyncStatus
    title: str
    description: str | None
    start_time: datetime
    end_time: datetime
    timezone: str
    location: str | None
    recurrence: Recurrence | None
    created_at: datetime
    updated_at: datetime

    @model_validator(mode="before")
    @classmethod
    def parse_recurrence(cls, data):
        """Turn the stored RRULE strings back into a Recurrence object."""
        from .utils import from_rrule

        if hasattr(data, "recurrence"):
            data = {name: getattr(data, name) for name in cls.model_fields}
            data["recurrence"] = from_rrule(data["recurrence"], data["timezone"])
        return data

    @model_validator(mode="after")
    def to_event_timezone(self) -> Self:
        """Return times in the event's own time zone."""
        tz = ZoneInfo(self.timezone)
        self.start_time = self.start_time.astimezone(tz)
        self.end_time = self.end_time.astimezone(tz)
        return self

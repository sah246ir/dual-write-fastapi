from datetime import UTC, date, datetime, time
from enum import StrEnum
from typing import Self
from zoneinfo import ZoneInfo

from pydantic import BaseModel, Field, model_validator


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
        if self.until and self.count:
            raise ValueError("Set either `until` or `count`, not both")
        return self


def to_rrule(recurrence: Recurrence, timezone: str) -> list[str]:
    parts = [f"FREQ={recurrence.frequency.upper()}", f"INTERVAL={recurrence.interval}"]
    if recurrence.count:
        parts.append(f"COUNT={recurrence.count}")
    if recurrence.until:
        end_of_day = datetime.combine(recurrence.until, time(23, 59, 59), ZoneInfo(timezone))
        parts.append(f"UNTIL={end_of_day.astimezone(UTC):%Y%m%dT%H%M%SZ}")
    return ["RRULE:" + ";".join(parts)]


def from_rrule(rules: list[str] | None, timezone: str) -> Recurrence | None:
    rrule = next((r for r in rules or [] if r.startswith("RRULE:")), None)
    if rrule is None:
        return None

    params = dict(part.split("=", 1) for part in rrule.removeprefix("RRULE:").split(";"))
    try:
        frequency = Frequency(params["FREQ"].lower())
    except (KeyError, ValueError):
        return None

    until = None
    if "UNTIL" in params:
        value = params["UNTIL"]
        if "T" in value:
            until = datetime.strptime(value, "%Y%m%dT%H%M%SZ").replace(tzinfo=UTC)
            until = until.astimezone(ZoneInfo(timezone)).date()
        else:
            until = datetime.strptime(value, "%Y%m%d").date()

    return Recurrence(
        frequency=frequency,
        interval=int(params.get("INTERVAL", 1)),
        count=int(params["COUNT"]) if "COUNT" in params else None,
        until=until,
    )

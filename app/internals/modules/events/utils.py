from datetime import UTC, datetime, time
from zoneinfo import ZoneInfo

from .schema import Frequency, Recurrence


def to_rrule(recurrence: Recurrence, timezone: str) -> list[str]:
    """Convert a Recurrence into Google's RRULE format."""
    parts = [f"FREQ={recurrence.frequency.upper()}", f"INTERVAL={recurrence.interval}"]
    if recurrence.count:
        parts.append(f"COUNT={recurrence.count}")
    if recurrence.until:
        end_of_day = datetime.combine(recurrence.until, time(23, 59, 59), ZoneInfo(timezone))
        parts.append(f"UNTIL={end_of_day.astimezone(UTC):%Y%m%dT%H%M%SZ}")
    return ["RRULE:" + ";".join(parts)]


def from_rrule(rules: list[str] | None, timezone: str) -> Recurrence | None:
    """Parse a Google RRULE into a Recurrence; returns None for unsupported rules."""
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

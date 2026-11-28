import httpx

from .schema import (
    GoogleEvent,
    GoogleEventCreate,
    GoogleEventList,
    GoogleEventUpdate,
    GoogleWatchChannel,
)

GOOGLE_CALENDAR_URL = "https://www.googleapis.com/calendar/v3"


class GoogleCalendarService:
    def __init__(self, access_token: str, calendar_id: str = "primary", timeout: float = 10.0):
        self.calendar_id = calendar_id
        self.headers = {"Authorization": f"Bearer {access_token}"}
        self.timeout = timeout

    @property
    def events_url(self) -> str:
        return f"{GOOGLE_CALENDAR_URL}/calendars/{self.calendar_id}/events"

    async def create_event(self, event: GoogleEventCreate) -> GoogleEvent:
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            response = await client.post(
                self.events_url,
                headers=self.headers,
                json=event.model_dump(mode="json", by_alias=True, exclude_none=True),
            )
        response.raise_for_status()
        return GoogleEvent.model_validate(response.json())

    async def get_event(self, event_id: str) -> GoogleEvent:
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            response = await client.get(f"{self.events_url}/{event_id}", headers=self.headers)
        response.raise_for_status()
        return GoogleEvent.model_validate(response.json())

    async def list_events(
        self, sync_token: str | None = None, page_token: str | None = None
    ) -> GoogleEventList:
        params = {"showDeleted": "true", "maxResults": "250"}
        if sync_token:
            params["syncToken"] = sync_token
        if page_token:
            params["pageToken"] = page_token

        async with httpx.AsyncClient(timeout=self.timeout) as client:
            response = await client.get(self.events_url, headers=self.headers, params=params)
        response.raise_for_status()
        return GoogleEventList.model_validate(response.json())

    async def update_event(self, event_id: str, event: GoogleEventUpdate) -> GoogleEvent:
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            response = await client.patch(
                f"{self.events_url}/{event_id}",
                headers=self.headers,
                json=event.model_dump(mode="json", by_alias=True, exclude_unset=True),
            )
        response.raise_for_status()
        return GoogleEvent.model_validate(response.json())

    async def delete_event(self, event_id: str) -> None:
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            response = await client.delete(f"{self.events_url}/{event_id}", headers=self.headers)
        response.raise_for_status()

    async def watch_events(
        self, channel_id: str, webhook_url: str, token: str | None = None
    ) -> GoogleWatchChannel:
        body = {"id": channel_id, "type": "web_hook", "address": webhook_url}
        if token:
            body["token"] = token

        async with httpx.AsyncClient(timeout=self.timeout) as client:
            response = await client.post(f"{self.events_url}/watch", headers=self.headers, json=body)
        response.raise_for_status()
        return GoogleWatchChannel.model_validate(response.json())

    async def stop_channel(self, channel_id: str, resource_id: str) -> None:
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            response = await client.post(
                f"{GOOGLE_CALENDAR_URL}/channels/stop",
                headers=self.headers,
                json={"id": channel_id, "resourceId": resource_id},
            )
        response.raise_for_status()

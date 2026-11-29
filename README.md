# Google Calendar Two-Way Sync

A FastAPI backend that keeps events in PostgreSQL and Google Calendar in sync, in both directions.

- Events created, updated or deleted through the REST API are written to Postgres and pushed to Google Calendar.
- Events created, updated or deleted directly in Google Calendar are pulled into Postgres automatically, through push notifications (webhook) with a polling fallback.
- Recurring events are stored and sent as real recurring series (RRULE), not as separate events.

**Stack:** Python 3.12, FastAPI, PostgreSQL, SQLAlchemy 2 (async, asyncpg), Alembic, Pydantic v2, APScheduler, httpx, Google Calendar API v3, OAuth 2.0.

---

## 1. Setup

### Prerequisites

- Docker and Docker Compose
- A Google account and a Google Cloud project
- [cloudflared](https://developers.cloudflare.com/cloudflare-one/connections/connect-networks/downloads/) (gives Google a public HTTPS URL for change notifications)

### Run with Docker Compose

Runs the app and its own PostgreSQL. Only Docker is needed, not Python or Postgres.

```bash
git clone https://github.com/sah246ir/dual-write-fastapi.git && cd dual-write-fastapi
cp .env.example .env                              # fill in the Google values (see below)
cloudflared tunnel --url http://localhost:8000    # in a second terminal; copy the https URL into GOOGLE_CALENDAR_WEBHOOK
docker compose up --build
```

On startup the app:

1. applies all Alembic migrations (`alembic upgrade head`), so an empty database gets the full schema with no manual steps
2. starts the background jobs (push to Google, pull from Google, watch-channel renewal)

Swagger UI: <http://localhost:8000/docs>

- Compose overrides `DATABASE_URL` so the app connects to the `db` container. The value in `.env` is only used when running without Docker.
- The data is kept in the `pgdata` volume across restarts. `docker compose down -v` also deletes it.

### Run without Docker

Needs Python 3.12, [uv](https://docs.astral.sh/uv/) and PostgreSQL 14 or newer.

```bash
uv sync                                  # creates .venv and installs dependencies
createdb aesora                          # or create the database any other way
uv run uvicorn app.main:app --port 8000
```

### Environment variables

| Variable | Required | Description |
|---|---|---|
| `DATABASE_URL` | yes | `postgresql+asyncpg://user:password@host:port/db` |
| `GOOGLE_CLIENT_ID` | yes | OAuth client ID |
| `GOOGLE_CLIENT_SECRET` | yes | OAuth client secret. Also used to sign webhook channel tokens. |
| `GOOGLE_REDIRECT` | yes | Must match the redirect URI in Google Cloud, e.g. `http://localhost:8000/auth/google/callback` |
| `GOOGLE_CALENDAR_WEBHOOK` | yes | Public HTTPS URL of the webhook, e.g. `https://<random>.trycloudflare.com/webhooks/google-calendar` |
| `SYNC_INTERVAL_MINUTES` | no (3) | Fallback poll interval for Google → DB |
| `PUSH_INTERVAL_SECONDS` | no (15) | How often queued API changes are pushed to Google |
| `DEBUG` | no (false) | `true` enables DEBUG logs |

All secrets are read from the environment (or `.env`, which is git-ignored). [.env.example](.env.example) has no real credentials.

---

## 2. Google OAuth setup

1. Open [Google Cloud Console](https://console.cloud.google.com/) and create (or select) a project.
2. **APIs & Services → Library**: enable **Google Calendar API**.
3. **APIs & Services → OAuth consent screen**:
   - User type: External (Testing is fine).
   - Scopes: `.../auth/calendar.events` and `email`.
   - Under **Test users**, add the Google account(s) you will sign in with. Other accounts cannot sign in while the app is in Testing mode, so to test with my OAuth client, send me your email and I will add it in my Google Cloud Console.
4. **APIs & Services → Credentials → Create credentials → OAuth client ID**:
   - Application type: **Web application**.
   - Authorized redirect URI: `http://localhost:8000/auth/google/callback` (same value as `GOOGLE_REDIRECT`).
   - Copy the client ID and secret into `.env`.
5. Start the Cloudflare tunnel (`cloudflared tunnel --url http://localhost:8000`) and set `GOOGLE_CALENDAR_WEBHOOK=https://<random>.trycloudflare.com/webhooks/google-calendar`.
   Google only delivers notifications to HTTPS URLs. The tunnel URL changes each time cloudflared restarts: when that happens, update `.env`, run `docker compose up -d` and sign in again. Signing in opens a new watch channel on the new URL. Until then, the 3-minute poll still picks up Google changes.

### Signing in

1. Open <http://localhost:8000/auth/google/login> in a browser and grant access. On the "Google hasn't verified this app" screen, choose **Continue**.
2. The callback:
   - stores the OAuth tokens
   - subscribes to change notifications for your primary calendar. Google confirms the new channel with a `sync` notification, which runs the first sync and imports the calendar's existing events within seconds.
   - returns an **API token**:

   ```json
   { "access_token": "...", "token_type": "bearer", "email": "you@gmail.com" }
   ```
3. Send that token on every `/events` request as `Authorization: Bearer <access_token>`. In Swagger, use the **Authorize** button.

Google access tokens are refreshed automatically shortly before they expire. If the refresh token has been revoked:
- endpoints that call Google directly (such as subscribe) return `401 google_auth_expired`
- the background jobs skip that account until the user signs in again

---

## 3. API

| Method | Endpoint | Description |
|---|---|---|
| GET | `/auth/google/login` | Start OAuth sign-in |
| GET | `/auth/google/callback` | OAuth redirect target; returns the API token |
| GET | `/auth/google/status` | Which Google account the token belongs to |
| POST | `/events` | Create a single or recurring event → `201` |
| GET | `/events?limit=50&offset=0` | List events, by start time (paginated) |
| GET | `/events/{id}` | Get one event |
| PATCH | `/events/{id}` | Update only the fields sent |
| DELETE | `/events/{id}` | Delete an event, or a whole recurring series → `204` |
| POST | `/webhooks/google-calendar` | Receives Google's change notifications (called by Google) |
| POST | `/webhooks/google-calendar/subscribe` | Open a watch channel manually (sign-in already does this) |

### Event body

```json
{
  "title": "Team sync",
  "description": "Weekly planning",
  "start_time": "2026-12-01T10:00:00",
  "end_time": "2026-12-01T10:30:00",
  "timezone": "Asia/Kolkata",
  "location": "Room 4",
  "recurrence": { "frequency": "weekly", "interval": 2, "count": 10 }
}
```

- `start_time` / `end_time`: times without an offset are read in `timezone`. `end_time` must be after `start_time`.
- `timezone`: an IANA name, such as `Europe/London`.
- `recurrence` (optional):
  - `frequency`: `daily` | `weekly` | `monthly` | `yearly`
  - `interval`: custom repeat interval, default `1` (every N days, weeks, ...)
  - `until`: recurrence end date, **or** `count`: fixed number of occurrences, not both
  - It is stored and sent to Google as an RRULE, e.g. `RRULE:FREQ=WEEKLY;INTERVAL=2;COUNT=10`, so Google shows a real series.
- **PATCH** accepts any subset of these fields. `"recurrence": null` turns a series back into a single event.

Every response includes:
- `sync_status`: `pending` until the worker has pushed the change, then `synced`, or `failed` after errors
- `google_event_id`: the mapped Google Calendar ID

### Status codes

| Code | When |
|---|---|
| `201` / `200` / `204` | Success |
| `401` | Missing or invalid API token, or Google access revoked |
| `404` | Event not found or deleted |
| `422` | Validation errors (unknown time zone, end before start, `until` and `count` together, ...) |
| `502` | Google could not be reached during sign-in |

---

## 4. Architecture

```
app/
  main.py                      app setup, logging, migrations and scheduler on startup
  internals/
    settings.py                env config (pydantic-settings)
    database.py                async engine, session dependency, naming conventions
    migrations.py              runs `alembic upgrade head` at startup
    exceptions.py              exception → HTTP response mapping
    models/                    SQLAlchemy ORM models (Event, GoogleAccount)
    middlewares/               bearer-token auth dependency
    modules/
      auth/                    OAuth sign-in, API tokens, access-token refresh
      events/                  REST routes, request/response schemas, service, RRULE helpers
      webhooks/                Google push-notification endpoint
    schedulers/
      db_to_google/            outbox worker: pushes queued API changes to Google
      google_to_db/            incremental sync: pulls Google changes into Postgres
      watch_channels/          renews Google watch channels before they expire
    services/
      google_calendar/         thin async client for Calendar API v3
      google_oauth/            OAuth token exchange, refresh, user info
alembic/                       migration environment and versioned migrations
```

Each module keeps its database models, request models (`EventCreate`, `EventUpdate`) and response models (`EventResponse`) separate. Routes only call services; services hold the business logic; schedulers run outside requests with their own sessions.

### Database schema

**`google_accounts`**: one row per connected Google user.

| Column | Notes |
|---|---|
| `id` | PK |
| `google_sub` | Google user ID, **unique** |
| `email` | indexed |
| `access_token`, `refresh_token`, `token_expires_at`, `scope` | OAuth tokens |
| `api_token_hash` | SHA-256 of the API token, **unique**. The raw token is never stored. |
| `watch_channel_id` | current push-notification channel, **unique** |
| `watch_resource_id`, `watch_expires_at` | channel details |
| `sync_token` | Google incremental-sync cursor |
| `created_at`, `updated_at` | |

**`events`**

| Column | Notes |
|---|---|
| `id` | UUID PK, the local event ID |
| `google_event_id` | **unique, indexed**. Maps the local ID to the Google ID and prevents duplicate rows during sync. |
| `google_account_id` | FK → `google_accounts.id` (`ON DELETE SET NULL`), indexed |
| `title`, `description`, `location` | |
| `start_time`, `end_time` | `timestamptz` |
| `timezone` | IANA name |
| `recurrence` | `text[]` of RRULE lines, exactly as Google stores them |
| `etag` | last version seen from Google, used for loop prevention |
| `sync_status` | enum: `pending` / `synced` / `failed` |
| `pending_operation` | enum: `create` / `update` / `delete`, or NULL when nothing is queued |
| `remaining_attempts` | push retries left, default 3 |
| `last_error` | last push error |
| `deleted_at` | soft delete |
| `created_at`, `updated_at` | |

### Migrations

- Migrations are versioned in [alembic/versions](alembic/versions) and applied automatically at startup. Existing data is kept: new columns are added as nullable or with server defaults.
- `alembic/env.py` reads `DATABASE_URL` and the models' metadata, so schema changes can be autogenerated:

```bash
uv run alembic revision --autogenerate -m "describe the change"
uv run alembic upgrade head      # or just restart the app
```

---

## 5. Synchronization

### REST API → Postgres → Google (outbox)

```
POST/PATCH/DELETE /events
   └─ one DB transaction: save the event + sync_status=pending, pending_operation=create|update|delete
   └─ respond immediately (sync_status: "pending")

db_to_google job, every PUSH_INTERVAL_SECONDS (15 s)
   └─ pick due rows → lock each with SELECT … FOR UPDATE SKIP LOCKED
   └─ pending_operation: create → events.insert, update → events.patch, delete → events.delete
   └─ success: store google_event_id + etag, sync_status=synced, clear the queue fields
   └─ failure: sync_status=failed, remaining_attempts−1, last_error saved; retried next run
```

- **Saved before Google is called:** the change is in Postgres first, so a Google outage or an app restart loses nothing. The worker picks the rows up again.
- **Idempotent creates:** the row's UUID (hex) is sent as the Google event ID. If a retried create finds the event already exists, Google returns `409` and the worker updates the event instead of creating a duplicate.
- **Retries:** `429`, `5xx`, network errors and expired auth are retried up to 3 times. Other `4xx` errors fail right away. Failed rows keep `last_error`, and editing the event queues it again.
- **Deletes:** a deleted event becomes a soft-deleted row (`deleted_at`). Deleting a recurring event deletes the whole series in Google. A `404`/`410` from Google counts as already deleted.

### Google → Postgres (push notifications + incremental sync)

```
Google Calendar change (or the initial "sync" notification when a channel opens)
   └─ Google POSTs to /webhooks/google-calendar  (channel token verified with HMAC)
   └─ background task: sync_account(), failures logged
         └─ events.list(syncToken=…, showDeleted=true) → only what changed since last time
         └─ for each change: create / update / soft-delete / skip
         └─ store the new syncToken

google_to_db job, every SYNC_INTERVAL_MINUTES (3 min): the same sync_account() for every account
watch_channels job, hourly: renews channels that expire within 24 h
```

- **Webhook signals, sync fetches:** Google's notification does not include the changed data. It only triggers the incremental sync, which fetches the changes using the stored `syncToken`.
- **Polling fallback:** covers missed notifications, a tunnel URL that changed, or downtime. If the sync token has expired (`410`), a full sync runs.
- **No duplicates:** `google_event_id` is unique and every change is looked up by it, so processing the same changes twice gives the same result.
- **No sync loops:**
  - Changes Google echoes back carry the `etag` already stored on the row, so they are skipped.
  - Rows with a queued local change (`pending_operation` set) are not overwritten by Google's older version.
- **Recurring series:** the series' master event carries the RRULE and is synced like any other event. Changing or deleting the whole series in Google updates or soft-deletes the row. "This and following events" in Google shortens the original series and creates a new one; both are synced.

### Expected sync delay

| Direction | Typical delay |
|---|---|
| API → Postgres | immediate (same request) |
| API → Google Calendar | up to `PUSH_INTERVAL_SECONDS` (15 s) |
| Google Calendar → Postgres, with the webhook | a few seconds (Google's notification delay plus one API call) |
| Google Calendar → Postgres, polling only | up to `SYNC_INTERVAL_MINUTES` (3 min) |

### Error handling and logging

- Google API failures never fail the user's request. The change stays queued and is retried, and its state is visible through `sync_status`.
- Each job, and the sync started by the webhook, handles errors per account or per event, so one bad row or one revoked account does not stop the others. A failed webhook sync is logged and the next notification or poll retries it.
- Logs go to stdout in the format `time level logger: message`. They cover queued changes, pushes, syncs, retries, permanent failures and channel renewals.

---

## 6. Background jobs and an external queue

Right now, the push to Google and the scheduled syncs run with APScheduler, and webhook-triggered syncs run as FastAPI background tasks, all inside the API process. This was kept simple on purpose for the assignment.

In production, an external queue with workers and retry backoff (e.g. Celery with Redis, RabbitMQ or SQS) would make more sense, and the sync would be architected around it: each create, update or delete enqueues a job, each webhook enqueues a sync job, and failed jobs are retried with exponential backoff instead of a fixed 15 s interval.

---

## 7. Bonus features included

- Retry mechanism for failed synchronization (outbox with attempts and error tracking)
- Multiple Google accounts: each event is pushed to the calendar of the account that created it
- Pagination on `GET /events`
- Docker and Docker Compose setup
- Conflict handling: local changes not yet pushed take priority over incoming Google changes

---

## 8. Test results

All acceptance scenarios from the assignment were tested by hand, with Docker Compose, a real Google Calendar and the webhook through a Cloudflare tunnel.

| Scenario | Result |
|---|---|
| Create an event through the API | Pass, in Google within about 15 s |
| Create a recurring event | Pass, shown as a real series in Google (e.g. "Daily, 5 times") |
| Update an event through the API | Pass |
| Delete an event through the API | Pass, for single events and whole series |
| Create an event in Google Calendar | Pass, in Postgres within about 7 s |
| Update an event in Google Calendar | Pass, within about 3 s |
| Delete an event in Google Calendar | Pass, within about 5 s |
| Modify a recurring series | Pass, in both directions |
| Process the same sync data multiple times | Pass, no duplicate records |
| Google Calendar API failure | Pass, the API keeps working and the push is retried |
| Start with an empty database | Pass, the schema is created by migrations |
| Modify an ORM model | Pass, autogenerate detects the change |
| Apply a new migration | Pass, existing data is kept |
| Restart the application | Pass, events and sync keep working |

Two issues found during testing were fixed: a failed webhook sync is now logged instead of raising, and Google's first `sync` notification now imports a newly connected calendar right away.

---

## 9. Known limitations and assumptions

- **Primary calendar only.** Each account syncs its `primary` calendar.
- **No single-occurrence edits:** individual occurrences of a series (bonus feature) are not supported. Changes to a single occurrence made in Google (instances with a `recurringEventId`) are ignored, and the API edits or deletes whole series only.
- **Limited recurrence fields:** the API supports `FREQ`, `INTERVAL`, `COUNT` and `UNTIL`. Rules created in Google with extra parts (e.g. `BYDAY=MO,WE`) are stored and kept unchanged, but the API response only shows those four fields.
- **All-day events from Google** are stored as midnight-to-midnight in the event's time zone. Editing one through the API turns it into a timed event.
- **Eventually consistent writes:** the API returns before Google confirms. Google-side validation errors show up later as `sync_status: failed` with `last_error`, not in the API response.
- **Fixed-interval retries:** 3 attempts at the push interval, with no exponential backoff, so a Google outage longer than about 45 s exhausts them. Editing the event queues it again.
- **Stuck permanent failures:** a row whose push failed permanently keeps its `pending_operation`, so later Google changes to it are skipped until it is edited through the API again.
- **Event endpoints are not filtered by account:** every authenticated account can see and edit all events. Pushes still go to the calendar of the account that created the event.
- **Watch channels need a public HTTPS URL.** The Cloudflare tunnel URL changes on every restart (see setup). Polling covers the gap.
- **Single process:** the scheduler runs inside the API process. Row locks (`SKIP LOCKED`) make concurrent workers safe, but with several replicas each one would run every job.
- **No automated tests** yet. The acceptance scenarios were tested by hand (see [Test results](#8-test-results)).

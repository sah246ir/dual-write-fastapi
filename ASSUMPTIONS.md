# Assumptions and Design Decisions

## Writing events to Google Calendar

When an event is created, updated or deleted through the REST API, the change has to reach both Postgres and Google Calendar. Two systems cannot be updated atomically, so one of them has to go first. The design question is what happens when the second write fails. Three approaches were tried.

### Approach 1: database first, then push to Google in the request

1. Save the change in Postgres with `sync_status = pending` and commit.
2. Call Google Calendar in the same request.
3. Mark the row `synced`, or `failed` if Google returned an error.

**Strength:** the change is never lost. It is stored in Postgres before Google is called.

**Problem:** nothing ever retried `failed` rows. During a Google outage the two systems drifted apart permanently.

### Approach 2: Google first, then the database

1. Call Google Calendar outside any open database transaction.
2. Only if Google succeeds, write the result to Postgres.

**Strength:** if the database write fails, the inbound sync (webhook or poller) imports the change from Google, so Postgres catches up.

**Problem:** if Google is down, slow or rate limiting, the request fails and nothing is saved. The client is told, but the user's change is dropped unless the client retries. A retried create after a database failure also duplicates the event in Google.

### Approach 3 (implemented): outbox, with Postgres as the queue

The route stores the change durably, and a background worker delivers it to Google with retries.

**Write path (routes):**

1. `POST`, `PATCH` and `DELETE /events` save the event in **one commit**, with:
   - `sync_status = pending`
   - `pending_operation` = `create`, `update` or `delete`
   - `remaining_attempts` reset to its database default, 3
2. The API responds immediately with `sync_status: pending`. The routes never call Google.

**Worker (`process_pending_events`):**

- **Schedule:** runs every `PUSH_INTERVAL_SECONDS` (default 15) and at startup, with one instance at a time.
- **Picking rows:** selects rows with a `pending_operation` that are `pending`, or `failed` with `remaining_attempts > 0`, and locks each one with `SELECT ... FOR UPDATE SKIP LOCKED`, so several workers never push the same row.
- **Choosing the operation:** decided from the row's **current** state, not from what was queued. If an update or delete happens while a push is in flight, the next run still sends the right thing.
  - `deleted_at` set → delete in Google (404/410 counts as success)
  - never pushed (no `etag`) → create
  - otherwise → update
- **On success:** `synced`. `google_event_id` and `etag` stored, and the queue fields cleared.
- **On a temporary failure** (5xx, 429, network error, expired Google access): `failed`, `remaining_attempts - 1` and `last_error` stored. The row is retried on the next run, every `PUSH_INTERVAL_SECONDS`, until it succeeds or runs out of attempts.
- **On a permanent failure** (any other 4xx, or no attempts left): `failed` with `remaining_attempts = 0`, so it stops retrying. Editing the event through the API queues it again.
- **On restart nothing is lost.** The rows are still in Postgres and the job picks them up.

**Safety details:**

- **Idempotent creates:** the row's UUID in hex form is sent to Google as the event ID (`events.insert` accepts a client-supplied ID). A retried create gets 409 instead of a duplicate, and the worker falls back to an update.
- **Webhook race on create:** `google_event_id` is stored when the row is created, before the push. When Google echoes our create back through the webhook, sync finds the existing row instead of inserting a second one.
- **Inbound sync does not overwrite pending local changes:** rows with a `pending_operation` are skipped, so a user's edit is not replaced by Google's older version before it has been pushed.
- **Loop prevention:** changes Google echoes back carry the stored `etag` and are skipped.
- **Account per event:** each event stores `google_account_id`, so the worker knows whose calendar to write to without a request context.

**Trade-off:** writes are eventually consistent. The API returns before Google has confirmed, so Google-side validation errors appear later as `sync_status: failed` with a `last_error`, rather than in the API response.

### What would change in production

Postgres works well as a queue at this scale. Retries here run at a fixed interval, so a Google outage longer than about 3 × `PUSH_INTERVAL_SECONDS` exhausts the attempts; a production setup would add exponential backoff with jitter (a `next_retry_at` per row, or the broker's own retry delay). With higher volume, or several services consuming changes, the outbox rows would be published to a message broker (SQS, RabbitMQ, Kafka, or Celery/Redis), and consumers would handle delivery, backoff and dead-lettering. Failed rows would also feed an alert or dashboard instead of only being recorded in the table.

**Not handled here:**

- **Ordering across events:** each event's state is pushed as a whole, so per-event ordering is safe. No ordering is guaranteed across different events.
- **Permanently failed rows** are only visible through `sync_status` and `last_error`. There is no admin view or alert.

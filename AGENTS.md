# AGENTS.md

Guidance for AI coding agents working in this repository. For setup, the API and how the sync works, see [README.md](README.md).

## Project structure

```
app/
  main.py                 app setup: logging, migrations and scheduler on startup, routers
  internals/
    settings.py           config from env / .env (pydantic-settings)
    database.py           async engine, SessionDep, constraint naming conventions
    exceptions.py         maps domain exceptions to HTTP responses
    models/               SQLAlchemy ORM models
    middlewares/          bearer-token auth dependency (CurrentAccountDep)
    modules/<feature>/    auth, events, webhooks
    services/<client>/    thin async clients for Google Calendar and Google OAuth
    schedulers/<job>/     background jobs: db_to_google, google_to_db, watch_channels
alembic/versions/         versioned migrations, applied on startup
```

## How the code is written

- **Modules** (`modules/<feature>/`) follow the same layout, using only the files they need:
  - `routes.py`: thin endpoints; the logic lives in services
  - `schema.py`: Pydantic request and response models, kept separate from the ORM models
  - `service.py`: business logic, takes an `AsyncSession`
  - `exceptions.py`: plain domain exceptions, mapped to HTTP codes in `internals/exceptions.py`
  - `utils.py`: small pure helpers
- **Schedulers** (`schedulers/<job>/`): `__init__.py` registers the job, `main.py` loops over accounts or events, and `operations.py` handles one item with its own `SessionLocal()` session. Errors are caught and logged per item, so one failure does not stop the rest.
- **Services** wrap one external API each, using `httpx` and Pydantic schemas for the payloads.
- Everything is async. Request handlers get a session through `SessionDep`.
- Type hints everywhere, one-line docstrings on functions, and `logger = logging.getLogger(__name__)` for logging.
- Configuration and secrets come from environment variables through `settings.py`. Never hardcode them or commit `.env`.

## Rules for the sync

These keep the two-way sync correct. Do not break them without a good reason.

- Routes never call Google. They save the change with `sync_status=pending` and a `pending_operation`, and the `db_to_google` worker pushes it.
- On create, the event's UUID (hex) is used as the Google event ID, so a retried create gets `409` instead of a duplicate.
- `google_event_id` is unique, and the inbound sync looks events up by it, so the same data can be processed twice safely.
- The inbound sync skips rows with a queued local change and rows whose `etag` already matches. This prevents sync loops.
- Deletes are soft (`deleted_at`).
- The webhook verifies the HMAC channel token, then runs `sync_account_safely` in the background for every notification, including Google's first `sync` notification.

## Making changes

- **Schema changes:** edit the model, run `uv run alembic revision --autogenerate -m "..."`, review the generated file and commit it. Add new columns as nullable or with a server default, so existing data is kept.
- **Checking a change:** there are no automated tests yet. Run `docker compose up --build`, try the change through Swagger at `/docs`, and repeat the relevant acceptance scenarios from the README's test results.
- **Background jobs** use APScheduler and FastAPI background tasks on purpose (see the README). Do not add a queue or other new infrastructure without discussing it first.
- **Docs:** update the README when behavior changes, and keep it short and plain.
- **Commits:** one focused change per commit, with a short imperative subject.

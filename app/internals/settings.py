from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    database_url: str
    google_client_id: str
    google_client_secret: str
    google_redirect: str
    google_calendar_webhook: str
    sync_interval_minutes: int = 3
    push_interval_seconds: int = 15
    debug: bool = False

    # Automatically reads from the .env file
    model_config = SettingsConfigDict(env_file=".env")

settings = Settings()  # pyright: ignore[reportCallIssue]  # fields are loaded from env/.env

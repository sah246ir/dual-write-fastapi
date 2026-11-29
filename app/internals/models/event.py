import uuid
from datetime import datetime
from enum import StrEnum

from sqlalchemy import DateTime, Enum, ForeignKey, Integer, String, Text, func
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.orm import Mapped, mapped_column

from app.internals.database import Base


class SyncStatus(StrEnum):
    pending = "pending"
    synced = "synced"
    failed = "failed"


class PendingOperation(StrEnum):
    create = "create"
    update = "update"
    delete = "delete"


class Event(Base):
    __tablename__ = "events"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    google_event_id: Mapped[str | None] = mapped_column(String, unique=True, index=True)
    sync_status: Mapped[SyncStatus] = mapped_column(
        Enum(SyncStatus, name="sync_status"), default=SyncStatus.pending
    )
    google_account_id: Mapped[int | None] = mapped_column(
        ForeignKey("google_accounts.id", ondelete="SET NULL"), index=True
    )
    pending_operation: Mapped[PendingOperation | None] = mapped_column(
        Enum(PendingOperation, name="pending_operation")
    )
    remaining_attempts: Mapped[int] = mapped_column(Integer, server_default="3")
    last_error: Mapped[str | None] = mapped_column(Text)

    title: Mapped[str] = mapped_column(String)
    description: Mapped[str | None] = mapped_column(Text)
    start_time: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    end_time: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    timezone: Mapped[str] = mapped_column(String)
    location: Mapped[str | None] = mapped_column(String)
    recurrence: Mapped[list[str] | None] = mapped_column(ARRAY(String))

    etag: Mapped[str | None] = mapped_column(String)
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

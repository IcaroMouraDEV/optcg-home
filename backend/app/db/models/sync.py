"""Sync provenance audit log ORM model."""

from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import JSON, CheckConstraint, Integer, String, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, UTCDateTime, utc_now


class SyncRun(Base):
    """Completed atomic catalog or format-manifest sync audit row."""

    __tablename__ = "sync_runs"
    __table_args__ = (CheckConstraint("sync_type IN ('cards','formats')", name="valid_sync_type"),)

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    sync_type: Mapped[str] = mapped_column(String(32), nullable=False)
    source_ref: Mapped[str] = mapped_column(String(255), nullable=False)
    upstream_revision: Mapped[str | None] = mapped_column(String(128), nullable=True)
    items_upserted: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    items_deactivated: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    warnings: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    synced_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utc_now, nullable=False)

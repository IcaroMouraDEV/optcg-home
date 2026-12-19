"""Format and versioned ruleset ORM models."""

from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import JSON, ForeignKey, String, Text, UniqueConstraint, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, UTCDateTime, utc_now


class Format(Base):
    """Supported OPTCG regulation format (standard, extra)."""

    __tablename__ = "formats"

    code: Mapped[str] = mapped_column(String(32), primary_key=True)
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)

    rulesets: Mapped[list["FormatRuleset"]] = relationship(back_populates="format")


class FormatRuleset(Base):
    """Append-only immutable ruleset snapshot for a regulation format."""

    __tablename__ = "format_rulesets"
    __table_args__ = (
        UniqueConstraint("format_code", "version_label", name="uq_format_rulesets_format_version"),
        UniqueConstraint(
            "format_code", "effective_from", name="uq_format_rulesets_format_effective"
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    format_code: Mapped[str] = mapped_column(String(32), ForeignKey("formats.code"), nullable=False)
    version_label: Mapped[str] = mapped_column(String(64), nullable=False)
    effective_from: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False)
    allowed_block_icons: Mapped[list[int] | None] = mapped_column(JSON, nullable=True)
    rotation_exempt_card_ids: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    card_restrictions: Mapped[dict[str, int]] = mapped_column(JSON, default=dict, nullable=False)
    pair_bans: Mapped[list[list[str]]] = mapped_column(JSON, default=list, nullable=False)
    manifest_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utc_now, nullable=False)

    format: Mapped[Format] = relationship(back_populates="rulesets")

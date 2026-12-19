"""Catalog ORM models: Set, Card, and CardPrinting."""

from datetime import date, datetime
from uuid import UUID, uuid4

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    Date,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, UTCDateTime, utc_now


class Set(Base):
    """OPTCG card set / product line."""

    __tablename__ = "sets"

    code: Mapped[str] = mapped_column(String(32), primary_key=True)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    release_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utc_now, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        UTCDateTime(), default=utc_now, onupdate=utc_now, nullable=False
    )

    printings: Mapped[list["CardPrinting"]] = relationship(back_populates="card_set")


class Card(Base):
    """Canonical gameplay card keyed by canonical card_id (e.g., OP05-119)."""

    __tablename__ = "cards"
    __table_args__ = (
        CheckConstraint(
            "category IN ('Leader','Character','Event','Stage')",
            name="valid_category",
        ),
    )

    card_id: Mapped[str] = mapped_column(String(32), primary_key=True)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    category: Mapped[str] = mapped_column(String(32), nullable=False)
    colors: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    cost: Mapped[int | None] = mapped_column(Integer, nullable=True)
    power: Mapped[int | None] = mapped_column(Integer, nullable=True)
    counter: Mapped[int | None] = mapped_column(Integer, nullable=True)
    life: Mapped[int | None] = mapped_column(Integer, nullable=True)
    attributes: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    types: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    trigger_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    effect_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    block_icons: Mapped[list[int]] = mapped_column(JSON, default=list, nullable=False)
    max_copies_override: Mapped[int | None] = mapped_column(Integer, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utc_now, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        UTCDateTime(), default=utc_now, onupdate=utc_now, nullable=False
    )

    printings: Mapped[list["CardPrinting"]] = relationship(back_populates="card")

    @property
    def has_trigger(self) -> bool:
        """Return True when the card has non-empty trigger text."""
        return self.trigger_text is not None


class CardPrinting(Base):
    """Individual artwork/reprint printing of a canonical Card."""

    __tablename__ = "card_printings"
    __table_args__ = (Index("ix_card_printings_card_id_is_active", "card_id", "is_active"),)

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    card_id: Mapped[str] = mapped_column(String(32), ForeignKey("cards.card_id"), nullable=False)
    set_code: Mapped[str] = mapped_column(String(32), ForeignKey("sets.code"), nullable=False)
    source_printing_key: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    raw_card_id: Mapped[str] = mapped_column(String(64), nullable=False)
    pack_id: Mapped[str] = mapped_column(String(32), nullable=False)
    rarity: Mapped[str | None] = mapped_column(String(32), nullable=True)
    block_icon: Mapped[int | None] = mapped_column(Integer, nullable=True)
    image_url: Mapped[str | None] = mapped_column(String(512), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utc_now, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        UTCDateTime(), default=utc_now, onupdate=utc_now, nullable=False
    )

    card: Mapped[Card] = relationship(back_populates="printings")
    card_set: Mapped[Set] = relationship(back_populates="printings")

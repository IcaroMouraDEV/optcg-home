"""Deck, immutable DeckVersion, DeckCard, and DeckPrintingPreference ORM models."""

from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import CheckConstraint, ForeignKey, Integer, String, Text, UniqueConstraint, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, UTCDateTime, utc_now
from app.db.models.catalog import Card, CardPrinting


class Deck(Base):
    """Mutable deck container owning immutable versions and cosmetic printing preferences."""

    __tablename__ = "decks"

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    format_code: Mapped[str] = mapped_column(String(32), ForeignKey("formats.code"), nullable=False)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utc_now, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        UTCDateTime(), default=utc_now, onupdate=utc_now, nullable=False
    )

    versions: Mapped[list["DeckVersion"]] = relationship(
        back_populates="deck",
        cascade="all, delete-orphan",
        order_by="DeckVersion.version_number",
    )
    printing_preferences: Mapped[list["DeckPrintingPreference"]] = relationship(
        back_populates="deck",
        cascade="all, delete-orphan",
    )


class DeckVersion(Base):
    """Immutable mechanical snapshot of a Deck at a specific version number."""

    __tablename__ = "deck_versions"
    __table_args__ = (
        UniqueConstraint("deck_id", "version_number", name="uq_deck_versions_deck_version"),
        CheckConstraint("version_number >= 1", name="positive_version_number"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    deck_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("decks.id", ondelete="CASCADE"), nullable=False
    )
    version_number: Mapped[int] = mapped_column(Integer, nullable=False)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utc_now, nullable=False)

    deck: Mapped[Deck] = relationship(back_populates="versions")
    cards: Mapped[list["DeckCard"]] = relationship(
        back_populates="deck_version",
        cascade="all, delete-orphan",
    )


class DeckCard(Base):
    """Canonical card entry (including Leader cards) inside an immutable DeckVersion."""

    __tablename__ = "deck_cards"
    __table_args__ = (CheckConstraint("quantity > 0", name="positive_quantity"),)

    deck_version_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("deck_versions.id", ondelete="CASCADE"),
        primary_key=True,
    )
    card_id: Mapped[str] = mapped_column(String(32), ForeignKey("cards.card_id"), primary_key=True)
    quantity: Mapped[int] = mapped_column(Integer, nullable=False)

    deck_version: Mapped[DeckVersion] = relationship(back_populates="cards")
    card: Mapped[Card] = relationship()


class DeckPrintingPreference(Base):
    """Deck-scoped cosmetic artwork allocation allowing mixed printings per canonical card."""

    __tablename__ = "deck_printing_preferences"
    __table_args__ = (CheckConstraint("quantity > 0", name="positive_quantity"),)

    deck_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("decks.id", ondelete="CASCADE"),
        primary_key=True,
    )
    printing_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("card_printings.id"),
        primary_key=True,
    )
    quantity: Mapped[int] = mapped_column(Integer, nullable=False)

    deck: Mapped[Deck] = relationship(back_populates="printing_preferences")
    printing: Mapped[CardPrinting] = relationship()

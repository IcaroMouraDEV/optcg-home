"""ORM model registry ensuring all tables register on Base.metadata."""

from app.db.models.catalog import Card, CardPrinting, Set
from app.db.models.deck import Deck, DeckCard, DeckPrintingPreference, DeckVersion
from app.db.models.format import Format, FormatRuleset
from app.db.models.sync import SyncRun

__all__ = [
    "Card",
    "CardPrinting",
    "Deck",
    "DeckCard",
    "DeckPrintingPreference",
    "DeckVersion",
    "Format",
    "FormatRuleset",
    "Set",
    "SyncRun",
]

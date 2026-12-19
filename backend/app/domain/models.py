"""Pure-Python domain dataclasses and enums."""

from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum
from typing import Any
from uuid import UUID


class CardCategory(StrEnum):
    """Canonical OPTCG card categories."""

    LEADER = "Leader"
    CHARACTER = "Character"
    EVENT = "Event"
    STAGE = "Stage"


class ViolationTier(StrEnum):
    """Three-tier validation classification."""

    PARSE = "PARSE"
    STRUCTURAL = "STRUCTURAL"
    FORMAT = "FORMAT"


class ViolationCode(StrEnum):
    """Machine-readable parse, structural, and format violation codes."""

    CATALOG_EMPTY = "CATALOG_EMPTY"
    INPUT_TOO_LARGE = "INPUT_TOO_LARGE"
    LINE_LIMIT_EXCEEDED = "LINE_LIMIT_EXCEEDED"
    EMPTY_DECKLIST = "EMPTY_DECKLIST"
    INVALID_SYNTAX = "INVALID_SYNTAX"
    INVALID_QUANTITY = "INVALID_QUANTITY"
    UNKNOWN_CARD_ID = "UNKNOWN_CARD_ID"
    LEADER_COUNT_INVALID = "LEADER_COUNT_INVALID"
    MAIN_DECK_SIZE_INVALID = "MAIN_DECK_SIZE_INVALID"
    COPY_LIMIT_EXCEEDED = "COPY_LIMIT_EXCEEDED"
    COLOR_MISMATCH = "COLOR_MISMATCH"
    BLOCK_ROTATED = "BLOCK_ROTATED"
    CARD_BANNED = "CARD_BANNED"
    CARD_RESTRICTED = "CARD_RESTRICTED"
    PAIR_BANNED = "PAIR_BANNED"
    FORMAT_RULESET_MISSING = "FORMAT_RULESET_MISSING"


@dataclass(frozen=True)
class ParseError:
    """Line-level or whole-input decklist parsing error."""

    line_number: int | None
    raw_line: str
    code: ViolationCode
    message: str


@dataclass(frozen=True)
class ParseResult:
    """Output of pure syntactic decklist parsing."""

    card_quantities: dict[str, int]
    card_line_numbers: dict[str, list[int]]
    card_raw_lines: dict[str, list[str]]
    errors: list[ParseError]

    @property
    def is_valid(self) -> bool:
        """Return True when zero syntactic or quantity errors occurred."""
        return len(self.errors) == 0


@dataclass(frozen=True)
class CardSnapshot:
    """Immutable in-memory representation of a canonical Card for validation."""

    card_id: str
    name: str
    category: CardCategory
    colors: tuple[str, ...]
    block_icons: tuple[int, ...] = ()
    max_copies_override: int | None = None
    is_active: bool = True


@dataclass(frozen=True)
class PrintingSnapshot:
    """Immutable in-memory representation of a CardPrinting."""

    id: UUID
    card_id: str
    set_code: str
    source_printing_key: str
    raw_card_id: str
    pack_id: str
    rarity: str | None
    block_icon: int | None
    image_url: str | None
    is_active: bool = True


@dataclass(frozen=True)
class FormatRulesetSnapshot:
    """Immutable in-memory representation of an active FormatRuleset."""

    id: UUID
    format_code: str
    version_label: str
    effective_from: datetime
    allowed_block_icons: frozenset[int] | None
    rotation_exempt_card_ids: frozenset[str] = field(default_factory=frozenset)
    card_restrictions: dict[str, int] = field(default_factory=dict)
    pair_bans: tuple[tuple[str, str], ...] = ()


@dataclass(frozen=True)
class ValidationViolation:
    """Typed deck validation finding."""

    code: ViolationCode
    tier: ViolationTier
    message: str
    card_ids: tuple[str, ...] = ()
    details: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class ValidationReport:
    """Result of Tier 2 (structural) and Tier 3 (dynamic format) validation."""

    format_code: str
    ruleset_id: UUID | None
    ruleset_version_label: str | None
    is_analysis_ready: bool
    is_legal: bool
    leader_count: int
    main_deck_count: int
    violations: tuple[ValidationViolation, ...]


@dataclass(frozen=True)
class DisplayPrintingAllocation:
    """Resolved visual printing allocation for display on a deck read."""

    printing: PrintingSnapshot | None
    quantity: int


@dataclass(frozen=True)
class DiffEntry:
    """Added or removed card quantity entry in a mechanical deck diff."""

    card_id: str
    quantity: int


@dataclass(frozen=True)
class DiffChange:
    """Changed card quantity entry in a mechanical deck diff."""

    card_id: str
    from_quantity: int
    to_quantity: int
    delta: int


@dataclass(frozen=True)
class MechanicalDiff:
    """Canonical gameplay diff between two DeckVersions."""

    from_version: int
    to_version: int
    added: tuple[DiffEntry, ...]
    removed: tuple[DiffEntry, ...]
    changed: tuple[DiffChange, ...]

"""Deck, parse preview, printing allocation, validation, diff, and error DTOs."""

from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class ParseErrorDTO(BaseModel):
    """Line-level or whole-input decklist parsing error."""

    line_number: int | None
    raw_line: str
    code: str
    message: str


class ErrorEnvelope(BaseModel):
    """Unified top-level API error envelope."""

    error_code: str
    message: str
    parse_errors: list[ParseErrorDTO] = Field(default_factory=list)
    details: dict[str, Any] = Field(default_factory=dict)


class PrintingDTO(BaseModel):
    """Individual card printing artwork and metadata."""

    id: UUID
    card_id: str
    set_code: str
    raw_card_id: str
    pack_id: str
    rarity: str | None
    block_icon: int | None
    image_url: str | None
    is_active: bool


class DisplayPrintingAllocationDTO(BaseModel):
    """Resolved visual printing allocation on deck reads."""

    printing: PrintingDTO | None
    quantity: int


class ParsedCardDTO(BaseModel):
    """Canonical parsed card entry hydrated with metadata and active printings."""

    card_id: str
    name: str
    category: str
    colors: list[str]
    cost: int | None
    power: int | None
    counter: int | None
    life: int | None
    attributes: list[str]
    types: list[str]
    trigger_text: str | None
    has_trigger: bool
    effect_text: str | None
    block_icons: list[int]
    quantity: int
    default_printing_id: UUID | None
    available_printings: list[PrintingDTO]


class DeckVersionCardDTO(ParsedCardDTO):
    """Deck card entry including projected display printings."""

    display_printings: list[DisplayPrintingAllocationDTO]


class ValidationViolationDTO(BaseModel):
    """Typed structural or format legality violation."""

    code: str
    tier: str
    message: str
    card_ids: list[str]
    details: dict[str, Any]


class ValidationReportDTO(BaseModel):
    """Dynamic three-tier validation summary."""

    format_code: str
    ruleset_id: UUID | None
    ruleset_version_label: str | None
    is_analysis_ready: bool
    is_legal: bool
    leader_count: int
    main_deck_count: int
    violations: list[ValidationViolationDTO]


class ParseDecklistRequest(BaseModel):
    """Request body for POST /api/v1/decklists/parse."""

    model_config = ConfigDict(extra="forbid")

    raw_text: str
    format_code: str = Field(min_length=1, max_length=32)


class ParseDecklistResponse(BaseModel):
    """Response body for POST /api/v1/decklists/parse."""

    catalog_empty: bool
    parse_errors: list[ParseErrorDTO]
    canonical_text: str | None
    parsed_cards: list[ParsedCardDTO]
    validation: ValidationReportDTO | None


class PrintingPreferenceInput(BaseModel):
    """Single printing allocation entry in deck save or printing update requests."""

    model_config = ConfigDict(extra="forbid")

    printing_id: UUID
    quantity: int


class CreateDeckRequest(BaseModel):
    """Request body for POST /api/v1/decks."""

    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, max_length=255)
    format_code: str = Field(min_length=1, max_length=32)
    raw_text: str
    notes: str | None = None
    printing_preferences: list[PrintingPreferenceInput] | None = None


class UpdateDeckRequest(BaseModel):
    """Request body for PATCH /api/v1/decks/{deck_id}."""

    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, max_length=255)
    format_code: str | None = Field(default=None, min_length=1, max_length=32)
    notes: str | None = None


class CreateVersionRequest(BaseModel):
    """Strictly mechanical request body for POST /api/v1/decks/{deck_id}/versions."""

    model_config = ConfigDict(extra="forbid")

    raw_text: str
    notes: str | None = None


class UpdatePrintingsRequest(BaseModel):
    """Request body for PUT /api/v1/decks/{deck_id}/printings."""

    model_config = ConfigDict(extra="forbid")

    printing_preferences: list[PrintingPreferenceInput]


class DeckVersionInfoDTO(BaseModel):
    """Metadata of an immutable DeckVersion snapshot."""

    id: UUID
    version_number: int
    notes: str | None
    created_at: datetime


class DeckSummaryDTO(BaseModel):
    """Summary entry in GET /api/v1/decks."""

    id: UUID
    name: str
    format_code: str
    leader_card_id: str | None
    latest_version_number: int
    is_analysis_ready: bool
    is_legal: bool
    updated_at: datetime


class DeckListResponse(BaseModel):
    """Paginated response for GET /api/v1/decks."""

    items: list[DeckSummaryDTO]
    total: int
    limit: int
    offset: int


class DeckDetailDTO(BaseModel):
    """Full deck response including requested version, display printings, and dynamic legality."""

    id: UUID
    name: str
    format_code: str
    notes: str | None
    created_at: datetime
    updated_at: datetime
    version: DeckVersionInfoDTO
    cards: list[DeckVersionCardDTO]
    canonical_text: str
    validation: ValidationReportDTO


class DiffEntryDTO(BaseModel):
    """Added or removed card entry in a version diff."""

    card_id: str
    quantity: int


class DiffChangeDTO(BaseModel):
    """Quantity delta entry in a version diff."""

    card_id: str
    from_quantity: int
    to_quantity: int
    delta: int


class MechanicalDiffDTO(BaseModel):
    """Response for GET /api/v1/decks/{deck_id}/diff."""

    from_version: int
    to_version: int
    added: list[DiffEntryDTO]
    removed: list[DiffEntryDTO]
    changed: list[DiffChangeDTO]

"""Deck, parsing, dynamic legality, printing preference, and version diff orchestration."""

from collections.abc import Sequence
from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from app.db.base import utc_now
from app.db.models import (
    Card,
    CardPrinting,
    Deck,
    DeckCard,
    DeckPrintingPreference,
    DeckVersion,
    Format,
    FormatRuleset,
)
from app.domain.diff import diff_deck_versions
from app.domain.models import (
    CardCategory,
    CardSnapshot,
    FormatRulesetSnapshot,
    ParseError,
    PrintingSnapshot,
    ValidationReport,
    ViolationCode,
)
from app.domain.parser import export_canonical_decklist, parse_decklist
from app.domain.printings import resolve_display_printings, select_default_printing
from app.domain.validator import validate_deck
from app.schemas.deck import (
    CreateDeckRequest,
    CreateVersionRequest,
    DeckDetailDTO,
    DeckListResponse,
    DeckSummaryDTO,
    DeckVersionCardDTO,
    DeckVersionInfoDTO,
    DiffChangeDTO,
    DiffEntryDTO,
    DisplayPrintingAllocationDTO,
    MechanicalDiffDTO,
    ParsedCardDTO,
    ParseDecklistResponse,
    ParseErrorDTO,
    PrintingDTO,
    PrintingPreferenceInput,
    UpdateDeckRequest,
    UpdatePrintingsRequest,
    ValidationReportDTO,
    ValidationViolationDTO,
)

DEFAULT_DECK_NAME = "Untitled Deck"


class AppError(Exception):
    """Structured domain/API error rendered into the unified top-level error envelope."""

    def __init__(
        self,
        *,
        status_code: int,
        error_code: str,
        message: str,
        parse_errors: list[ParseErrorDTO] | None = None,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.error_code = error_code
        self.message = message
        self.parse_errors = parse_errors or []
        self.details = details or {}


def _normalize_deck_name(name: str | None) -> str:
    if name is None:
        return DEFAULT_DECK_NAME
    stripped = name.strip()
    return stripped if stripped else DEFAULT_DECK_NAME


def _to_card_snapshot(card: Card) -> CardSnapshot:
    return CardSnapshot(
        card_id=card.card_id,
        name=card.name,
        category=CardCategory(card.category),
        colors=tuple(card.colors),
        block_icons=tuple(card.block_icons),
        max_copies_override=card.max_copies_override,
        is_active=card.is_active,
    )


def _to_printing_snapshot(printing: CardPrinting) -> PrintingSnapshot:
    return PrintingSnapshot(
        id=printing.id,
        card_id=printing.card_id,
        set_code=printing.set_code,
        source_printing_key=printing.source_printing_key,
        raw_card_id=printing.raw_card_id,
        pack_id=printing.pack_id,
        rarity=printing.rarity,
        block_icon=printing.block_icon,
        image_url=printing.image_url,
        is_active=printing.is_active,
    )


def _to_printing_dto(printing: PrintingSnapshot) -> PrintingDTO:
    return PrintingDTO(
        id=printing.id,
        card_id=printing.card_id,
        set_code=printing.set_code,
        raw_card_id=printing.raw_card_id,
        pack_id=printing.pack_id,
        rarity=printing.rarity,
        block_icon=printing.block_icon,
        image_url=printing.image_url,
        is_active=printing.is_active,
    )


def _to_ruleset_snapshot(ruleset: FormatRuleset) -> FormatRulesetSnapshot:
    return FormatRulesetSnapshot(
        id=ruleset.id,
        format_code=ruleset.format_code,
        version_label=ruleset.version_label,
        effective_from=ruleset.effective_from,
        allowed_block_icons=(
            frozenset(ruleset.allowed_block_icons)
            if ruleset.allowed_block_icons is not None
            else None
        ),
        rotation_exempt_card_ids=frozenset(ruleset.rotation_exempt_card_ids),
        card_restrictions=dict(ruleset.card_restrictions),
        pair_bans=tuple((pair[0], pair[1]) for pair in ruleset.pair_bans),
    )


def _to_validation_dto(report: ValidationReport) -> ValidationReportDTO:
    return ValidationReportDTO(
        format_code=report.format_code,
        ruleset_id=report.ruleset_id,
        ruleset_version_label=report.ruleset_version_label,
        is_analysis_ready=report.is_analysis_ready,
        is_legal=report.is_legal,
        leader_count=report.leader_count,
        main_deck_count=report.main_deck_count,
        violations=[
            ValidationViolationDTO(
                code=v.code.value,
                tier=v.tier.value,
                message=v.message,
                card_ids=list(v.card_ids),
                details=v.details,
            )
            for v in report.violations
        ],
    )


def _to_parse_error_dto(error: ParseError) -> ParseErrorDTO:
    return ParseErrorDTO(
        line_number=error.line_number,
        raw_line=error.raw_line,
        code=error.code.value,
        message=error.message,
    )


def get_active_ruleset(
    session: Session,
    format_code: str,
    as_of: datetime | None = None,
) -> FormatRuleset | None:
    """Resolve the active FormatRuleset for format_code at as_of (default now UTC)."""
    cutoff = as_of if as_of is not None else utc_now()
    stmt = (
        select(FormatRuleset)
        .where(
            FormatRuleset.format_code == format_code,
            FormatRuleset.effective_from <= cutoff,
        )
        .order_by(FormatRuleset.effective_from.desc())
        .limit(1)
    )
    return session.scalar(stmt)


def _require_format_exists(session: Session, format_code: str) -> Format:
    fmt = session.get(Format, format_code)
    if fmt is None:
        raise AppError(
            status_code=422,
            error_code="UNKNOWN_FORMAT",
            message=f"Format '{format_code}' does not exist.",
            details={"format_code": format_code},
        )
    return fmt


def _build_parsed_card_dto(
    card: Card,
    quantity: int,
    active_printings: Sequence[PrintingSnapshot],
) -> ParsedCardDTO:
    default_printing = select_default_printing(card.card_id, active_printings)
    ordered_printings = sorted(
        active_printings,
        key=lambda p: (
            0 if (default_printing is not None and p.id == default_printing.id) else 1,
            p.source_printing_key,
        ),
    )
    return ParsedCardDTO(
        card_id=card.card_id,
        name=card.name,
        category=card.category,
        colors=list(card.colors),
        cost=card.cost,
        power=card.power,
        counter=card.counter,
        life=card.life,
        attributes=list(card.attributes),
        types=list(card.types),
        trigger_text=card.trigger_text,
        has_trigger=card.has_trigger,
        effect_text=card.effect_text,
        block_icons=list(card.block_icons),
        quantity=quantity,
        default_printing_id=default_printing.id if default_printing is not None else None,
        available_printings=[_to_printing_dto(p) for p in ordered_printings],
    )


def _parse_against_catalog(
    session: Session,
    raw_text: str,
    format_code: str,
) -> tuple[
    bool,
    list[ParseErrorDTO],
    dict[str, int],
    dict[str, Card],
    str | None,
    ValidationReportDTO | None,
]:
    _require_format_exists(session, format_code)

    active_card_count = (
        session.scalar(select(func.count(Card.card_id)).where(Card.is_active.is_(True))) or 0
    )
    if active_card_count == 0:
        err = ParseErrorDTO(
            line_number=None,
            raw_line="",
            code=ViolationCode.CATALOG_EMPTY.value,
            message="Card catalog is empty. Run 'optcg-home sync-cards' first.",
        )
        return (True, [err], {}, {}, None, None)

    parsed = parse_decklist(raw_text)
    parse_errors: list[ParseErrorDTO] = [_to_parse_error_dto(e) for e in parsed.errors]

    cards_by_id: dict[str, Card] = {}
    if parsed.card_quantities:
        stmt = (
            select(Card)
            .where(
                Card.card_id.in_(parsed.card_quantities.keys()),
                Card.is_active.is_(True),
            )
            .options(selectinload(Card.printings))
        )
        cards_by_id = {card.card_id: card for card in session.scalars(stmt).all()}

        for card_id in sorted(parsed.card_quantities):
            if card_id not in cards_by_id:
                line_nums = parsed.card_line_numbers.get(card_id, [None])
                raw_lines = parsed.card_raw_lines.get(card_id, [""])
                for line_no, raw_line in zip(line_nums, raw_lines, strict=True):
                    parse_errors.append(
                        ParseErrorDTO(
                            line_number=line_no,
                            raw_line=raw_line,
                            code=ViolationCode.UNKNOWN_CARD_ID.value,
                            message=f"Card {card_id} not found in active catalog.",
                        )
                    )

    parse_errors.sort(key=lambda e: (e.line_number is None, e.line_number or 0, e.code))

    if parse_errors:
        return (False, parse_errors, parsed.card_quantities, cards_by_id, None, None)

    snapshots = {cid: _to_card_snapshot(card) for cid, card in cards_by_id.items()}
    categories = {cid: snap.category for cid, snap in snapshots.items()}
    canonical_text = export_canonical_decklist(parsed.card_quantities, categories)

    ruleset_row = get_active_ruleset(session, format_code)
    ruleset_snapshot = _to_ruleset_snapshot(ruleset_row) if ruleset_row is not None else None
    report = validate_deck(parsed.card_quantities, snapshots, format_code, ruleset_snapshot)
    return (
        False,
        [],
        parsed.card_quantities,
        cards_by_id,
        canonical_text,
        _to_validation_dto(report),
    )


def _ordered_card_ids(
    card_quantities: dict[str, int],
    cards_by_id: dict[str, Card],
) -> list[str]:
    leaders = sorted(
        cid
        for cid in card_quantities
        if cid in cards_by_id and cards_by_id[cid].category == CardCategory.LEADER.value
    )
    main = sorted(
        cid
        for cid in card_quantities
        if cid in cards_by_id and cards_by_id[cid].category != CardCategory.LEADER.value
    )
    return [*leaders, *main]


def _validate_printing_preferences(
    session: Session,
    preferences: list[PrintingPreferenceInput],
    target_quantities: dict[str, int],
) -> list[tuple[UUID, int]]:
    if not preferences:
        return []

    seen_ids: set[UUID] = set()
    for item in preferences:
        if item.quantity <= 0:
            raise AppError(
                status_code=422,
                error_code="INVALID_PRINTING_ALLOCATION",
                message=f"Printing quantity must be positive (got {item.quantity}).",
                details={"printing_id": str(item.printing_id), "quantity": item.quantity},
            )
        if item.printing_id in seen_ids:
            raise AppError(
                status_code=422,
                error_code="INVALID_PRINTING_ALLOCATION",
                message=f"Duplicate printing_id {item.printing_id} in printing_preferences.",
                details={"printing_id": str(item.printing_id)},
            )
        seen_ids.add(item.printing_id)

    stmt = select(CardPrinting).where(CardPrinting.id.in_(seen_ids))
    printings = {row.id: row for row in session.scalars(stmt).all()}

    totals_by_card: dict[str, int] = {}
    validated: list[tuple[UUID, int]] = []
    for item in preferences:
        printing = printings.get(item.printing_id)
        if printing is None or not printing.is_active:
            raise AppError(
                status_code=422,
                error_code="INVALID_PRINTING_ALLOCATION",
                message=f"Printing {item.printing_id} does not exist or is inactive.",
                details={"printing_id": str(item.printing_id)},
            )
        if printing.card_id not in target_quantities:
            raise AppError(
                status_code=422,
                error_code="INVALID_PRINTING_ALLOCATION",
                message=(
                    f"Printing {item.printing_id} belongs to {printing.card_id}, which is not "
                    f"present in the deck version."
                ),
                details={"printing_id": str(item.printing_id), "card_id": printing.card_id},
            )
        totals_by_card[printing.card_id] = totals_by_card.get(printing.card_id, 0) + item.quantity
        validated.append((item.printing_id, item.quantity))

    for card_id, allocated_sum in totals_by_card.items():
        allowed = target_quantities[card_id]
        if allocated_sum > allowed:
            raise AppError(
                status_code=422,
                error_code="INVALID_PRINTING_ALLOCATION",
                message=(
                    f"Allocated printing quantity ({allocated_sum}) for {card_id} exceeds "
                    f"deck quantity ({allowed})."
                ),
                details={"card_id": card_id, "allocated": allocated_sum, "allowed": allowed},
            )

    return validated


def _load_deck_or_404(session: Session, deck_id: UUID) -> Deck:
    stmt = (
        select(Deck)
        .where(Deck.id == deck_id)
        .options(
            selectinload(Deck.versions)
            .selectinload(DeckVersion.cards)
            .selectinload(DeckCard.card)
            .selectinload(Card.printings),
            selectinload(Deck.printing_preferences),
        )
        .execution_options(populate_existing=True)
    )
    deck = session.scalar(stmt)
    if deck is None:
        raise AppError(
            status_code=404,
            error_code="NOT_FOUND",
            message=f"Deck {deck_id} not found.",
            details={"deck_id": str(deck_id)},
        )
    return deck


def _select_version_or_404(deck: Deck, version_number: int | None) -> DeckVersion:
    if not deck.versions:
        raise AppError(
            status_code=404,
            error_code="NOT_FOUND",
            message=f"Deck {deck.id} has no versions.",
            details={"deck_id": str(deck.id)},
        )
    if version_number is None:
        return deck.versions[-1]
    for version in deck.versions:
        if version.version_number == version_number:
            return version
    raise AppError(
        status_code=404,
        error_code="NOT_FOUND",
        message=f"Version {version_number} not found for deck {deck.id}.",
        details={"deck_id": str(deck.id), "version_number": version_number},
    )


def _build_deck_detail_dto(
    session: Session,
    deck: Deck,
    version: DeckVersion,
    eval_format_code: str,
) -> DeckDetailDTO:
    card_quantities = {dc.card_id: dc.quantity for dc in version.cards}
    cards_by_id = {dc.card_id: dc.card for dc in version.cards}
    snapshots = {cid: _to_card_snapshot(card) for cid, card in cards_by_id.items()}
    categories = {cid: snap.category for cid, snap in snapshots.items()}

    all_printings_by_card: dict[str, list[PrintingSnapshot]] = {
        cid: [_to_printing_snapshot(p) for p in card.printings] for cid, card in cards_by_id.items()
    }
    pref_map = {pref.printing_id: pref.quantity for pref in deck.printing_preferences}
    display_map = resolve_display_printings(card_quantities, pref_map, all_printings_by_card)

    ruleset_row = get_active_ruleset(session, eval_format_code)
    ruleset_snapshot = _to_ruleset_snapshot(ruleset_row) if ruleset_row is not None else None
    report = validate_deck(card_quantities, snapshots, eval_format_code, ruleset_snapshot)
    canonical_text = export_canonical_decklist(card_quantities, categories)

    deck_cards_dto: list[DeckVersionCardDTO] = []
    for card_id in _ordered_card_ids(card_quantities, cards_by_id):
        card = cards_by_id[card_id]
        active_printings = [p for p in all_printings_by_card[card_id] if p.is_active]
        base_dto = _build_parsed_card_dto(card, card_quantities[card_id], active_printings)
        display_allocations = [
            DisplayPrintingAllocationDTO(
                printing=_to_printing_dto(alloc.printing) if alloc.printing is not None else None,
                quantity=alloc.quantity,
            )
            for alloc in display_map.get(card_id, [])
        ]
        deck_cards_dto.append(
            DeckVersionCardDTO(
                **base_dto.model_dump(),
                display_printings=display_allocations,
            )
        )

    return DeckDetailDTO(
        id=deck.id,
        name=deck.name,
        format_code=deck.format_code,
        notes=deck.notes,
        created_at=deck.created_at,
        updated_at=deck.updated_at,
        version=DeckVersionInfoDTO(
            id=version.id,
            version_number=version.version_number,
            notes=version.notes,
            created_at=version.created_at,
        ),
        cards=deck_cards_dto,
        canonical_text=canonical_text,
        validation=_to_validation_dto(report),
    )


def parse_and_validate_decklist(
    session: Session,
    raw_text: str,
    format_code: str,
) -> ParseDecklistResponse:
    """Stateless parse, catalog lookup, active printing hydration, and dynamic validation."""
    catalog_empty, parse_errors, card_quantities, cards_by_id, canonical_text, validation = (
        _parse_against_catalog(session, raw_text, format_code)
    )
    parsed_cards: list[ParsedCardDTO] = []
    for card_id in _ordered_card_ids(card_quantities, cards_by_id):
        card = cards_by_id[card_id]
        active_printings = [_to_printing_snapshot(p) for p in card.printings if p.is_active]
        parsed_cards.append(
            _build_parsed_card_dto(card, card_quantities[card_id], active_printings)
        )

    return ParseDecklistResponse(
        catalog_empty=catalog_empty,
        parse_errors=parse_errors,
        canonical_text=canonical_text,
        parsed_cards=parsed_cards,
        validation=validation,
    )


def create_deck(session: Session, payload: CreateDeckRequest) -> DeckDetailDTO:
    """Create a Deck, immutable v1 DeckVersion, DeckCards, and optional printing preferences."""
    catalog_empty, parse_errors, card_quantities, _, _, _ = _parse_against_catalog(
        session, payload.raw_text, payload.format_code
    )
    if catalog_empty:
        raise AppError(
            status_code=422,
            error_code="CATALOG_EMPTY",
            message="Card catalog is empty. Run 'optcg-home sync-cards' first.",
            parse_errors=parse_errors,
        )
    if parse_errors:
        raise AppError(
            status_code=422,
            error_code="PARSE_FAILED",
            message="Decklist contains syntax, quantity, or unknown card_id errors.",
            parse_errors=parse_errors,
        )

    validated_prefs = _validate_printing_preferences(
        session, payload.printing_preferences or [], card_quantities
    )

    deck = Deck(
        name=_normalize_deck_name(payload.name),
        format_code=payload.format_code,
        notes=payload.notes,
    )
    session.add(deck)
    session.flush()

    version = DeckVersion(deck_id=deck.id, version_number=1, notes=payload.notes)
    session.add(version)
    session.flush()

    for card_id, qty in sorted(card_quantities.items()):
        session.add(DeckCard(deck_version_id=version.id, card_id=card_id, quantity=qty))

    for printing_id, qty in validated_prefs:
        session.add(DeckPrintingPreference(deck_id=deck.id, printing_id=printing_id, quantity=qty))

    session.commit()
    loaded = _load_deck_or_404(session, deck.id)
    return _build_deck_detail_dto(session, loaded, loaded.versions[-1], loaded.format_code)


def list_decks(session: Session, *, limit: int = 50, offset: int = 0) -> DeckListResponse:
    """List saved decks paginated by updated_at DESC with dynamic legality summaries."""
    total = session.scalar(select(func.count(Deck.id))) or 0
    stmt = (
        select(Deck)
        .order_by(Deck.updated_at.desc())
        .limit(limit)
        .offset(offset)
        .options(
            selectinload(Deck.versions).selectinload(DeckVersion.cards).selectinload(DeckCard.card)
        )
    )
    decks = session.scalars(stmt).all()

    rulesets_cache: dict[str, FormatRulesetSnapshot | None] = {}
    items: list[DeckSummaryDTO] = []
    for deck in decks:
        if deck.format_code not in rulesets_cache:
            row = get_active_ruleset(session, deck.format_code)
            rulesets_cache[deck.format_code] = (
                _to_ruleset_snapshot(row) if row is not None else None
            )

        latest_version = deck.versions[-1]
        card_quantities = {dc.card_id: dc.quantity for dc in latest_version.cards}
        snapshots = {dc.card_id: _to_card_snapshot(dc.card) for dc in latest_version.cards}
        report = validate_deck(
            card_quantities, snapshots, deck.format_code, rulesets_cache[deck.format_code]
        )

        leader_cards = [
            dc.card_id
            for dc in latest_version.cards
            if dc.card.category == CardCategory.LEADER.value
        ]
        leader_card_id = (
            leader_cards[0] if (report.leader_count == 1 and len(leader_cards) == 1) else None
        )

        items.append(
            DeckSummaryDTO(
                id=deck.id,
                name=deck.name,
                format_code=deck.format_code,
                leader_card_id=leader_card_id,
                latest_version_number=latest_version.version_number,
                is_analysis_ready=report.is_analysis_ready,
                is_legal=report.is_legal,
                updated_at=deck.updated_at,
            )
        )

    return DeckListResponse(items=items, total=total, limit=limit, offset=offset)


def get_deck(
    session: Session,
    deck_id: UUID,
    *,
    version_number: int | None = None,
    format_code: str | None = None,
) -> DeckDetailDTO:
    """Return full deck detail for the requested (or latest) version and format."""
    deck = _load_deck_or_404(session, deck_id)
    version = _select_version_or_404(deck, version_number)
    eval_format = format_code if format_code is not None else deck.format_code
    _require_format_exists(session, eval_format)
    return _build_deck_detail_dto(session, deck, version, eval_format)


def update_deck_metadata(
    session: Session,
    deck_id: UUID,
    payload: UpdateDeckRequest,
) -> DeckDetailDTO:
    """Update mutable deck metadata (name, format_code, notes)."""
    deck = _load_deck_or_404(session, deck_id)
    fields = payload.model_fields_set

    if "format_code" in fields:
        if payload.format_code is None:
            raise AppError(
                status_code=422,
                error_code="UNKNOWN_FORMAT",
                message="format_code cannot be null.",
            )
        _require_format_exists(session, payload.format_code)
        deck.format_code = payload.format_code

    if "name" in fields:
        deck.name = _normalize_deck_name(payload.name)

    if "notes" in fields:
        deck.notes = payload.notes

    deck.updated_at = utc_now()
    session.commit()

    loaded = _load_deck_or_404(session, deck.id)
    return _build_deck_detail_dto(session, loaded, loaded.versions[-1], loaded.format_code)


def delete_deck(session: Session, deck_id: UUID) -> None:
    """Delete a deck and cascade all versions, cards, and printing preferences."""
    deck = session.get(Deck, deck_id)
    if deck is None:
        raise AppError(
            status_code=404,
            error_code="NOT_FOUND",
            message=f"Deck {deck_id} not found.",
            details={"deck_id": str(deck_id)},
        )
    session.delete(deck)
    session.commit()


def create_deck_version(
    session: Session,
    deck_id: UUID,
    payload: CreateVersionRequest,
) -> DeckDetailDTO:
    """Append a strictly mechanical immutable DeckVersion v(N+1) without mutating printings."""
    deck = _load_deck_or_404(session, deck_id)
    catalog_empty, parse_errors, card_quantities, _, _, _ = _parse_against_catalog(
        session, payload.raw_text, deck.format_code
    )
    if catalog_empty:
        raise AppError(
            status_code=422,
            error_code="CATALOG_EMPTY",
            message="Card catalog is empty. Run 'optcg-home sync-cards' first.",
            parse_errors=parse_errors,
        )
    if parse_errors:
        raise AppError(
            status_code=422,
            error_code="PARSE_FAILED",
            message="Decklist contains syntax, quantity, or unknown card_id errors.",
            parse_errors=parse_errors,
        )

    next_number = (max((v.version_number for v in deck.versions), default=0)) + 1
    version = DeckVersion(deck_id=deck.id, version_number=next_number, notes=payload.notes)
    session.add(version)
    try:
        session.flush()
    except IntegrityError as exc:
        session.rollback()
        raise AppError(
            status_code=409,
            error_code="VERSION_CONFLICT",
            message=f"Concurrent version collision on deck {deck_id} version {next_number}.",
            details={"deck_id": str(deck_id), "version_number": next_number},
        ) from exc

    for card_id, qty in sorted(card_quantities.items()):
        session.add(DeckCard(deck_version_id=version.id, card_id=card_id, quantity=qty))

    deck.updated_at = utc_now()
    session.commit()

    loaded = _load_deck_or_404(session, deck.id)
    return _build_deck_detail_dto(session, loaded, loaded.versions[-1], loaded.format_code)


def replace_printing_preferences(
    session: Session,
    deck_id: UUID,
    payload: UpdatePrintingsRequest,
) -> DeckDetailDTO:
    """Replace all cosmetic printing preferences for a deck after validating against latest vN."""
    deck = _load_deck_or_404(session, deck_id)
    latest_version = _select_version_or_404(deck, None)
    latest_quantities = {dc.card_id: dc.quantity for dc in latest_version.cards}

    validated_prefs = _validate_printing_preferences(
        session, payload.printing_preferences, latest_quantities
    )

    for existing_pref in list(deck.printing_preferences):
        session.delete(existing_pref)
    session.flush()

    for printing_id, qty in validated_prefs:
        session.add(DeckPrintingPreference(deck_id=deck.id, printing_id=printing_id, quantity=qty))

    deck.updated_at = utc_now()
    session.commit()

    loaded = _load_deck_or_404(session, deck.id)
    return _build_deck_detail_dto(session, loaded, loaded.versions[-1], loaded.format_code)


def export_deck_version(session: Session, deck_id: UUID, version_number: int) -> str:
    """Export an immutable DeckVersion as deterministic canonical OPTCGSim text."""
    deck = _load_deck_or_404(session, deck_id)
    version = _select_version_or_404(deck, version_number)
    entries = {dc.card_id: dc.quantity for dc in version.cards}
    categories = {dc.card_id: CardCategory(dc.card.category) for dc in version.cards}
    return export_canonical_decklist(entries, categories)


def diff_deck_versions_for_deck(
    session: Session,
    deck_id: UUID,
    from_version: int,
    to_version: int,
) -> MechanicalDiffDTO:
    """Compute canonical mechanical diff between two versions of the same deck."""
    deck = _load_deck_or_404(session, deck_id)
    v_from = _select_version_or_404(deck, from_version)
    v_to = _select_version_or_404(deck, to_version)

    from_cards = {dc.card_id: dc.quantity for dc in v_from.cards}
    to_cards = {dc.card_id: dc.quantity for dc in v_to.cards}
    diff = diff_deck_versions(from_version, to_version, from_cards, to_cards)

    return MechanicalDiffDTO(
        from_version=diff.from_version,
        to_version=diff.to_version,
        added=[DiffEntryDTO(card_id=e.card_id, quantity=e.quantity) for e in diff.added],
        removed=[DiffEntryDTO(card_id=e.card_id, quantity=e.quantity) for e in diff.removed],
        changed=[
            DiffChangeDTO(
                card_id=c.card_id,
                from_quantity=c.from_quantity,
                to_quantity=c.to_quantity,
                delta=c.delta,
            )
            for c in diff.changed
        ],
    )

"""Decklist parsing, Deck CRUD, version, printing preference, export, and diff routers."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Response, status
from fastapi.responses import PlainTextResponse
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.schemas.deck import (
    CreateDeckRequest,
    CreateVersionRequest,
    DeckDetailDTO,
    DeckListResponse,
    MechanicalDiffDTO,
    ParseDecklistRequest,
    ParseDecklistResponse,
    UpdateDeckRequest,
    UpdatePrintingsRequest,
)
from app.services import deck_service

router = APIRouter(prefix="/api/v1", tags=["decks"])
DbSession = Annotated[Session, Depends(get_db)]


@router.post("/decklists/parse", response_model=ParseDecklistResponse)
def parse_decklist_endpoint(payload: ParseDecklistRequest, db: DbSession) -> ParseDecklistResponse:
    """Stateless decklist parse, catalog hydration, canonical text, and dynamic validation."""
    return deck_service.parse_and_validate_decklist(db, payload.raw_text, payload.format_code)


@router.get("/decks", response_model=DeckListResponse)
def list_decks_endpoint(
    db: DbSession,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> DeckListResponse:
    """List saved decks paginated by updated_at descending."""
    return deck_service.list_decks(db, limit=limit, offset=offset)


@router.post("/decks", response_model=DeckDetailDTO, status_code=status.HTTP_201_CREATED)
def create_deck_endpoint(payload: CreateDeckRequest, db: DbSession) -> DeckDetailDTO:
    """Create a deck, immutable v1 DeckVersion, and optional printing preferences."""
    return deck_service.create_deck(db, payload)


@router.get("/decks/{deck_id}", response_model=DeckDetailDTO)
def get_deck_endpoint(
    deck_id: UUID,
    db: DbSession,
    version_number: Annotated[int | None, Query(ge=1)] = None,
    format_code: Annotated[str | None, Query(min_length=1, max_length=32)] = None,
) -> DeckDetailDTO:
    """Get a saved deck version with projected display printings and dynamic legality."""
    return deck_service.get_deck(
        db,
        deck_id,
        version_number=version_number,
        format_code=format_code,
    )


@router.patch("/decks/{deck_id}", response_model=DeckDetailDTO)
def update_deck_endpoint(
    deck_id: UUID,
    payload: UpdateDeckRequest,
    db: DbSession,
) -> DeckDetailDTO:
    """Update mutable deck metadata (name, format_code, notes)."""
    return deck_service.update_deck_metadata(db, deck_id, payload)


@router.delete("/decks/{deck_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_deck_endpoint(deck_id: UUID, db: DbSession) -> Response:
    """Delete a deck and cascade its versions, cards, and printing preferences."""
    deck_service.delete_deck(db, deck_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post(
    "/decks/{deck_id}/versions",
    response_model=DeckDetailDTO,
    status_code=status.HTTP_201_CREATED,
)
def create_version_endpoint(
    deck_id: UUID,
    payload: CreateVersionRequest,
    db: DbSession,
) -> DeckDetailDTO:
    """Append a strictly mechanical immutable DeckVersion v(N+1)."""
    return deck_service.create_deck_version(db, deck_id, payload)


@router.put("/decks/{deck_id}/printings", response_model=DeckDetailDTO)
def update_printings_endpoint(
    deck_id: UUID,
    payload: UpdatePrintingsRequest,
    db: DbSession,
) -> DeckDetailDTO:
    """Replace deck-scoped artwork printing preferences without creating a new version."""
    return deck_service.replace_printing_preferences(db, deck_id, payload)


@router.get(
    "/decks/{deck_id}/versions/{version_number}/export",
    response_class=PlainTextResponse,
)
def export_deck_version_endpoint(
    deck_id: UUID,
    version_number: int,
    db: DbSession,
) -> PlainTextResponse:
    """Export an immutable DeckVersion as canonical OPTCGSim text."""
    canonical = deck_service.export_deck_version(db, deck_id, version_number)
    return PlainTextResponse(content=canonical, media_type="text/plain; charset=utf-8")


@router.get("/decks/{deck_id}/diff", response_model=MechanicalDiffDTO)
def diff_deck_versions_endpoint(
    deck_id: UUID,
    db: DbSession,
    from_version: Annotated[int, Query(ge=1)],
    to_version: Annotated[int, Query(ge=1)],
) -> MechanicalDiffDTO:
    """Return canonical mechanical card quantity deltas between two versions of the same deck."""
    return deck_service.diff_deck_versions_for_deck(db, deck_id, from_version, to_version)

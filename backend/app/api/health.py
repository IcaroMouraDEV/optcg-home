"""Health check and catalog/format status endpoints."""

from typing import Annotated

from fastapi import APIRouter, Depends, status
from fastapi.responses import JSONResponse
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.db.models import Card, CardPrinting, Format, Set, SyncRun
from app.db.session import get_db
from app.schemas.format import ActiveRulesetSummaryDTO
from app.schemas.status import (
    ActiveFormatStatusDTO,
    CatalogCountsDTO,
    HealthResponse,
    LastSyncDTO,
    StatusResponse,
    SyncRunDTO,
)
from app.services.deck_service import get_active_ruleset

router = APIRouter()
DbSession = Annotated[Session, Depends(get_db)]


def _to_sync_run_dto(run: SyncRun | None) -> SyncRunDTO | None:
    if run is None:
        return None
    return SyncRunDTO(
        id=run.id,
        sync_type=run.sync_type,
        source_ref=run.source_ref,
        upstream_revision=run.upstream_revision,
        items_upserted=run.items_upserted,
        items_deactivated=run.items_deactivated,
        warnings=list(run.warnings),
        synced_at=run.synced_at,
    )


@router.get("/health", response_model=HealthResponse, tags=["health"])
def health_check(db: DbSession) -> HealthResponse | JSONResponse:
    """Verify database connectivity via SELECT 1."""
    try:
        db.execute(text("SELECT 1"))
    except Exception:
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content={"status": "error"},
        )
    return HealthResponse(status="ok")


@router.get("/api/v1/status", response_model=StatusResponse, tags=["status"])
def get_status(db: DbSession) -> StatusResponse:
    """Return active catalog counts, latest sync runs, and active format rulesets."""
    card_count = db.scalar(select(func.count(Card.card_id)).where(Card.is_active.is_(True))) or 0
    printing_count = (
        db.scalar(select(func.count(CardPrinting.id)).where(CardPrinting.is_active.is_(True))) or 0
    )
    set_count = db.scalar(select(func.count(Set.code))) or 0

    last_cards = db.scalar(
        select(SyncRun)
        .where(SyncRun.sync_type == "cards")
        .order_by(SyncRun.synced_at.desc())
        .limit(1)
    )
    last_formats = db.scalar(
        select(SyncRun)
        .where(SyncRun.sync_type == "formats")
        .order_by(SyncRun.synced_at.desc())
        .limit(1)
    )

    formats = db.scalars(select(Format).order_by(Format.code)).all()
    active_formats: list[ActiveFormatStatusDTO] = []
    for fmt in formats:
        active = get_active_ruleset(db, fmt.code)
        active_formats.append(
            ActiveFormatStatusDTO(
                code=fmt.code,
                name=fmt.name,
                active_ruleset=(
                    ActiveRulesetSummaryDTO(
                        id=active.id,
                        version_label=active.version_label,
                        effective_from=active.effective_from,
                    )
                    if active is not None
                    else None
                ),
            )
        )

    return StatusResponse(
        counts=CatalogCountsDTO(cards=card_count, card_printings=printing_count, sets=set_count),
        last_sync=LastSyncDTO(
            cards=_to_sync_run_dto(last_cards),
            formats=_to_sync_run_dto(last_formats),
        ),
        active_formats=active_formats,
    )

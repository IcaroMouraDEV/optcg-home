"""Regulation format listing router."""

from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import Format
from app.db.session import get_db
from app.schemas.format import ActiveRulesetSummaryDTO, FormatItemDTO, FormatListResponse
from app.services.deck_service import get_active_ruleset

router = APIRouter(prefix="/api/v1/formats", tags=["formats"])
DbSession = Annotated[Session, Depends(get_db)]


@router.get("", response_model=FormatListResponse)
def list_formats(db: DbSession) -> FormatListResponse:
    """List supported regulation formats and their currently active rulesets."""
    formats = db.scalars(select(Format).order_by(Format.code)).all()
    items: list[FormatItemDTO] = []
    for fmt in formats:
        active = get_active_ruleset(db, fmt.code)
        items.append(
            FormatItemDTO(
                code=fmt.code,
                name=fmt.name,
                description=fmt.description,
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
    return FormatListResponse(items=items)

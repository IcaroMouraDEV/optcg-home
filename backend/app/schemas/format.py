"""Format listing Pydantic v2 DTOs."""

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel


class ActiveRulesetSummaryDTO(BaseModel):
    """Summary of the currently active FormatRuleset for a format."""

    id: UUID
    version_label: str
    effective_from: datetime


class FormatItemDTO(BaseModel):
    """Regulation format item returned by GET /api/v1/formats."""

    code: str
    name: str
    description: str | None
    active_ruleset: ActiveRulesetSummaryDTO | None


class FormatListResponse(BaseModel):
    """Wrapper for GET /api/v1/formats."""

    items: list[FormatItemDTO]

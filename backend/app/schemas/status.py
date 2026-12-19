"""Health and system status Pydantic v2 DTOs."""

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel

from app.schemas.format import ActiveRulesetSummaryDTO


class HealthResponse(BaseModel):
    """Response for GET /health."""

    status: str


class SyncRunDTO(BaseModel):
    """Audit summary of a completed sync run."""

    id: UUID
    sync_type: str
    source_ref: str
    upstream_revision: str | None
    items_upserted: int
    items_deactivated: int
    warnings: list[str]
    synced_at: datetime


class CatalogCountsDTO(BaseModel):
    """Active catalog row counts."""

    cards: int
    card_printings: int
    sets: int


class LastSyncDTO(BaseModel):
    """Most recent completed sync runs by type."""

    cards: SyncRunDTO | None
    formats: SyncRunDTO | None


class ActiveFormatStatusDTO(BaseModel):
    """Active format status entry in GET /api/v1/status."""

    code: str
    name: str
    active_ruleset: ActiveRulesetSummaryDTO | None


class StatusResponse(BaseModel):
    """Response for GET /api/v1/status."""

    counts: CatalogCountsDTO
    last_sync: LastSyncDTO
    active_formats: list[ActiveFormatStatusDTO]

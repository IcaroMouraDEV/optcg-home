"""Idempotent append-only format ruleset synchronization from JSON manifests."""

import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db.models import Card, Format, FormatRuleset, SyncRun
from app.domain.parser import CANONICAL_CARD_ID_RE


class FormatSyncError(RuntimeError):
    """Raised when format manifests fail schema, reference, or immutability validation."""


class ManifestCardRestriction(BaseModel):
    """Single card ban or copy restriction entry in a format manifest."""

    model_config = ConfigDict(extra="forbid")

    card_id: str
    max_copies: int = Field(ge=0, le=50)

    @field_validator("card_id")
    @classmethod
    def _validate_card_id(cls, value: str) -> str:
        normalized = value.strip().upper()
        if not CANONICAL_CARD_ID_RE.match(normalized):
            raise ValueError(f"Invalid canonical card_id: {value!r}")
        return normalized


class FormatManifest(BaseModel):
    """Declarative format ruleset manifest loaded from backend/data/formats/<format>/*.json."""

    model_config = ConfigDict(extra="forbid")

    format_code: str = Field(min_length=1, max_length=32)
    name: str = Field(min_length=1, max_length=128)
    description: str | None = None
    version_label: str = Field(min_length=1, max_length=64)
    effective_from: datetime
    allowed_block_icons: list[int] | None = None
    rotation_exempt_card_ids: list[str] = Field(default_factory=list)
    card_restrictions: list[ManifestCardRestriction] = Field(default_factory=list)
    pair_bans: list[tuple[str, str]] = Field(default_factory=list)

    @field_validator("effective_from")
    @classmethod
    def _ensure_utc(cls, value: datetime) -> datetime:
        if value.tzinfo is None:
            return value.replace(tzinfo=UTC)
        return value.astimezone(UTC)

    @field_validator("rotation_exempt_card_ids")
    @classmethod
    def _validate_exempt_ids(cls, values: list[str]) -> list[str]:
        normalized: list[str] = []
        for cid in values:
            upper = cid.strip().upper()
            if not CANONICAL_CARD_ID_RE.match(upper):
                raise ValueError(f"Invalid canonical card_id in rotation_exempt_card_ids: {cid!r}")
            normalized.append(upper)
        return sorted(set(normalized))

    @field_validator("pair_bans")
    @classmethod
    def _validate_pair_bans(cls, values: list[tuple[str, str]]) -> list[tuple[str, str]]:
        pairs: set[tuple[str, str]] = set()
        for card_a, card_b in values:
            a_norm = card_a.strip().upper()
            b_norm = card_b.strip().upper()
            if not CANONICAL_CARD_ID_RE.match(a_norm) or not CANONICAL_CARD_ID_RE.match(b_norm):
                raise ValueError(f"Invalid canonical card_id in pair_bans: {(card_a, card_b)!r}")
            if a_norm == b_norm:
                raise ValueError(f"Pair ban cannot reference identical card_id twice: {a_norm!r}")
            ordered = (a_norm, b_norm) if a_norm < b_norm else (b_norm, a_norm)
            pairs.add(ordered)
        return sorted(pairs)

    def referenced_card_ids(self) -> set[str]:
        """Return every canonical card_id referenced across restrictions, exemptions, and pairs."""
        ids = set(self.rotation_exempt_card_ids)
        ids.update(r.card_id for r in self.card_restrictions)
        for card_a, card_b in self.pair_bans:
            ids.add(card_a)
            ids.add(card_b)
        return ids

    def restrictions_dict(self) -> dict[str, int]:
        """Return deduplicated {card_id: max_copies} mapping, rejecting duplicate keys."""
        result: dict[str, int] = {}
        for item in self.card_restrictions:
            if item.card_id in result:
                raise FormatSyncError(
                    f"Duplicate card_restrictions entry for {item.card_id} in "
                    f"{self.format_code}/{self.version_label}."
                )
            result[item.card_id] = item.max_copies
        return dict(sorted(result.items()))


def load_format_manifests(manifests_dir: Path) -> list[tuple[Path, FormatManifest, str]]:
    """Load, validate, and hash all JSON format manifests under manifests_dir."""
    if not manifests_dir.is_dir():
        raise FormatSyncError(f"Formats manifest directory not found: {manifests_dir}")

    files = sorted(manifests_dir.glob("*/*.json"))
    if not files:
        raise FormatSyncError(f"No format manifest JSON files found under {manifests_dir}")

    loaded: list[tuple[Path, FormatManifest, str]] = []
    for path in files:
        raw_bytes = path.read_bytes()
        sha256 = hashlib.sha256(raw_bytes).hexdigest()
        try:
            manifest = FormatManifest.model_validate(json.loads(raw_bytes.decode("utf-8")))
        except Exception as exc:
            raise FormatSyncError(f"Invalid format manifest {path}: {exc}") from exc
        loaded.append((path, manifest, sha256))
    return loaded


def sync_formats(session: Session, manifests_dir: Path | None = None) -> SyncRun:
    """Validate and idempotently append format rulesets from versioned JSON manifests."""
    resolved_dir = manifests_dir if manifests_dir is not None else get_settings().formats_dir
    manifests = load_format_manifests(resolved_dir)

    all_referenced: set[str] = set()
    for _, manifest, _ in manifests:
        all_referenced.update(manifest.referenced_card_ids())

    if all_referenced:
        existing_card_ids = set(
            session.scalars(select(Card.card_id).where(Card.card_id.in_(all_referenced))).all()
        )
        missing = sorted(all_referenced - existing_card_ids)
        if missing:
            raise FormatSyncError(
                f"Format manifests reference unknown card_id(s) not in catalog: "
                f"{', '.join(missing)}. Run sync-cards first."
            )

    try:
        existing_formats = {row.code: row for row in session.scalars(select(Format)).all()}
        existing_rulesets = {
            (row.format_code, row.version_label): row
            for row in session.scalars(select(FormatRuleset)).all()
        }

        inserted_count = 0
        for _, manifest, sha256 in manifests:
            fmt = existing_formats.get(manifest.format_code)
            if fmt is None:
                fmt = Format(
                    code=manifest.format_code,
                    name=manifest.name,
                    description=manifest.description,
                )
                session.add(fmt)
                existing_formats[manifest.format_code] = fmt
            else:
                fmt.name = manifest.name
                fmt.description = manifest.description

            key = (manifest.format_code, manifest.version_label)
            existing_ruleset = existing_rulesets.get(key)
            if existing_ruleset is not None:
                if existing_ruleset.manifest_sha256 != sha256:
                    raise FormatSyncError(
                        f"Manifest hash mismatch for existing ruleset "
                        f"{manifest.format_code}/{manifest.version_label}: "
                        f"expected {existing_ruleset.manifest_sha256}, got {sha256}."
                    )
                continue

            restrictions_map = manifest.restrictions_dict()
            ruleset = FormatRuleset(
                format_code=manifest.format_code,
                version_label=manifest.version_label,
                effective_from=manifest.effective_from,
                allowed_block_icons=(
                    sorted(manifest.allowed_block_icons)
                    if manifest.allowed_block_icons is not None
                    else None
                ),
                rotation_exempt_card_ids=manifest.rotation_exempt_card_ids,
                card_restrictions=restrictions_map,
                pair_bans=[[a, b] for a, b in manifest.pair_bans],
                manifest_sha256=sha256,
            )
            session.add(ruleset)
            existing_rulesets[key] = ruleset
            inserted_count += 1

        sync_run = SyncRun(
            sync_type="formats",
            source_ref=f"local:{resolved_dir.resolve()}",
            upstream_revision=f"manifests:{len(manifests)}",
            items_upserted=inserted_count,
            items_deactivated=0,
            warnings=[],
        )
        session.add(sync_run)
        session.commit()
        session.refresh(sync_run)
        return sync_run
    except Exception:
        session.rollback()
        raise

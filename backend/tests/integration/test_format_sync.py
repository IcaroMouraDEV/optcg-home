"""Integration tests for declarative format ruleset synchronization and manifest validation."""

import json
from pathlib import Path

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.config import BACKEND_ROOT
from app.db.models import FormatRuleset
from app.domain.parser import CANONICAL_CARD_ID_RE
from app.ingest.catalog_sync import sync_catalog
from app.ingest.format_sync import FormatSyncError, load_format_manifests, sync_formats

FIXTURES_ROOT = Path(__file__).resolve().parent.parent / "fixtures"
FIXTURES_PUNK_RECORDS = FIXTURES_ROOT / "punk_records"
FIXTURES_FORMATS = FIXTURES_ROOT / "formats"


def test_production_format_manifests_match_schema_and_canonical_regex() -> None:
    manifests_dir = BACKEND_ROOT / "data" / "formats"
    manifests = load_format_manifests(manifests_dir)
    codes = {manifest.format_code for _, manifest, _ in manifests}
    assert {"standard", "extra"}.issubset(codes)

    for _, manifest, _ in manifests:
        for card_id in manifest.referenced_card_ids():
            assert CANONICAL_CARD_ID_RE.match(card_id), f"Non-canonical card_id: {card_id}"


def test_sync_formats_idempotent_and_canonicalizes_pair_bans(db_session: Session) -> None:
    sync_catalog(db_session, source_dir=FIXTURES_PUNK_RECORDS)

    run1 = sync_formats(db_session, manifests_dir=FIXTURES_FORMATS)
    assert run1.sync_type == "formats"
    assert run1.items_upserted == 2
    assert run1.items_deactivated == 0

    std = db_session.scalar(
        select(FormatRuleset).where(
            FormatRuleset.format_code == "standard",
            FormatRuleset.version_label == "2026-04-01",
        )
    )
    assert std is not None
    assert std.allowed_block_icons == [2, 3, 4]
    assert std.rotation_exempt_card_ids == ["OP01-099"]
    assert std.card_restrictions == {"OP05-041": 0, "OP05-067": 2}
    # Pair ban canonicalized to card_a_id < card_b_id
    assert std.pair_bans == [["OP05-001", "OP05-013"]]

    # Re-running with unchanged manifests is an idempotent no-op
    run2 = sync_formats(db_session, manifests_dir=FIXTURES_FORMATS)
    assert run2.items_upserted == 0
    assert db_session.scalar(select(func.count(FormatRuleset.id))) == 2


def test_sync_formats_rejects_hash_mismatch_for_existing_version(
    db_session: Session,
    tmp_path: Path,
) -> None:
    sync_catalog(db_session, source_dir=FIXTURES_PUNK_RECORDS)
    sync_formats(db_session, manifests_dir=FIXTURES_FORMATS)

    mutated_dir = tmp_path / "formats"
    (mutated_dir / "standard").mkdir(parents=True)
    payload = json.loads(
        (FIXTURES_FORMATS / "standard" / "2026-04-01.json").read_text(encoding="utf-8")
    )
    payload["allowed_block_icons"] = [3, 4]
    (mutated_dir / "standard" / "2026-04-01.json").write_text(json.dumps(payload), encoding="utf-8")

    with pytest.raises(FormatSyncError, match="hash mismatch"):
        sync_formats(db_session, manifests_dir=mutated_dir)


def test_sync_formats_rejects_unknown_card_id_before_catalog_sync(db_session: Session) -> None:
    with pytest.raises(FormatSyncError, match="unknown card_id"):
        sync_formats(db_session, manifests_dir=FIXTURES_FORMATS)

    assert db_session.scalar(select(func.count(FormatRuleset.id))) == 0

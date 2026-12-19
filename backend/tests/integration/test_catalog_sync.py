"""Integration tests for idempotent punk-records catalog synchronization."""

import io
import json
import tarfile
from pathlib import Path

import httpx
import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.models import Card, CardPrinting, Deck, DeckPrintingPreference, Set, SyncRun
from app.ingest.catalog_sync import sync_catalog
from app.ingest.punk_records import PunkRecordsError

FIXTURES_PUNK_RECORDS = Path(__file__).resolve().parent.parent / "fixtures" / "punk_records"


def _build_tarball_from_fixture(fixture_dir: Path) -> bytes:
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as tar:
        packs = fixture_dir / "packs.json"
        tar.add(packs, arcname="punk-records-main/english/packs.json")
        for card_file in sorted((fixture_dir / "cards").glob("*.json")):
            tar.add(card_file, arcname=f"punk-records-main/english/cards/{card_file.name}")
    return buf.getvalue()


def test_sync_catalog_idempotent_normalization_and_warnings(db_session: Session) -> None:
    run1 = sync_catalog(db_session, source_dir=FIXTURES_PUNK_RECORDS)
    assert run1.sync_type == "cards"
    assert run1.items_deactivated == 0
    # 7 non-Don in 569101 + 19 in 569105 + 1 in 569301 + 1 in 569901 = 28 printings
    assert run1.items_upserted == 28
    assert any("OP01-099_p1" in w for w in run1.warnings)
    assert any("OP05-080" in w for w in run1.warnings)
    assert any("CR 5-1-2-4" in w and "OP01-075" in w for w in run1.warnings)
    # Promo P-001 with null block_number must NOT emit a non-Promo warning
    assert not any("P-001" in w for w in run1.warnings)

    # DON!! must be filtered out
    assert db_session.get(Card, "DON-001") is None

    # Leader maps cost -> life and cost = None
    leader = db_session.get(Card, "OP05-001")
    assert leader is not None
    assert leader.life == 4
    assert leader.cost is None
    assert leader.counter is None
    assert leader.colors == ["Green", "Red"]

    # OP01-016 has 3 printings across OP01 and PRB01 -> block_icons = [1, 3]
    nami = db_session.get(Card, "OP01-016")
    assert nami is not None
    assert nami.block_icons == [1, 3]
    assert nami.counter == 1000
    assert nami.has_trigger is False

    # Character with "-" counter normalizes to 0; Event with [Counter] has counter = None
    zoro_char = db_session.get(Card, "OP01-025")
    assert zoro_char is not None
    assert zoro_char.counter == 0
    fire_fist = db_session.get(Card, "OP05-011")
    assert fire_fist is not None
    assert fire_fist.counter is None
    assert fire_fist.has_trigger is True

    # Unlimited copy CR 5-1-2-4 card
    pacifista = db_session.get(Card, "OP01-075")
    assert pacifista is not None
    assert pacifista.max_copies_override == 50

    # Untrusted http:// image_url rejected to None
    bad_img = db_session.scalar(
        select(CardPrinting).where(CardPrinting.source_printing_key == "569101:OP01-099_p1")
    )
    assert bad_img is not None
    assert bad_img.image_url is None

    # Promo pack normalized to code="P", name="Promos"
    promo_set = db_session.get(Set, "P")
    assert promo_set is not None
    assert promo_set.name == "Promos"

    # Re-running sync is idempotent (zero duplicate rows)
    counts_before = (
        db_session.scalar(select(func.count(Set.code))),
        db_session.scalar(select(func.count(Card.card_id))),
        db_session.scalar(select(func.count(CardPrinting.id))),
    )
    run2 = sync_catalog(db_session, source_dir=FIXTURES_PUNK_RECORDS)
    assert run2.items_deactivated == 0
    counts_after = (
        db_session.scalar(select(func.count(Set.code))),
        db_session.scalar(select(func.count(Card.card_id))),
        db_session.scalar(select(func.count(CardPrinting.id))),
    )
    assert counts_after == counts_before


def test_sync_catalog_soft_deprecates_without_breaking_deck_fks(
    db_session: Session,
    tmp_path: Path,
) -> None:
    sync_catalog(db_session, source_dir=FIXTURES_PUNK_RECORDS)

    alt_nami = db_session.scalar(
        select(CardPrinting).where(CardPrinting.source_printing_key == "569101:OP01-016_p1")
    )
    assert alt_nami is not None
    deck = Deck(name="Test Deck", format_code="standard")
    db_session.add(deck)
    db_session.flush()
    db_session.add(DeckPrintingPreference(deck_id=deck.id, printing_id=alt_nami.id, quantity=2))
    db_session.commit()

    # Build a reduced snapshot removing OP01-016_p1 and P-001
    reduced_dir = tmp_path / "reduced"
    (reduced_dir / "cards").mkdir(parents=True)
    (reduced_dir / "packs.json").write_text(
        (FIXTURES_PUNK_RECORDS / "packs.json").read_text(encoding="utf-8"),
        encoding="utf-8",
    )
    op01_cards = json.loads(
        (FIXTURES_PUNK_RECORDS / "cards" / "569101.json").read_text(encoding="utf-8")
    )
    op01_filtered = [c for c in op01_cards if c["id"] != "OP01-016_p1"]
    (reduced_dir / "cards" / "569101.json").write_text(json.dumps(op01_filtered), encoding="utf-8")
    (reduced_dir / "cards" / "569105.json").write_text(
        (FIXTURES_PUNK_RECORDS / "cards" / "569105.json").read_text(encoding="utf-8"),
        encoding="utf-8",
    )

    run = sync_catalog(db_session, source_dir=reduced_dir)
    assert run.items_deactivated == 3  # OP01-016_p1 + PRB01 OP01-016 + P-001

    db_session.expire_all()
    reloaded_alt = db_session.get(CardPrinting, alt_nami.id)
    assert reloaded_alt is not None
    assert reloaded_alt.is_active is False

    reloaded_promo = db_session.get(Card, "P-001")
    assert reloaded_promo is not None
    assert reloaded_promo.is_active is False


def test_sync_catalog_via_archive_tarball_follows_redirects(
    db_session: Session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    tarball_bytes = _build_tarball_from_fixture(FIXTURES_PUNK_RECORDS)
    captured_kwargs: dict[str, object] = {}

    def fake_get(url: str, **kwargs: object) -> httpx.Response:
        captured_kwargs.update(kwargs)
        return httpx.Response(
            status_code=200,
            content=tarball_bytes,
            headers={"ETag": '"abc123etag"'},
            request=httpx.Request("GET", url),
        )

    monkeypatch.setattr(httpx, "get", fake_get)
    run = sync_catalog(
        db_session,
        archive_url="https://github.com/buhbbl/punk-records/archive/refs/heads/main.tar.gz",
    )
    assert captured_kwargs.get("follow_redirects") is True
    assert run.upstream_revision == '"abc123etag"'
    assert run.items_upserted == 28


def test_sync_catalog_v2_dict_packs_and_data_dir_layout(
    db_session: Session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify compatibility with live punk-records v2.0 layout (dict packs + english/data/)."""
    packs_list = json.loads((FIXTURES_PUNK_RECORDS / "packs.json").read_text(encoding="utf-8"))
    packs_dict = {item["id"]: item for item in packs_list}

    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as tar:
        packs_bytes = json.dumps(packs_dict).encode("utf-8")
        info = tarfile.TarInfo(name="punk-records-main/english/packs.json")
        info.size = len(packs_bytes)
        tar.addfile(info, io.BytesIO(packs_bytes))
        for card_file in sorted((FIXTURES_PUNK_RECORDS / "cards").glob("*.json")):
            tar.add(card_file, arcname=f"punk-records-main/english/data/{card_file.name}")
    tarball_bytes = buf.getvalue()

    def fake_get(url: str, **kwargs: object) -> httpx.Response:
        return httpx.Response(
            status_code=200,
            content=tarball_bytes,
            headers={"ETag": '"v2etag"'},
            request=httpx.Request("GET", url),
        )

    monkeypatch.setattr(httpx, "get", fake_get)
    run = sync_catalog(
        db_session,
        archive_url="https://github.com/buhbbl/punk-records/archive/refs/heads/main.tar.gz",
    )
    assert run.items_upserted == 28
    assert run.upstream_revision == '"v2etag"'


def test_sync_catalog_malformed_json_leaves_db_untouched(
    db_session: Session,
    tmp_path: Path,
) -> None:
    bad_dir = tmp_path / "bad"
    (bad_dir / "cards").mkdir(parents=True)
    (bad_dir / "packs.json").write_text("123", encoding="utf-8")  # invalid: not object or list

    with pytest.raises(PunkRecordsError):
        sync_catalog(db_session, source_dir=bad_dir)

    assert db_session.scalar(select(func.count(Card.card_id))) == 0
    assert db_session.scalar(select(func.count(SyncRun.id))) == 0

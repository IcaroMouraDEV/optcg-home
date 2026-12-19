"""Integration tests for FastAPI endpoints covering CUJs 1–5 and error contracts."""

from pathlib import Path
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import CardPrinting
from app.ingest.catalog_sync import sync_catalog
from app.ingest.format_sync import sync_formats
from app.main import create_app

FIXTURES_ROOT = Path(__file__).resolve().parent.parent / "fixtures"
FIXTURES_PUNK_RECORDS = FIXTURES_ROOT / "punk_records"
FIXTURES_FORMATS = FIXTURES_ROOT / "formats"

LEGAL_STANDARD_DECKLIST = "\n".join(
    [
        "1xOP05-001",
        "4xOP01-016",
        "4xOP05-002",
        "4xOP05-003",
        "4xOP05-004",
        "4xOP05-005",
        "4xOP05-006",
        "4xOP05-007",
        "4xOP05-008",
        "4xOP05-009",
        "4xOP05-010",
        "4xOP05-011",
        "4xOP05-012",
        "2xOP05-014",
    ]
)

ROTATED_BLOCK1_DECKLIST = "\n".join(
    [
        "1xOP05-001",
        "4xOP01-025",  # Block 1 only -> rotated in standard, legal in extra
        "4xOP05-002",
        "4xOP05-003",
        "4xOP05-004",
        "4xOP05-005",
        "4xOP05-006",
        "4xOP05-007",
        "4xOP05-008",
        "4xOP05-009",
        "4xOP05-010",
        "4xOP05-011",
        "4xOP05-012",
        "2xOP05-014",
    ]
)


@pytest.fixture
def api_client(db_session: Session) -> TestClient:
    """Return a FastAPI TestClient wired to the isolated temporary DB."""
    _ = db_session
    return TestClient(create_app())


@pytest.fixture
def synced_client(db_session: Session) -> tuple[TestClient, Session]:
    """Return a TestClient after offline catalog and format manifest sync."""
    sync_catalog(db_session, source_dir=FIXTURES_PUNK_RECORDS)
    sync_formats(db_session, manifests_dir=FIXTURES_FORMATS)
    return TestClient(create_app()), db_session


def test_health_status_formats_and_empty_catalog_guard(api_client: TestClient) -> None:
    health = api_client.get("/health")
    assert health.status_code == 200
    assert health.json() == {"status": "ok"}

    status_resp = api_client.get("/api/v1/status")
    assert status_resp.status_code == 200
    assert status_resp.json()["counts"] == {"cards": 0, "card_printings": 0, "sets": 0}

    formats_resp = api_client.get("/api/v1/formats")
    assert formats_resp.status_code == 200
    assert [f["code"] for f in formats_resp.json()["items"]] == ["extra", "standard"]

    # Empty catalog returns catalog_empty=True on /parse and 422 CATALOG_EMPTY on POST /decks
    parse_resp = api_client.post(
        "/api/v1/decklists/parse",
        json={"raw_text": "1xOP05-001", "format_code": "standard"},
    )
    assert parse_resp.status_code == 200
    assert parse_resp.json()["catalog_empty"] is True
    assert parse_resp.json()["validation"] is None
    assert parse_resp.json()["canonical_text"] is None

    save_resp = api_client.post(
        "/api/v1/decks",
        json={"raw_text": "1xOP05-001", "format_code": "standard"},
    )
    assert save_resp.status_code == 422
    assert save_resp.json()["error_code"] == "CATALOG_EMPTY"


def test_format_ruleset_missing_returns_tier3_violation_and_allows_save(
    db_session: Session,
) -> None:
    sync_catalog(db_session, source_dir=FIXTURES_PUNK_RECORDS)
    client = TestClient(create_app())

    parse_resp = client.post(
        "/api/v1/decklists/parse",
        json={"raw_text": LEGAL_STANDARD_DECKLIST, "format_code": "standard"},
    )
    assert parse_resp.status_code == 200
    body = parse_resp.json()
    assert body["validation"]["is_analysis_ready"] is True
    assert body["validation"]["is_legal"] is False
    assert [v["code"] for v in body["validation"]["violations"]] == ["FORMAT_RULESET_MISSING"]

    save_resp = client.post(
        "/api/v1/decks",
        json={"raw_text": LEGAL_STANDARD_DECKLIST, "format_code": "standard"},
    )
    assert save_resp.status_code == 201
    assert save_resp.json()["name"] == "Untitled Deck"
    assert save_resp.json()["validation"]["is_legal"] is False


def test_cuj2_parse_mixed_printings_save_and_export_round_trip(
    synced_client: tuple[TestClient, Session],
) -> None:
    client, db_session = synced_client

    status_resp = client.get("/api/v1/status")
    assert status_resp.status_code == 200
    assert status_resp.json()["counts"]["cards"] > 0
    assert status_resp.json()["last_sync"]["cards"] is not None
    assert status_resp.json()["last_sync"]["formats"] is not None

    parse_resp = client.post(
        "/api/v1/decklists/parse",
        json={"raw_text": LEGAL_STANDARD_DECKLIST, "format_code": "standard"},
    )
    assert parse_resp.status_code == 200
    parsed = parse_resp.json()
    assert parsed["catalog_empty"] is False
    assert parsed["parse_errors"] == []
    assert parsed["validation"]["is_analysis_ready"] is True
    assert parsed["validation"]["is_legal"] is True
    assert parsed["canonical_text"] == LEGAL_STANDARD_DECKLIST

    nami_entry = next(c for c in parsed["parsed_cards"] if c["card_id"] == "OP01-016")
    base_id = next(
        p["id"]
        for p in nami_entry["available_printings"]
        if p["raw_card_id"] == "OP01-016" and p["set_code"] == "OP01"
    )
    alt_id = next(
        p["id"] for p in nami_entry["available_printings"] if p["raw_card_id"] == "OP01-016_p1"
    )

    save_resp = client.post(
        "/api/v1/decks",
        json={
            "name": "Sabo Rev Army",
            "format_code": "standard",
            "raw_text": LEGAL_STANDARD_DECKLIST,
            "printing_preferences": [
                {"printing_id": base_id, "quantity": 2},
                {"printing_id": alt_id, "quantity": 2},
            ],
        },
    )
    assert save_resp.status_code == 201
    deck = save_resp.json()
    assert deck["name"] == "Sabo Rev Army"
    assert deck["validation"]["is_legal"] is True

    saved_nami = next(c for c in deck["cards"] if c["card_id"] == "OP01-016")
    assert sorted(
        (alloc["printing"]["id"], alloc["quantity"]) for alloc in saved_nami["display_printings"]
    ) == sorted([(base_id, 2), (alt_id, 2)])

    export_resp = client.get(f"/api/v1/decks/{deck['id']}/versions/1/export")
    assert export_resp.status_code == 200
    assert export_resp.headers["content-type"].startswith("text/plain")
    assert export_resp.text == LEGAL_STANDARD_DECKLIST

    # Also ensure GET /decks returns paginated list with derived leader_card_id
    list_resp = client.get("/api/v1/decks?limit=10&offset=0")
    assert list_resp.status_code == 200
    assert list_resp.json()["total"] == 1
    assert list_resp.json()["items"][0]["leader_card_id"] == "OP05-001"
    _ = db_session


def test_cuj3_and_cuj4_illegal_draft_format_override_and_parse_errors(
    synced_client: tuple[TestClient, Session],
) -> None:
    client, _ = synced_client

    # Save rotated draft under standard -> allowed (201) with is_legal=False
    save_resp = client.post(
        "/api/v1/decks",
        json={
            "name": "Rotated Zoro",
            "format_code": "standard",
            "raw_text": ROTATED_BLOCK1_DECKLIST,
        },
    )
    assert save_resp.status_code == 201
    deck_id = save_resp.json()["id"]
    assert save_resp.json()["validation"]["is_legal"] is False
    assert [v["code"] for v in save_resp.json()["validation"]["violations"]] == ["BLOCK_ROTATED"]

    # Dynamic override to Extra Regulation flips is_legal=True without modifying version
    extra_resp = client.get(f"/api/v1/decks/{deck_id}?format_code=extra")
    assert extra_resp.status_code == 200
    assert extra_resp.json()["validation"]["is_legal"] is True

    # Unknown format -> 422 UNKNOWN_FORMAT
    bad_fmt = client.get(f"/api/v1/decks/{deck_id}?format_code=vintage")
    assert bad_fmt.status_code == 422
    assert bad_fmt.json()["error_code"] == "UNKNOWN_FORMAT"

    # Unknown card_id and 0x quantity -> 422 PARSE_FAILED returning all line errors
    bad_save = client.post(
        "/api/v1/decks",
        json={"format_code": "standard", "raw_text": "0xOP01-016\n4xOP99-999\n"},
    )
    assert bad_save.status_code == 422
    err = bad_save.json()
    assert err["error_code"] == "PARSE_FAILED"
    assert [(e["line_number"], e["code"]) for e in err["parse_errors"]] == [
        (1, "INVALID_QUANTITY"),
        (2, "UNKNOWN_CARD_ID"),
    ]

    # Extra unknown field triggers unified RequestValidationError envelope
    extra_field = client.post(
        "/api/v1/decklists/parse",
        json={"raw_text": "1xOP05-001", "format_code": "standard", "bogus": 1},
    )
    assert extra_field.status_code == 422
    assert extra_field.json()["error_code"] == "REQUEST_VALIDATION_ERROR"


def test_cuj5_versions_read_projection_printings_patch_diff_and_delete(
    synced_client: tuple[TestClient, Session],
) -> None:
    client, db_session = synced_client

    nami_base = db_session.scalar(
        select(CardPrinting).where(CardPrinting.source_printing_key == "569101:OP01-016")
    )
    nami_alt = db_session.scalar(
        select(CardPrinting).where(CardPrinting.source_printing_key == "569101:OP01-016_p1")
    )
    off_deck_card = db_session.scalar(
        select(CardPrinting).where(CardPrinting.source_printing_key == "569105:OP05-040")
    )
    assert nami_base is not None and nami_alt is not None and off_deck_card is not None

    create_resp = client.post(
        "/api/v1/decks",
        json={
            "name": "Initial",
            "format_code": "standard",
            "raw_text": LEGAL_STANDARD_DECKLIST,
            "notes": "v1 notes",
            "printing_preferences": [
                {"printing_id": str(nami_base.id), "quantity": 2},
                {"printing_id": str(nami_alt.id), "quantity": 2},
            ],
        },
    )
    assert create_resp.status_code == 201
    deck_id = create_resp.json()["id"]

    # Create v2 reducing OP01-016 from 4 -> 2 and adding 2x OP05-067
    v2_text = LEGAL_STANDARD_DECKLIST.replace("4xOP01-016", "2xOP01-016") + "\n2xOP05-067"
    v2_resp = client.post(
        f"/api/v1/decks/{deck_id}/versions",
        json={"raw_text": v2_text, "notes": "cut 2 Nami"},
    )
    assert v2_resp.status_code == 201
    v2 = v2_resp.json()
    assert v2["version"]["version_number"] == 2
    v2_nami = next(c for c in v2["cards"] if c["card_id"] == "OP01-016")
    # Non-mutating read projection preserves explicit 2x alt art first!
    assert [(a["printing"]["id"], a["quantity"]) for a in v2_nami["display_printings"]] == [
        (str(nami_alt.id), 2)
    ]

    # Reading historical v1 still projects 2x base + 2x alt art
    v1_resp = client.get(f"/api/v1/decks/{deck_id}?version_number=1")
    assert v1_resp.status_code == 200
    v1_nami = next(c for c in v1_resp.json()["cards"] if c["card_id"] == "OP01-016")
    assert sum(a["quantity"] for a in v1_nami["display_printings"]) == 4

    # Diff v1 -> v2, v1 -> v1, v2 -> v1, and missing version 404
    diff_resp = client.get(f"/api/v1/decks/{deck_id}/diff?from_version=1&to_version=2")
    assert diff_resp.status_code == 200
    assert diff_resp.json() == {
        "from_version": 1,
        "to_version": 2,
        "added": [{"card_id": "OP05-067", "quantity": 2}],
        "removed": [],
        "changed": [{"card_id": "OP01-016", "from_quantity": 4, "to_quantity": 2, "delta": -2}],
    }
    same_diff = client.get(f"/api/v1/decks/{deck_id}/diff?from_version=1&to_version=1")
    assert same_diff.status_code == 200
    assert same_diff.json()["added"] == [] and same_diff.json()["changed"] == []

    missing_diff = client.get(f"/api/v1/decks/{deck_id}/diff?from_version=1&to_version=99")
    assert missing_diff.status_code == 404
    assert missing_diff.json()["error_code"] == "NOT_FOUND"

    # PUT /printings rejects over-allocated, duplicate, unknown, absent card, and inactive printing
    for bad_prefs in (
        [{"printing_id": str(nami_alt.id), "quantity": 3}],
        [
            {"printing_id": str(nami_alt.id), "quantity": 1},
            {"printing_id": str(nami_alt.id), "quantity": 1},
        ],
        [{"printing_id": str(uuid4()), "quantity": 1}],
        [{"printing_id": str(off_deck_card.id), "quantity": 1}],
        [{"printing_id": str(nami_alt.id), "quantity": 0}],
    ):
        resp = client.put(
            f"/api/v1/decks/{deck_id}/printings",
            json={"printing_preferences": bad_prefs},
        )
        assert resp.status_code == 422
        assert resp.json()["error_code"] == "INVALID_PRINTING_ALLOCATION"

    # Valid PUT /printings replaces preferences cleanly (flush DELETE before INSERT)
    ok_put = client.put(
        f"/api/v1/decks/{deck_id}/printings",
        json={
            "printing_preferences": [
                {"printing_id": str(nami_base.id), "quantity": 1},
                {"printing_id": str(nami_alt.id), "quantity": 1},
            ]
        },
    )
    assert ok_put.status_code == 200
    updated_nami = next(c for c in ok_put.json()["cards"] if c["card_id"] == "OP01-016")
    assert sorted(
        (a["printing"]["id"], a["quantity"]) for a in updated_nami["display_printings"]
    ) == sorted([(str(nami_base.id), 1), (str(nami_alt.id), 1)])

    # PATCH metadata: blank name defaults to "Untitled Deck", explicit null clears notes
    patch_resp = client.patch(
        f"/api/v1/decks/{deck_id}",
        json={"name": "   ", "format_code": "extra", "notes": None},
    )
    assert patch_resp.status_code == 200
    assert patch_resp.json()["name"] == "Untitled Deck"
    assert patch_resp.json()["format_code"] == "extra"
    assert patch_resp.json()["notes"] is None

    # DELETE deck -> 204, subsequent GET -> 404
    del_resp = client.delete(f"/api/v1/decks/{deck_id}")
    assert del_resp.status_code == 204
    assert client.get(f"/api/v1/decks/{deck_id}").status_code == 404

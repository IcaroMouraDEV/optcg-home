"""Unit tests for deterministic default printing selection and read-time projection."""

from uuid import uuid4

from app.domain.models import PrintingSnapshot
from app.domain.printings import resolve_display_printings, select_default_printing


def _make_printing(
    card_id: str,
    set_code: str,
    pack_id: str,
    raw_card_id: str,
    *,
    is_active: bool = True,
) -> PrintingSnapshot:
    return PrintingSnapshot(
        id=uuid4(),
        card_id=card_id,
        set_code=set_code,
        source_printing_key=f"{pack_id}:{raw_card_id}",
        raw_card_id=raw_card_id,
        pack_id=pack_id,
        rarity="R",
        block_icon=1,
        image_url=f"https://en.onepiece-cardgame.com/images/{raw_card_id}.png",
        is_active=is_active,
    )


def test_select_default_printing_prefers_origin_base_then_active_fallback() -> None:
    assert select_default_printing("OP01-016", []) is None

    alt = _make_printing("OP01-016", "OP01", "569101", "OP01-016_p1")
    reprint = _make_printing("OP01-016", "PRB01", "569301", "OP01-016")
    base = _make_printing("OP01-016", "OP01", "569101", "OP01-016")
    assert select_default_printing("OP01-016", [alt, reprint, base]) == base

    # When base is inactive, pick best active printing (reprint over alt).
    inactive_base = _make_printing("OP01-016", "OP01", "569101", "OP01-016", is_active=False)
    assert select_default_printing("OP01-016", [inactive_base, alt, reprint]) == reprint

    # When all printings are inactive, still falls back cleanly.
    inactive_alt = _make_printing("OP01-016", "OP01", "569101", "OP01-016_p1", is_active=False)
    assert select_default_printing("OP01-016", [inactive_alt, inactive_base]) == inactive_base


def test_resolve_display_printings_clamps_preserving_alt_arts_and_merges_shortfall() -> None:
    base = _make_printing("OP01-016", "OP01", "569101", "OP01-016")
    alt1 = _make_printing("OP01-016", "OP01", "569101", "OP01-016_p1")
    alt2 = _make_printing("OP01-016", "OP01", "569101", "OP01-016_p2")
    printings = {"OP01-016": [alt2, alt1, base]}

    # 1) Saved preferences 2x base + 2x alt1 projected onto a v2 with only 2 copies ->
    # trims base first, preserving explicit 2x alt1.
    clamped = resolve_display_printings(
        version_cards={"OP01-016": 2},
        preferences={base.id: 2, alt1.id: 2},
        printings_by_card=printings,
    )
    assert [(a.printing.id if a.printing else None, a.quantity) for a in clamped["OP01-016"]] == [
        (alt1.id, 2)
    ]

    # 2) Excess across two alt arts trims descending source_printing_key after default.
    clamped_alts = resolve_display_printings(
        version_cards={"OP01-016": 2},
        preferences={alt1.id: 2, alt2.id: 2},
        printings_by_card=printings,
    )
    assert [
        (a.printing.id if a.printing else None, a.quantity) for a in clamped_alts["OP01-016"]
    ] == [(alt1.id, 2)]

    # 3) Shortfall merges into existing base row without duplicate printing_id.
    merged = resolve_display_printings(
        version_cards={"OP01-016": 4},
        preferences={base.id: 1, alt1.id: 1},
        printings_by_card=printings,
    )
    assert [(a.printing.id if a.printing else None, a.quantity) for a in merged["OP01-016"]] == [
        (base.id, 3),
        (alt1.id, 1),
    ]

    # 4) Missing printings returns printing=None card-only fallback.
    fallback = resolve_display_printings(
        version_cards={"OP05-999": 3},
        preferences={},
        printings_by_card={},
    )
    assert fallback["OP05-999"][0].printing is None
    assert fallback["OP05-999"][0].quantity == 3

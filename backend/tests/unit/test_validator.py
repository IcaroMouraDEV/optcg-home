"""Unit tests for three-tier dynamic deck legality validator."""

from datetime import UTC, datetime
from uuid import uuid4

from app.domain.models import (
    CardCategory,
    CardSnapshot,
    FormatRulesetSnapshot,
    ViolationCode,
    ViolationTier,
)
from app.domain.validator import validate_deck


def _make_card(
    card_id: str,
    category: CardCategory = CardCategory.CHARACTER,
    colors: tuple[str, ...] = ("Red",),
    block_icons: tuple[int, ...] = (2,),
    max_copies_override: int | None = None,
) -> CardSnapshot:
    return CardSnapshot(
        card_id=card_id,
        name=f"Card {card_id}",
        category=category,
        colors=colors,
        block_icons=block_icons,
        max_copies_override=max_copies_override,
    )


def _make_ruleset(
    format_code: str = "standard",
    allowed_block_icons: frozenset[int] | None = frozenset({2, 3, 4}),
    exempt: frozenset[str] = frozenset(),
    restrictions: dict[str, int] | None = None,
    pair_bans: tuple[tuple[str, str], ...] = (),
) -> FormatRulesetSnapshot:
    return FormatRulesetSnapshot(
        id=uuid4(),
        format_code=format_code,
        version_label="2026-04-01",
        effective_from=datetime(2026, 4, 1, tzinfo=UTC),
        allowed_block_icons=allowed_block_icons,
        rotation_exempt_card_ids=exempt,
        card_restrictions=restrictions or {},
        pair_bans=pair_bans,
    )


def _legal_50_card_setup() -> tuple[dict[str, int], dict[str, CardSnapshot]]:
    cards: dict[str, CardSnapshot] = {
        "OP05-001": _make_card("OP05-001", CardCategory.LEADER, ("Red", "Green"), (2,)),
    }
    quantities: dict[str, int] = {"OP05-001": 1}
    # 12 cards x 4 + 1 card x 2 = 50 main-deck cards
    for i in range(1, 13):
        cid = f"OP05-{i + 1:03d}"
        cards[cid] = _make_card(cid, CardCategory.CHARACTER, ("Red",), (2,))
        quantities[cid] = 4
    cards["OP05-020"] = _make_card("OP05-020", CardCategory.EVENT, ("Green",), (3,))
    quantities["OP05-020"] = 2
    return quantities, cards


def test_legal_deck_passes_all_tiers() -> None:
    quantities, cards = _legal_50_card_setup()
    ruleset = _make_ruleset()
    report = validate_deck(quantities, cards, "standard", ruleset)
    assert report.is_analysis_ready is True
    assert report.is_legal is True
    assert report.leader_count == 1
    assert report.main_deck_count == 50
    assert report.violations == ()


def test_structural_violations_leader_count_size_and_copy_limit() -> None:
    quantities, cards = _legal_50_card_setup()
    # Remove leader, make 2 leaders elsewhere, exceed copy limit, wrong deck size
    del quantities["OP05-001"]
    cards["OP05-060"] = _make_card("OP05-060", CardCategory.LEADER, ("Purple",), (2,))
    cards["OP05-061"] = _make_card("OP05-061", CardCategory.LEADER, ("Blue",), (2,))
    quantities["OP05-060"] = 2
    quantities["OP05-061"] = 1
    quantities["OP05-002"] = 5  # > 4 copies (makes main deck 51)

    report = validate_deck(quantities, cards, "standard", _make_ruleset())
    assert report.is_analysis_ready is False
    assert report.is_legal is False
    codes = [v.code for v in report.violations]
    assert ViolationCode.LEADER_COUNT_INVALID in codes
    assert ViolationCode.MAIN_DECK_SIZE_INVALID in codes
    assert codes.count(ViolationCode.COPY_LIMIT_EXCEEDED) == 2
    # Color mismatch is skipped when leader_count != 1
    assert ViolationCode.COLOR_MISMATCH not in codes

    leader_violation = next(
        v for v in report.violations if v.code == ViolationCode.LEADER_COUNT_INVALID
    )
    assert leader_violation.card_ids == ("OP05-060", "OP05-061")


def test_zero_leaders_emits_empty_card_ids() -> None:
    quantities, cards = _legal_50_card_setup()
    del quantities["OP05-001"]
    report = validate_deck(quantities, cards, "standard", _make_ruleset())
    leader_v = next(v for v in report.violations if v.code == ViolationCode.LEADER_COUNT_INVALID)
    assert leader_v.card_ids == ()
    assert leader_v.details == {"actual": 0, "expected": 1}


def test_unlimited_copy_cr_5_1_2_4_override_allowed() -> None:
    cards = {
        "OP05-001": _make_card("OP05-001", CardCategory.LEADER, ("Red",), (2,)),
        "OP01-075": _make_card(
            "OP01-075", CardCategory.CHARACTER, ("Red",), (2,), max_copies_override=50
        ),
    }
    quantities = {"OP05-001": 1, "OP01-075": 50}
    report = validate_deck(quantities, cards, "standard", _make_ruleset())
    assert report.is_analysis_ready is True
    assert report.is_legal is True


def test_color_mismatch_block_rotation_reprint_and_promo_fail_open() -> None:
    quantities, cards = _legal_50_card_setup()
    # Swap 4 cards for:
    # 1) Blue card (color mismatch)
    # 2) Rotated Block 1 only card
    # 3) Reprinted Block 1 + Block 3 card (legal via set intersection)
    # 4) Promo with empty block_icons (legal via fail-open Decision 1)
    # 5) Rotated Block 1 card listed in rotation_exempt_card_ids (legal via exemption)
    del quantities["OP05-002"]
    del quantities["OP05-003"]
    cards["OP05-040"] = _make_card("OP05-040", CardCategory.CHARACTER, ("Blue",), (2,))
    cards["OP01-010"] = _make_card("OP01-010", CardCategory.CHARACTER, ("Red",), (1,))
    cards["OP01-016"] = _make_card("OP01-016", CardCategory.CHARACTER, ("Red",), (1, 3))
    cards["P-001"] = _make_card("P-001", CardCategory.CHARACTER, ("Red",), ())
    cards["OP01-099"] = _make_card("OP01-099", CardCategory.CHARACTER, ("Red",), (1,))
    quantities["OP05-040"] = 2
    quantities["OP01-010"] = 2
    quantities["OP01-016"] = 2
    quantities["P-001"] = 1
    quantities["OP01-099"] = 1

    standard_ruleset = _make_ruleset(exempt=frozenset({"OP01-099"}))
    std_report = validate_deck(quantities, cards, "standard", standard_ruleset)
    assert std_report.is_analysis_ready is True
    assert std_report.is_legal is False
    assert [(v.code, v.card_ids) for v in std_report.violations] == [
        (ViolationCode.BLOCK_ROTATED, ("OP01-010",)),
        (ViolationCode.COLOR_MISMATCH, ("OP05-040",)),
    ]

    # Extra Regulation allows rotated blocks (allowed_block_icons=None)
    extra_ruleset = _make_ruleset(format_code="extra", allowed_block_icons=None)
    extra_report = validate_deck(quantities, cards, "extra", extra_ruleset)
    assert [(v.code, v.card_ids) for v in extra_report.violations] == [
        (ViolationCode.COLOR_MISMATCH, ("OP05-040",)),
    ]


def test_bans_restrictions_pair_bans_and_leader_rotation() -> None:
    quantities, cards = _legal_50_card_setup()
    # Make leader rotated + banned, restrict OP05-002 to 1, pair-ban Leader + OP05-003
    cards["OP05-001"] = _make_card("OP05-001", CardCategory.LEADER, ("Red", "Green"), (1,))
    ruleset = _make_ruleset(
        restrictions={"OP05-001": 0, "OP05-002": 1},
        pair_bans=(("OP05-001", "OP05-003"),),
    )
    report = validate_deck(quantities, cards, "standard", ruleset)
    assert report.is_legal is False
    assert [(v.code, v.card_ids) for v in report.violations] == [
        (ViolationCode.BLOCK_ROTATED, ("OP05-001",)),
        (ViolationCode.CARD_BANNED, ("OP05-001",)),
        (ViolationCode.CARD_RESTRICTED, ("OP05-002",)),
        (ViolationCode.PAIR_BANNED, ("OP05-001", "OP05-003")),
    ]


def test_missing_ruleset_emits_format_ruleset_missing() -> None:
    quantities, cards = _legal_50_card_setup()
    report = validate_deck(quantities, cards, "standard", None)
    assert report.is_analysis_ready is True
    assert report.is_legal is False
    assert report.ruleset_id is None
    assert len(report.violations) == 1
    assert report.violations[0].code == ViolationCode.FORMAT_RULESET_MISSING
    assert report.violations[0].tier == ViolationTier.FORMAT

"""Pure-Python three-tier dynamic deck legality validator."""

from collections.abc import Mapping

from app.domain.models import (
    CardCategory,
    CardSnapshot,
    FormatRulesetSnapshot,
    ValidationReport,
    ValidationViolation,
    ViolationCode,
    ViolationTier,
)

DEFAULT_MAX_COPIES = 4
EXPECTED_LEADER_COUNT = 1
EXPECTED_MAIN_DECK_SIZE = 50

_TIER_SORT_ORDER: dict[ViolationTier, int] = {
    ViolationTier.PARSE: 0,
    ViolationTier.STRUCTURAL: 1,
    ViolationTier.FORMAT: 2,
}


def validate_deck(
    card_quantities: Mapping[str, int],
    cards_by_id: Mapping[str, CardSnapshot],
    format_code: str,
    ruleset: FormatRulesetSnapshot | None,
) -> ValidationReport:
    """Evaluate Tier 2 (structural integrity) and Tier 3 (dynamic format legality)."""
    tier2_violations: list[ValidationViolation] = []
    tier3_violations: list[ValidationViolation] = []

    leader_ids: list[str] = []
    leader_count = 0
    main_deck_count = 0

    for card_id in sorted(card_quantities):
        qty = card_quantities[card_id]
        card = cards_by_id[card_id]
        if card.category == CardCategory.LEADER:
            leader_ids.append(card_id)
            leader_count += qty
            if qty > 1:
                tier2_violations.append(
                    ValidationViolation(
                        code=ViolationCode.COPY_LIMIT_EXCEEDED,
                        tier=ViolationTier.STRUCTURAL,
                        message=f"Leader {card_id} has {qty} copies (maximum allowed: 1).",
                        card_ids=(card_id,),
                        details={"actual": qty, "limit": 1},
                    )
                )
        else:
            main_deck_count += qty
            limit = (
                card.max_copies_override
                if card.max_copies_override is not None
                else (DEFAULT_MAX_COPIES)
            )
            if qty > limit:
                tier2_violations.append(
                    ValidationViolation(
                        code=ViolationCode.COPY_LIMIT_EXCEEDED,
                        tier=ViolationTier.STRUCTURAL,
                        message=f"{card_id} has {qty} copies (maximum allowed: {limit}).",
                        card_ids=(card_id,),
                        details={"actual": qty, "limit": limit},
                    )
                )

    if leader_count != EXPECTED_LEADER_COUNT:
        tier2_violations.append(
            ValidationViolation(
                code=ViolationCode.LEADER_COUNT_INVALID,
                tier=ViolationTier.STRUCTURAL,
                message=(
                    f"Deck must contain exactly {EXPECTED_LEADER_COUNT} Leader "
                    f"(found {leader_count})."
                ),
                card_ids=tuple(sorted(leader_ids)) if leader_count > 1 else (),
                details={"actual": leader_count, "expected": EXPECTED_LEADER_COUNT},
            )
        )

    if main_deck_count != EXPECTED_MAIN_DECK_SIZE:
        tier2_violations.append(
            ValidationViolation(
                code=ViolationCode.MAIN_DECK_SIZE_INVALID,
                tier=ViolationTier.STRUCTURAL,
                message=(
                    f"Main deck must contain exactly {EXPECTED_MAIN_DECK_SIZE} cards "
                    f"(found {main_deck_count})."
                ),
                card_ids=(),
                details={"actual": main_deck_count, "expected": EXPECTED_MAIN_DECK_SIZE},
            )
        )

    is_analysis_ready = len(tier2_violations) == 0

    if ruleset is None:
        tier3_violations.append(
            ValidationViolation(
                code=ViolationCode.FORMAT_RULESET_MISSING,
                tier=ViolationTier.FORMAT,
                message=f"No active ruleset loaded for format '{format_code}'.",
                card_ids=(),
                details={"format_code": format_code},
            )
        )
    else:
        leader_colors: set[str] | None = None
        if leader_count == EXPECTED_LEADER_COUNT and len(leader_ids) == 1:
            leader_colors = set(cards_by_id[leader_ids[0]].colors)

        present_card_ids = set(card_quantities.keys())

        for card_id in sorted(card_quantities):
            qty = card_quantities[card_id]
            card = cards_by_id[card_id]

            # Color compatibility applies to main-deck cards when exactly 1 Leader is present.
            if (
                leader_colors is not None
                and card.category != CardCategory.LEADER
                and (not card.colors or not set(card.colors).issubset(leader_colors))
            ):
                tier3_violations.append(
                    ValidationViolation(
                        code=ViolationCode.COLOR_MISMATCH,
                        tier=ViolationTier.FORMAT,
                        message=(
                            f"{card_id} colors ({', '.join(card.colors)}) are not compatible "
                            f"with Leader colors ({', '.join(sorted(leader_colors))})."
                        ),
                        card_ids=(card_id,),
                        details={
                            "card_colors": list(card.colors),
                            "leader_colors": sorted(leader_colors),
                        },
                    )
                )

            # Block rotation applies to both Leaders and main-deck cards (fail-open on empty).
            if (
                ruleset.allowed_block_icons is not None
                and card.block_icons
                and card_id not in ruleset.rotation_exempt_card_ids
                and not any(block in ruleset.allowed_block_icons for block in card.block_icons)
            ):
                allowed_sorted = sorted(ruleset.allowed_block_icons)
                tier3_violations.append(
                    ValidationViolation(
                        code=ViolationCode.BLOCK_ROTATED,
                        tier=ViolationTier.FORMAT,
                        message=(
                            f"{card_id} (block icons {list(card.block_icons)}) is rotated out "
                            f"of {format_code} (allowed: {allowed_sorted})."
                        ),
                        card_ids=(card_id,),
                        details={
                            "card_block_icons": list(card.block_icons),
                            "allowed_block_icons": allowed_sorted,
                        },
                    )
                )

            # Banlist and copy restrictions apply to both Leaders and main-deck cards.
            restriction_max = ruleset.card_restrictions.get(card_id)
            if restriction_max is not None:
                if restriction_max == 0:
                    tier3_violations.append(
                        ValidationViolation(
                            code=ViolationCode.CARD_BANNED,
                            tier=ViolationTier.FORMAT,
                            message=f"{card_id} is banned in {format_code}.",
                            card_ids=(card_id,),
                            details={"max_copies": 0},
                        )
                    )
                elif qty > restriction_max:
                    tier3_violations.append(
                        ValidationViolation(
                            code=ViolationCode.CARD_RESTRICTED,
                            tier=ViolationTier.FORMAT,
                            message=(
                                f"{card_id} is restricted to {restriction_max} copy(ies) "
                                f"in {format_code} (found {qty})."
                            ),
                            card_ids=(card_id,),
                            details={"actual": qty, "max_copies": restriction_max},
                        )
                    )

        # Pair bans evaluate across Leader + main deck combined.
        for card_a, card_b in sorted(ruleset.pair_bans):
            if card_a in present_card_ids and card_b in present_card_ids:
                pair_sorted = tuple(sorted((card_a, card_b)))
                tier3_violations.append(
                    ValidationViolation(
                        code=ViolationCode.PAIR_BANNED,
                        tier=ViolationTier.FORMAT,
                        message=(
                            f"Pair {pair_sorted[0]} + {pair_sorted[1]} cannot be played together "
                            f"in {format_code}."
                        ),
                        card_ids=pair_sorted,
                        details={"pair": list(pair_sorted)},
                    )
                )

    all_violations = sorted(
        [*tier2_violations, *tier3_violations],
        key=lambda v: (_TIER_SORT_ORDER[v.tier], v.code.value, v.card_ids),
    )
    is_legal = is_analysis_ready and len(tier3_violations) == 0

    return ValidationReport(
        format_code=format_code,
        ruleset_id=ruleset.id if ruleset is not None else None,
        ruleset_version_label=ruleset.version_label if ruleset is not None else None,
        is_analysis_ready=is_analysis_ready,
        is_legal=is_legal,
        leader_count=leader_count,
        main_deck_count=main_deck_count,
        violations=tuple(all_violations),
    )

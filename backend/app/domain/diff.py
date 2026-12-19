"""Pure-Python mechanical deck version diff calculator."""

from collections.abc import Mapping

from app.domain.models import DiffChange, DiffEntry, MechanicalDiff


def diff_deck_versions(
    from_version: int,
    to_version: int,
    from_cards: Mapping[str, int],
    to_cards: Mapping[str, int],
) -> MechanicalDiff:
    """Compute deterministic canonical card quantity deltas between two DeckVersions."""
    added: list[DiffEntry] = []
    removed: list[DiffEntry] = []
    changed: list[DiffChange] = []

    all_card_ids = sorted(set(from_cards.keys()) | set(to_cards.keys()))
    for card_id in all_card_ids:
        old_qty = from_cards.get(card_id, 0)
        new_qty = to_cards.get(card_id, 0)
        if old_qty == new_qty:
            continue
        if old_qty == 0:
            added.append(DiffEntry(card_id=card_id, quantity=new_qty))
        elif new_qty == 0:
            removed.append(DiffEntry(card_id=card_id, quantity=old_qty))
        else:
            changed.append(
                DiffChange(
                    card_id=card_id,
                    from_quantity=old_qty,
                    to_quantity=new_qty,
                    delta=new_qty - old_qty,
                )
            )

    return MechanicalDiff(
        from_version=from_version,
        to_version=to_version,
        added=tuple(added),
        removed=tuple(removed),
        changed=tuple(changed),
    )

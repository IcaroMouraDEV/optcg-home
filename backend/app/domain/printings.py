"""Pure-Python default printing selection and read-time artwork projection."""

from collections.abc import Mapping, Sequence
from uuid import UUID

from app.domain.models import DisplayPrintingAllocation, PrintingSnapshot


def _base_sort_key(card_id: str, printing: PrintingSnapshot) -> tuple[int, int, str, str, str]:
    origin_set = card_id.split("-", maxsplit=1)[0]
    exact_origin = 0 if (printing.raw_card_id == card_id and printing.set_code == origin_set) else 1
    exact_raw = 0 if printing.raw_card_id == card_id else 1
    return (
        exact_origin,
        exact_raw,
        printing.pack_id,
        printing.raw_card_id,
        printing.source_printing_key,
    )


def select_default_printing(
    card_id: str,
    printings: Sequence[PrintingSnapshot],
) -> PrintingSnapshot | None:
    """Deterministically select the default ('base') printing for a canonical card."""
    if not printings:
        return None
    active = [p for p in printings if p.is_active]
    candidates = active if active else list(printings)
    return min(candidates, key=lambda p: _base_sort_key(card_id, p))


def resolve_display_printings(
    version_cards: Mapping[str, int],
    preferences: Mapping[UUID, int],
    printings_by_card: Mapping[str, Sequence[PrintingSnapshot]],
) -> dict[str, list[DisplayPrintingAllocation]]:
    """Project deck-scoped printing preferences onto a DeckVersion without mutating stored rows."""
    resolved: dict[str, list[DisplayPrintingAllocation]] = {}

    for card_id, version_qty in version_cards.items():
        if version_qty <= 0:
            continue

        all_printings = list(printings_by_card.get(card_id, ()))
        if not all_printings:
            resolved[card_id] = [DisplayPrintingAllocation(printing=None, quantity=version_qty)]
            continue

        default_printing = select_default_printing(card_id, all_printings)
        assert default_printing is not None

        # Collect saved preferences belonging to this card_id.
        allocations: dict[UUID, tuple[PrintingSnapshot, int]] = {}
        for printing in all_printings:
            pref_qty = preferences.get(printing.id, 0)
            if pref_qty > 0:
                allocations[printing.id] = (printing, pref_qty)

        total_allocated = sum(qty for _, qty in allocations.values())

        # Clamp non-mutatingly if saved preferences exceed this version's quantity.
        # Trim the default printing first so explicit alternate-art choices survive cuts.
        if total_allocated > version_qty:
            excess = total_allocated - version_qty
            trim_order = sorted(
                allocations.values(),
                key=lambda item: (
                    0 if item[0].id == default_printing.id else 1,
                    item[0].source_printing_key,
                ),
            )
            # Keep default first (0), then descending source_printing_key for non-default rows.
            default_items = [item for item in trim_order if item[0].id == default_printing.id]
            non_default_items = sorted(
                [item for item in trim_order if item[0].id != default_printing.id],
                key=lambda item: item[0].source_printing_key,
                reverse=True,
            )
            for printing, qty in [*default_items, *non_default_items]:
                if excess <= 0:
                    break
                cut = min(qty, excess)
                remaining = qty - cut
                excess -= cut
                if remaining > 0:
                    allocations[printing.id] = (printing, remaining)
                else:
                    del allocations[printing.id]

            total_allocated = sum(qty for _, qty in allocations.values())

        # Fill any unallocated shortfall using the default printing (merging without duplicates).
        shortfall = version_qty - total_allocated
        if shortfall > 0:
            if default_printing.id in allocations:
                existing_printing, existing_qty = allocations[default_printing.id]
                allocations[default_printing.id] = (existing_printing, existing_qty + shortfall)
            else:
                allocations[default_printing.id] = (default_printing, shortfall)

        # Deterministic output order: default printing first, then source_printing_key ascending.
        ordered_items = sorted(
            allocations.values(),
            key=lambda item: (
                0 if item[0].id == default_printing.id else 1,
                item[0].source_printing_key,
            ),
        )
        resolved[card_id] = [
            DisplayPrintingAllocation(printing=printing, quantity=qty)
            for printing, qty in ordered_items
        ]

    return resolved

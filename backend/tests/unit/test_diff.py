"""Unit tests for canonical mechanical deck version diffs."""

from app.domain.diff import diff_deck_versions
from app.domain.models import DiffChange, DiffEntry


def test_diff_added_removed_changed_and_identical() -> None:
    v1 = {"OP05-001": 1, "OP01-016": 4, "OP01-025": 4}
    v2 = {"OP05-001": 1, "OP01-016": 2, "OP05-067": 2}

    diff = diff_deck_versions(1, 2, v1, v2)
    assert diff.from_version == 1
    assert diff.to_version == 2
    assert diff.added == (DiffEntry(card_id="OP05-067", quantity=2),)
    assert diff.removed == (DiffEntry(card_id="OP01-025", quantity=4),)
    assert diff.changed == (
        DiffChange(card_id="OP01-016", from_quantity=4, to_quantity=2, delta=-2),
    )

    same = diff_deck_versions(1, 1, v1, v1)
    assert same.added == ()
    assert same.removed == ()
    assert same.changed == ()

    reverse = diff_deck_versions(2, 1, v2, v1)
    assert reverse.added == (DiffEntry(card_id="OP01-025", quantity=4),)
    assert reverse.removed == (DiffEntry(card_id="OP05-067", quantity=2),)
    assert reverse.changed == (
        DiffChange(card_id="OP01-016", from_quantity=2, to_quantity=4, delta=2),
    )

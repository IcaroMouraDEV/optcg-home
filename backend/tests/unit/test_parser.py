"""Unit tests for OPTCGSim/Egman decklist parser and canonical exporter."""

from app.domain.models import CardCategory, ViolationCode
from app.domain.parser import (
    MAX_INPUT_BYTES,
    MAX_NON_EMPTY_LINES,
    export_canonical_decklist,
    parse_decklist,
)


def test_parse_canonical_and_community_variations() -> None:
    raw = (
        "\ufeff"
        "# My Zoro Deck\r\n"
        "// Exported from OPTCGSim\r\n"
        "Leader (1):\r\n"
        "  1xop01-001 Roronoa Zoro  \r\n"
        "\r\n"
        "Characters (8):\r\n"
        "4 OP01-016 Nami\r\n"
        "2x OP01-025\r\n"
        "2Xop01-025 Roronoa Zoro\r\n"
        "Events:\r\n"
        "4xST01-015\r\n"
        "Stages:\r\n"
        "2xEB01-012\r\n"
        "DON!! (10)\r\n"
        "4xP-001\r\n"
    )
    result = parse_decklist(raw)
    assert result.is_valid
    assert result.errors == []
    assert result.card_quantities == {
        "OP01-001": 1,
        "OP01-016": 4,
        "OP01-025": 4,
        "ST01-015": 4,
        "EB01-012": 2,
        "P-001": 4,
    }
    assert result.card_line_numbers["OP01-025"] == [8, 9]


def test_parse_collects_all_syntax_and_quantity_errors() -> None:
    raw = "1xOP01-001\n0xOP01-016\n-2xOP01-025\n51xOP01-013\n4xOP05-11\ngarbage line\n"
    result = parse_decklist(raw)
    assert not result.is_valid
    assert result.card_quantities == {"OP01-001": 1}
    assert [(err.line_number, err.code) for err in result.errors] == [
        (2, ViolationCode.INVALID_QUANTITY),
        (3, ViolationCode.INVALID_QUANTITY),
        (4, ViolationCode.INVALID_QUANTITY),
        (5, ViolationCode.INVALID_SYNTAX),
        (6, ViolationCode.INVALID_SYNTAX),
    ]


def test_parse_merged_duplicate_quantity_above_50_fails_tier1() -> None:
    raw = "30xOP01-016\n25xOP01-016\n"
    result = parse_decklist(raw)
    assert not result.is_valid
    assert result.card_quantities == {}
    assert len(result.errors) == 1
    assert result.errors[0].code == ViolationCode.INVALID_QUANTITY
    assert result.errors[0].line_number == 2


def test_parse_empty_decklist_and_suppression_when_errors_exist() -> None:
    empty_res = parse_decklist("  \n# only comments\nLeader:\n")
    assert not empty_res.is_valid
    assert len(empty_res.errors) == 1
    assert empty_res.errors[0].code == ViolationCode.EMPTY_DECKLIST
    assert empty_res.errors[0].line_number is None
    assert empty_res.errors[0].raw_line == ""

    only_bad = parse_decklist("not a valid card line\n")
    assert [err.code for err in only_bad.errors] == [ViolationCode.INVALID_SYNTAX]


def test_parse_enforces_byte_and_line_caps() -> None:
    oversized = "4xOP01-016\n" * (MAX_INPUT_BYTES // 10 + 10)
    byte_res = parse_decklist(oversized)
    assert not byte_res.is_valid
    assert byte_res.errors[0].code == ViolationCode.INPUT_TOO_LARGE
    assert byte_res.errors[0].line_number is None
    assert byte_res.errors[0].raw_line == ""

    too_many_lines = "\n".join(f"1xOP01-{i:03d}" for i in range(1, MAX_NON_EMPTY_LINES + 2))
    line_res = parse_decklist(too_many_lines)
    assert not line_res.is_valid
    assert line_res.errors[0].code == ViolationCode.LINE_LIMIT_EXCEEDED
    assert line_res.errors[0].line_number == MAX_NON_EMPTY_LINES + 1


def test_export_canonical_round_trip_leaders_first_sorted() -> None:
    entries = {
        "ST01-015": 4,
        "OP01-016": 4,
        "OP05-060": 1,
        "EB01-012": 2,
    }
    categories = {
        "OP05-060": CardCategory.LEADER,
        "OP01-016": CardCategory.CHARACTER,
        "ST01-015": CardCategory.EVENT,
        "EB01-012": CardCategory.STAGE,
    }
    exported = export_canonical_decklist(entries, categories)
    assert exported == "1xOP05-060\n2xEB01-012\n4xOP01-016\n4xST01-015"
    assert not exported.endswith("\n")

    reparsed = parse_decklist(exported)
    assert reparsed.is_valid
    assert reparsed.card_quantities == entries

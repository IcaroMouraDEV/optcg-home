"""OPTCGSim / Egman decklist text parser and deterministic canonical exporter."""

import re
from collections.abc import Mapping

from app.domain.models import CardCategory, ParseError, ParseResult, ViolationCode

MAX_INPUT_BYTES = 65_536
MAX_NON_EMPTY_LINES = 500
MAX_CARD_QUANTITY = 50

CANONICAL_CARD_ID_RE = re.compile(r"^[A-Z]+[0-9]*-[0-9]{3}$")

SECTION_HEADER_RE = re.compile(
    r"^(?:Leader|Characters?|Events?|Stages?|DON!!)(?:\s*\(\d+\))?:?$",
    re.IGNORECASE,
)

# Accepts: 4xOP01-016, 4x OP01-016, 4 OP01-016, plus optional trailing card name text.
CARD_LINE_RE = re.compile(
    r"^(?P<qty>-?\d+)(?:\s*[xX]\s*|\s+)(?P<card_id>[A-Za-z]+[0-9]*-[0-9]{3})(?:\s+.*)?$"
)


def parse_decklist(raw_text: str) -> ParseResult:
    """Parse raw OPTCGSim/Egman decklist text into canonical (card_id -> quantity) counts."""
    if len(raw_text.encode("utf-8")) > MAX_INPUT_BYTES:
        return ParseResult(
            card_quantities={},
            card_line_numbers={},
            card_raw_lines={},
            errors=[
                ParseError(
                    line_number=None,
                    raw_line="",
                    code=ViolationCode.INPUT_TOO_LARGE,
                    message=f"Decklist exceeds maximum size of {MAX_INPUT_BYTES} bytes.",
                )
            ],
        )

    normalized = raw_text.removeprefix("\ufeff").replace("\r\n", "\n").replace("\r", "\n")
    lines = normalized.split("\n")

    card_quantities: dict[str, int] = {}
    card_line_numbers: dict[str, list[int]] = {}
    card_raw_lines: dict[str, list[str]] = {}
    errors: list[ParseError] = []
    non_empty_count = 0

    for line_number, original_line in enumerate(lines, start=1):
        stripped = original_line.strip()
        if not stripped:
            continue

        non_empty_count += 1
        if non_empty_count > MAX_NON_EMPTY_LINES:
            return ParseResult(
                card_quantities={},
                card_line_numbers={},
                card_raw_lines={},
                errors=[
                    ParseError(
                        line_number=line_number,
                        raw_line=stripped,
                        code=ViolationCode.LINE_LIMIT_EXCEEDED,
                        message=(
                            f"Decklist exceeds maximum of {MAX_NON_EMPTY_LINES} non-empty lines."
                        ),
                    )
                ],
            )

        if stripped.startswith("#") or stripped.startswith("//"):
            continue

        if SECTION_HEADER_RE.match(stripped):
            continue

        match = CARD_LINE_RE.match(stripped)
        if match is None:
            errors.append(
                ParseError(
                    line_number=line_number,
                    raw_line=stripped,
                    code=ViolationCode.INVALID_SYNTAX,
                    message=f"Line {line_number}: unrecognized decklist line syntax.",
                )
            )
            continue

        qty = int(match.group("qty"))
        card_id = match.group("card_id").upper()

        if qty <= 0 or qty > MAX_CARD_QUANTITY:
            errors.append(
                ParseError(
                    line_number=line_number,
                    raw_line=stripped,
                    code=ViolationCode.INVALID_QUANTITY,
                    message=(
                        f"Line {line_number}: quantity {qty} for {card_id} must be between "
                        f"1 and {MAX_CARD_QUANTITY}."
                    ),
                )
            )
            continue

        card_quantities[card_id] = card_quantities.get(card_id, 0) + qty
        card_line_numbers.setdefault(card_id, []).append(line_number)
        card_raw_lines.setdefault(card_id, []).append(stripped)

    # Enforce post-merge <= 50 cap so exported canonical text always round-trips cleanly.
    for card_id, total_qty in list(card_quantities.items()):
        if total_qty > MAX_CARD_QUANTITY:
            last_line = card_line_numbers[card_id][-1]
            last_raw = card_raw_lines[card_id][-1]
            errors.append(
                ParseError(
                    line_number=last_line,
                    raw_line=last_raw,
                    code=ViolationCode.INVALID_QUANTITY,
                    message=(
                        f"Line {last_line}: combined quantity {total_qty} for {card_id} "
                        f"exceeds maximum of {MAX_CARD_QUANTITY}."
                    ),
                )
            )
            del card_quantities[card_id]

    if not card_quantities and not errors:
        errors.append(
            ParseError(
                line_number=None,
                raw_line="",
                code=ViolationCode.EMPTY_DECKLIST,
                message="Decklist contains no card entries.",
            )
        )

    return ParseResult(
        card_quantities=card_quantities,
        card_line_numbers=card_line_numbers,
        card_raw_lines=card_raw_lines,
        errors=errors,
    )


def export_canonical_decklist(
    entries: Mapping[str, int],
    categories: Mapping[str, CardCategory],
) -> str:
    """Export canonical (card_id -> quantity) entries as deterministic OPTCGSim text."""
    leaders = sorted(
        card_id
        for card_id, qty in entries.items()
        if qty > 0 and categories.get(card_id) == CardCategory.LEADER
    )
    main_deck = sorted(
        card_id
        for card_id, qty in entries.items()
        if qty > 0 and categories.get(card_id) != CardCategory.LEADER
    )
    ordered = [*leaders, *main_deck]
    return "\n".join(f"{entries[card_id]}x{card_id}" for card_id in ordered)

"""buhbbl/punk-records single-archive and local-directory catalog loader."""

import io
import json
import tarfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib.parse import urlparse
from uuid import uuid4

import httpx
from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.domain.models import CardCategory, PrintingSnapshot
from app.domain.parser import CANONICAL_CARD_ID_RE
from app.domain.printings import select_default_printing

CR_5_1_2_4_PHRASE = "you may have any number of this card in your deck"
VALID_CATEGORIES = {cat.value for cat in CardCategory}


class PunkRecordsError(RuntimeError):
    """Raised when upstream punk-records data cannot be fetched or validated."""


class RawPackTitleParts(BaseModel):
    """Title metadata on an upstream punk-records pack entry."""

    model_config = ConfigDict(extra="ignore")

    prefix: str | None = None
    title: str | None = None
    label: str | None = None


class RawPack(BaseModel):
    """Upstream punk-records english/packs.json item."""

    model_config = ConfigDict(extra="ignore")

    id: str
    raw_title: str = ""
    title_parts: RawPackTitleParts = Field(default_factory=RawPackTitleParts)

    @field_validator("id", mode="before")
    @classmethod
    def _coerce_id(cls, value: Any) -> str:
        return str(value).strip()


class RawCard(BaseModel):
    """Upstream punk-records english/cards/{pack_id}.json item."""

    model_config = ConfigDict(extra="ignore")

    id: str
    pack_id: str | None = None
    name: str
    category: str
    colors: list[str] = Field(default_factory=list)
    cost: int | str | None = None
    power: int | str | None = None
    counter: int | str | None = None
    attributes: list[str] = Field(default_factory=list)
    types: list[str] = Field(default_factory=list)
    trigger: str | None = None
    effect: str | None = None
    rarity: str | None = None
    block_number: int | str | None = None
    img_full_url: str | None = None
    img_url: str | None = None

    @field_validator("pack_id", mode="before")
    @classmethod
    def _coerce_pack_id(cls, value: Any) -> str | None:
        if value is None:
            return None
        text = str(value).strip()
        return text or None


@dataclass(frozen=True)
class NormalizedSet:
    """Normalized Set record ready for DB upsert."""

    code: str
    name: str


@dataclass(frozen=True)
class NormalizedCard:
    """Normalized canonical Card record ready for DB upsert."""

    card_id: str
    name: str
    category: str
    colors: list[str]
    cost: int | None
    power: int | None
    counter: int | None
    life: int | None
    attributes: list[str]
    types: list[str]
    trigger_text: str | None
    effect_text: str | None
    block_icons: list[int]
    max_copies_override: int | None


@dataclass(frozen=True)
class NormalizedPrinting:
    """Normalized CardPrinting record ready for DB upsert."""

    card_id: str
    set_code: str
    source_printing_key: str
    raw_card_id: str
    pack_id: str
    rarity: str | None
    block_icon: int | None
    image_url: str | None


@dataclass(frozen=True)
class ParsedCatalogSnapshot:
    """Complete in-memory validated catalog snapshot from punk-records."""

    source_ref: str
    upstream_revision: str | None
    sets: dict[str, NormalizedSet]
    cards: dict[str, NormalizedCard]
    printings: dict[str, NormalizedPrinting]
    warnings: list[str]


def _clean_optional_text(value: str | None) -> str | None:
    if value is None:
        return None
    stripped = value.strip()
    if not stripped or stripped == "-":
        return None
    return stripped


def _parse_optional_int(value: int | str | None) -> int | None:
    if value is None:
        return None
    if isinstance(value, bool):
        raise ValueError(f"Boolean is not a valid integer stat: {value!r}")
    if isinstance(value, int):
        return value
    stripped = value.strip()
    if not stripped or stripped == "-":
        return None
    return int(stripped)


def _clean_string_list(values: list[str]) -> list[str]:
    cleaned: list[str] = []
    seen: set[str] = set()
    for item in values:
        val = item.strip()
        if not val or val == "-" or val in seen:
            continue
        seen.add(val)
        cleaned.append(val)
    return sorted(cleaned)


def _validate_image_url(
    raw_url: str | None,
    allowed_hosts: set[str],
    printing_key: str,
    warnings: list[str],
) -> str | None:
    cleaned = _clean_optional_text(raw_url)
    if cleaned is None:
        return None
    parsed = urlparse(cleaned)
    hostname = (parsed.hostname or "").lower()
    if parsed.scheme != "https" or hostname not in allowed_hosts:
        warnings.append(
            f"Rejected image_url for {printing_key}: scheme={parsed.scheme!r}, host={hostname!r}"
        )
        return None
    return cleaned


def _resolve_set_code_and_name(pack: RawPack) -> tuple[str, str]:
    raw_title = pack.raw_title.strip()
    if pack.id == "569901" or "promo" in raw_title.lower():
        return ("P", "Promos")
    label = _clean_optional_text(pack.title_parts.label)
    code = label.replace("-", "").upper() if label else pack.id
    title = _clean_optional_text(pack.title_parts.title) or raw_title or code
    return (code, title)


def _parse_packs_payload(loaded: Any, source_label: str) -> list[dict[str, Any]]:
    """Accept both punk-records v2.0 dict-keyed packs.json and legacy list-formatted packs.json."""
    if isinstance(loaded, list):
        return loaded
    if isinstance(loaded, dict):
        items: list[dict[str, Any]] = []
        for pack_id, entry in loaded.items():
            if not isinstance(entry, dict):
                raise PunkRecordsError(
                    f"Expected {source_label} entry for pack {pack_id!r} to be a JSON object."
                )
            item = dict(entry)
            item.setdefault("id", str(pack_id))
            items.append(item)
        return items
    raise PunkRecordsError(f"Expected {source_label} to be a JSON object or array.")


def _extract_raw_from_source_dir(
    source_dir: Path,
) -> tuple[list[dict[str, Any]], dict[str, list[dict[str, Any]]]]:
    base = source_dir
    if not (base / "packs.json").is_file() and (base / "english" / "packs.json").is_file():
        base = base / "english"

    packs_path = base / "packs.json"
    data_dir = base / "data"
    cards_dir = base / "cards"
    if not packs_path.is_file() or (not data_dir.is_dir() and not cards_dir.is_dir()):
        raise PunkRecordsError(
            f"Expected packs.json and data/ or cards/ directory under {source_dir} "
            f"(or {source_dir}/english)"
        )

    packs_data = _parse_packs_payload(
        json.loads(packs_path.read_text(encoding="utf-8")),
        "packs.json",
    )

    cards_by_pack: dict[str, list[dict[str, Any]]] = {}
    pack_array_dir = data_dir if data_dir.is_dir() and any(data_dir.glob("*.json")) else cards_dir
    if pack_array_dir.is_dir():
        for card_file in sorted(pack_array_dir.glob("*.json")):
            pack_cards = json.loads(card_file.read_text(encoding="utf-8"))
            if not isinstance(pack_cards, list):
                raise PunkRecordsError(f"Expected {card_file.name} to be a JSON array.")
            cards_by_pack[card_file.stem] = pack_cards

    if not cards_by_pack and cards_dir.is_dir():
        for pack_subdir in sorted(p for p in cards_dir.iterdir() if p.is_dir()):
            pack_cards: list[dict[str, Any]] = []
            for card_file in sorted(pack_subdir.glob("*.json")):
                card_obj = json.loads(card_file.read_text(encoding="utf-8"))
                if not isinstance(card_obj, dict):
                    raise PunkRecordsError(f"Expected {card_file.name} to be a JSON object.")
                pack_cards.append(card_obj)
            if pack_cards:
                cards_by_pack[pack_subdir.name] = pack_cards

    return packs_data, cards_by_pack


def _extract_raw_from_tarball(
    archive_bytes: bytes,
) -> tuple[list[dict[str, Any]], dict[str, list[dict[str, Any]]]]:
    packs_data: list[dict[str, Any]] | None = None
    data_pack_cards: dict[str, list[dict[str, Any]]] = {}
    legacy_pack_cards: dict[str, list[dict[str, Any]]] = {}
    split_pack_cards: dict[str, list[dict[str, Any]]] = {}

    try:
        with tarfile.open(fileobj=io.BytesIO(archive_bytes), mode="r:gz") as tar:
            english_members: list[tuple[tuple[str, ...], tarfile.TarInfo]] = []
            has_data_pack_arrays = False
            for member in tar.getmembers():
                if not member.isfile():
                    continue
                parts = Path(member.name).parts
                if len(parts) < 3 or parts[1] != "english":
                    continue
                rel_parts = parts[2:]
                english_members.append((rel_parts, member))
                if (
                    len(rel_parts) == 2
                    and rel_parts[0] == "data"
                    and rel_parts[1].endswith(".json")
                ):
                    has_data_pack_arrays = True

            for rel_parts, member in english_members:
                if rel_parts == ("packs.json",):
                    extracted = tar.extractfile(member)
                    if extracted is not None:
                        loaded = json.loads(extracted.read().decode("utf-8"))
                        packs_data = _parse_packs_payload(loaded, "english/packs.json")
                elif (
                    len(rel_parts) == 2
                    and rel_parts[0] == "data"
                    and rel_parts[1].endswith(".json")
                ):
                    extracted = tar.extractfile(member)
                    if extracted is not None:
                        loaded = json.loads(extracted.read().decode("utf-8"))
                        if not isinstance(loaded, list):
                            raise PunkRecordsError(
                                f"Expected english/data/{rel_parts[1]} to be a JSON array."
                            )
                        data_pack_cards[Path(rel_parts[1]).stem] = loaded
                elif (
                    not has_data_pack_arrays
                    and len(rel_parts) == 2
                    and rel_parts[0] == "cards"
                    and rel_parts[1].endswith(".json")
                ):
                    extracted = tar.extractfile(member)
                    if extracted is not None:
                        loaded = json.loads(extracted.read().decode("utf-8"))
                        if not isinstance(loaded, list):
                            raise PunkRecordsError(
                                f"Expected english/cards/{rel_parts[1]} to be a JSON array."
                            )
                        legacy_pack_cards[Path(rel_parts[1]).stem] = loaded
                elif (
                    not has_data_pack_arrays
                    and len(rel_parts) == 3
                    and rel_parts[0] == "cards"
                    and rel_parts[2].endswith(".json")
                ):
                    extracted = tar.extractfile(member)
                    if extracted is not None:
                        loaded = json.loads(extracted.read().decode("utf-8"))
                        if isinstance(loaded, dict):
                            split_pack_cards.setdefault(rel_parts[1], []).append(loaded)
    except tarfile.TarError as exc:
        raise PunkRecordsError(f"Failed to read punk-records tar.gz archive: {exc}") from exc

    if packs_data is None:
        raise PunkRecordsError("Archive did not contain */english/packs.json.")

    cards_by_pack = data_pack_cards or legacy_pack_cards or split_pack_cards
    return packs_data, cards_by_pack


def _normalize_catalog(
    raw_packs_data: list[dict[str, Any]],
    raw_cards_by_pack: dict[str, list[dict[str, Any]]],
    *,
    source_ref: str,
    upstream_revision: str | None,
    allowed_image_hosts: list[str],
) -> ParsedCatalogSnapshot:
    allowed_hosts = {host.lower() for host in allowed_image_hosts}
    warnings: list[str] = []

    packs = [RawPack.model_validate(item) for item in raw_packs_data]
    packs.sort(key=lambda p: p.id)

    pack_to_set_code: dict[str, str] = {}
    sets: dict[str, NormalizedSet] = {}
    for pack in packs:
        set_code, set_name = _resolve_set_code_and_name(pack)
        pack_to_set_code[pack.id] = set_code
        if set_code not in sets:
            sets[set_code] = NormalizedSet(code=set_code, name=set_name)

    printings: dict[str, NormalizedPrinting] = {}
    raw_entries_by_card: dict[str, list[tuple[NormalizedPrinting, RawCard]]] = {}

    for pack_id in sorted(raw_cards_by_pack):
        set_code = pack_to_set_code.get(pack_id)
        if set_code is None:
            set_code = pack_id
            sets.setdefault(set_code, NormalizedSet(code=set_code, name=set_code))

        for raw_item in raw_cards_by_pack[pack_id]:
            raw_card = RawCard.model_validate(raw_item)
            if raw_card.category.strip().lower() == "don":
                continue
            if raw_card.category not in VALID_CATEGORIES:
                raise PunkRecordsError(
                    f"Unexpected card category {raw_card.category!r} for {raw_card.id!r}"
                )

            raw_card_id = raw_card.id.strip()
            canonical_id = raw_card_id.split("_", maxsplit=1)[0].upper()
            if not CANONICAL_CARD_ID_RE.match(canonical_id):
                raise PunkRecordsError(
                    f"Malformed canonical card_id {canonical_id!r} derived from {raw_card_id!r}"
                )

            effective_pack_id = raw_card.pack_id or pack_id
            effective_set_code = pack_to_set_code.get(effective_pack_id, set_code)
            sets.setdefault(
                effective_set_code,
                NormalizedSet(code=effective_set_code, name=effective_set_code),
            )

            printing_key = f"{effective_pack_id}:{raw_card_id}"
            block_icon = _parse_optional_int(raw_card.block_number)
            if block_icon is None and not canonical_id.startswith("P-"):
                warnings.append(
                    f"Non-Promo printing {printing_key} ({canonical_id}) has null block_number."
                )

            image_url = _validate_image_url(
                raw_card.img_full_url or raw_card.img_url,
                allowed_hosts,
                printing_key,
                warnings,
            )

            norm_printing = NormalizedPrinting(
                card_id=canonical_id,
                set_code=effective_set_code,
                source_printing_key=printing_key,
                raw_card_id=raw_card_id,
                pack_id=effective_pack_id,
                rarity=_clean_optional_text(raw_card.rarity),
                block_icon=block_icon,
                image_url=image_url,
            )
            printings[printing_key] = norm_printing
            raw_entries_by_card.setdefault(canonical_id, []).append((norm_printing, raw_card))

    cards: dict[str, NormalizedCard] = {}
    for card_id, entries in sorted(raw_entries_by_card.items()):
        snapshots = [
            PrintingSnapshot(
                id=uuid4(),
                card_id=p.card_id,
                set_code=p.set_code,
                source_printing_key=p.source_printing_key,
                raw_card_id=p.raw_card_id,
                pack_id=p.pack_id,
                rarity=p.rarity,
                block_icon=p.block_icon,
                image_url=p.image_url,
                is_active=True,
            )
            for p, _ in entries
        ]
        default_snapshot = select_default_printing(card_id, snapshots)
        assert default_snapshot is not None
        base_raw = next(
            raw
            for printing, raw in entries
            if printing.source_printing_key == default_snapshot.source_printing_key
        )

        raw_cost = _parse_optional_int(base_raw.cost)
        is_leader = base_raw.category == CardCategory.LEADER.value
        cost = None if is_leader else raw_cost
        life = raw_cost if is_leader else None

        power = _parse_optional_int(base_raw.power)
        raw_counter = _parse_optional_int(base_raw.counter)
        counter: int | None
        if base_raw.category == CardCategory.CHARACTER.value:
            counter = raw_counter if raw_counter is not None else 0
        else:
            counter = None

        trigger_text = _clean_optional_text(base_raw.trigger)
        effect_text = _clean_optional_text(base_raw.effect)

        max_copies_override: int | None = None
        if effect_text and CR_5_1_2_4_PHRASE in effect_text.lower():
            max_copies_override = 50
            warnings.append(f"Detected CR 5-1-2-4 unlimited-copy override on {card_id}.")

        block_icons = sorted({p.block_icon for p, _ in entries if p.block_icon is not None})

        cards[card_id] = NormalizedCard(
            card_id=card_id,
            name=base_raw.name.strip(),
            category=base_raw.category,
            colors=_clean_string_list(base_raw.colors),
            cost=cost,
            power=power,
            counter=counter,
            life=life,
            attributes=_clean_string_list(base_raw.attributes),
            types=_clean_string_list(base_raw.types),
            trigger_text=trigger_text,
            effect_text=effect_text,
            block_icons=block_icons,
            max_copies_override=max_copies_override,
        )

    return ParsedCatalogSnapshot(
        source_ref=source_ref,
        upstream_revision=upstream_revision,
        sets=sets,
        cards=cards,
        printings=printings,
        warnings=warnings,
    )


def load_punk_records(
    *,
    allowed_image_hosts: list[str],
    source_dir: Path | None = None,
    archive_url: str | None = None,
    timeout_seconds: float = 60.0,
) -> ParsedCatalogSnapshot:
    """Load and validate a full punk-records catalog snapshot from disk or GitHub archive."""
    if source_dir is not None:
        raw_packs, raw_cards = _extract_raw_from_source_dir(source_dir)
        return _normalize_catalog(
            raw_packs,
            raw_cards,
            source_ref=f"local:{source_dir.resolve()}",
            upstream_revision=f"local:{source_dir.name}",
            allowed_image_hosts=allowed_image_hosts,
        )

    if not archive_url:
        raise PunkRecordsError("Either source_dir or archive_url must be provided.")

    try:
        response = httpx.get(
            archive_url,
            follow_redirects=True,
            timeout=timeout_seconds,
        )
        response.raise_for_status()
    except httpx.HTTPError as exc:
        raise PunkRecordsError(f"Failed to fetch punk-records archive: {exc}") from exc

    etag = response.headers.get("etag")
    raw_packs, raw_cards = _extract_raw_from_tarball(response.content)
    return _normalize_catalog(
        raw_packs,
        raw_cards,
        source_ref=archive_url,
        upstream_revision=etag,
        allowed_image_hosts=allowed_image_hosts,
    )

"""Idempotent single-transaction catalog synchronization from punk-records."""

from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db.models import Card, CardPrinting, Set, SyncRun
from app.ingest.punk_records import load_punk_records


def sync_catalog(
    session: Session,
    *,
    source_dir: Path | None = None,
    archive_url: str | None = None,
    allowed_image_hosts: list[str] | None = None,
) -> SyncRun:
    """Validate upstream punk-records snapshot and upsert catalog atomically."""
    settings = get_settings()
    hosts = allowed_image_hosts if allowed_image_hosts is not None else settings.allowed_image_hosts
    resolved_archive_url = (
        archive_url if archive_url is not None else settings.punk_records_archive_url
    )

    # Validate full payload in memory before mutating the database.
    snapshot = load_punk_records(
        allowed_image_hosts=hosts,
        source_dir=source_dir,
        archive_url=None if source_dir is not None else resolved_archive_url,
    )

    try:
        existing_sets = {row.code: row for row in session.scalars(select(Set)).all()}
        for set_code, norm_set in snapshot.sets.items():
            existing = existing_sets.get(set_code)
            if existing is None:
                session.add(Set(code=norm_set.code, name=norm_set.name))
            else:
                existing.name = norm_set.name

        existing_cards = {row.card_id: row for row in session.scalars(select(Card)).all()}
        for card_id, norm_card in snapshot.cards.items():
            existing = existing_cards.get(card_id)
            if existing is None:
                session.add(
                    Card(
                        card_id=norm_card.card_id,
                        name=norm_card.name,
                        category=norm_card.category,
                        colors=norm_card.colors,
                        cost=norm_card.cost,
                        power=norm_card.power,
                        counter=norm_card.counter,
                        life=norm_card.life,
                        attributes=norm_card.attributes,
                        types=norm_card.types,
                        trigger_text=norm_card.trigger_text,
                        effect_text=norm_card.effect_text,
                        block_icons=norm_card.block_icons,
                        max_copies_override=norm_card.max_copies_override,
                        is_active=True,
                    )
                )
            else:
                existing.name = norm_card.name
                existing.category = norm_card.category
                existing.colors = norm_card.colors
                existing.cost = norm_card.cost
                existing.power = norm_card.power
                existing.counter = norm_card.counter
                existing.life = norm_card.life
                existing.attributes = norm_card.attributes
                existing.types = norm_card.types
                existing.trigger_text = norm_card.trigger_text
                existing.effect_text = norm_card.effect_text
                existing.block_icons = norm_card.block_icons
                existing.max_copies_override = norm_card.max_copies_override
                existing.is_active = True

        # Soft-deprecate cards absent from snapshot (never hard-delete).
        for card_id, existing in existing_cards.items():
            if card_id not in snapshot.cards and existing.is_active:
                existing.is_active = False

        session.flush()

        existing_printings = {
            row.source_printing_key: row for row in session.scalars(select(CardPrinting)).all()
        }
        for key, norm_printing in snapshot.printings.items():
            existing = existing_printings.get(key)
            if existing is None:
                session.add(
                    CardPrinting(
                        card_id=norm_printing.card_id,
                        set_code=norm_printing.set_code,
                        source_printing_key=norm_printing.source_printing_key,
                        raw_card_id=norm_printing.raw_card_id,
                        pack_id=norm_printing.pack_id,
                        rarity=norm_printing.rarity,
                        block_icon=norm_printing.block_icon,
                        image_url=norm_printing.image_url,
                        is_active=True,
                    )
                )
            else:
                existing.card_id = norm_printing.card_id
                existing.set_code = norm_printing.set_code
                existing.raw_card_id = norm_printing.raw_card_id
                existing.pack_id = norm_printing.pack_id
                existing.rarity = norm_printing.rarity
                existing.block_icon = norm_printing.block_icon
                existing.image_url = norm_printing.image_url
                existing.is_active = True

        deactivated_printings = 0
        for key, existing in existing_printings.items():
            if key not in snapshot.printings and existing.is_active:
                existing.is_active = False
                deactivated_printings += 1

        sync_run = SyncRun(
            sync_type="cards",
            source_ref=snapshot.source_ref,
            upstream_revision=snapshot.upstream_revision,
            items_upserted=len(snapshot.printings),
            items_deactivated=deactivated_printings,
            warnings=snapshot.warnings,
        )
        session.add(sync_run)
        session.commit()
        session.refresh(sync_run)
        return sync_run
    except Exception:
        session.rollback()
        raise

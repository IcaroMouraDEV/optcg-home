"""Initial Stage 0 core schema (10 tables + seeded regulation formats).

Revision ID: 0001_initial_stage0_core
Revises:
Create Date: 2026-12-17 00:00:00+00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0001_initial_stage0_core"
down_revision: str | Sequence[str] | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "sets",
        sa.Column("code", sa.String(length=32), nullable=False),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("release_date", sa.Date(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("code", name="pk_sets"),
    )

    op.create_table(
        "cards",
        sa.Column("card_id", sa.String(length=32), nullable=False),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("category", sa.String(length=32), nullable=False),
        sa.Column("colors", sa.JSON(), nullable=False),
        sa.Column("cost", sa.Integer(), nullable=True),
        sa.Column("power", sa.Integer(), nullable=True),
        sa.Column("counter", sa.Integer(), nullable=True),
        sa.Column("life", sa.Integer(), nullable=True),
        sa.Column("attributes", sa.JSON(), nullable=False),
        sa.Column("types", sa.JSON(), nullable=False),
        sa.Column("trigger_text", sa.Text(), nullable=True),
        sa.Column("effect_text", sa.Text(), nullable=True),
        sa.Column("block_icons", sa.JSON(), nullable=False),
        sa.Column("max_copies_override", sa.Integer(), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "category IN ('Leader','Character','Event','Stage')",
            name="ck_cards_valid_category",
        ),
        sa.PrimaryKeyConstraint("card_id", name="pk_cards"),
    )

    op.create_table(
        "card_printings",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("card_id", sa.String(length=32), nullable=False),
        sa.Column("set_code", sa.String(length=32), nullable=False),
        sa.Column("source_printing_key", sa.String(length=64), nullable=False),
        sa.Column("raw_card_id", sa.String(length=64), nullable=False),
        sa.Column("pack_id", sa.String(length=32), nullable=False),
        sa.Column("rarity", sa.String(length=32), nullable=True),
        sa.Column("block_icon", sa.Integer(), nullable=True),
        sa.Column("image_url", sa.String(length=512), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["card_id"], ["cards.card_id"], name="fk_card_printings_card_id"),
        sa.ForeignKeyConstraint(["set_code"], ["sets.code"], name="fk_card_printings_set_code"),
        sa.PrimaryKeyConstraint("id", name="pk_card_printings"),
        sa.UniqueConstraint(
            "source_printing_key",
            name="uq_card_printings_source_printing_key",
        ),
    )
    op.create_index(
        "ix_card_printings_card_id_is_active",
        "card_printings",
        ["card_id", "is_active"],
    )

    op.create_table(
        "sync_runs",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("sync_type", sa.String(length=32), nullable=False),
        sa.Column("source_ref", sa.String(length=255), nullable=False),
        sa.Column("upstream_revision", sa.String(length=128), nullable=True),
        sa.Column("items_upserted", sa.Integer(), nullable=False),
        sa.Column("items_deactivated", sa.Integer(), nullable=False),
        sa.Column("warnings", sa.JSON(), nullable=False),
        sa.Column("synced_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "sync_type IN ('cards','formats')",
            name="ck_sync_runs_valid_sync_type",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_sync_runs"),
    )

    formats_table = op.create_table(
        "formats",
        sa.Column("code", sa.String(length=32), nullable=False),
        sa.Column("name", sa.String(length=128), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.PrimaryKeyConstraint("code", name="pk_formats"),
    )

    op.bulk_insert(
        formats_table,
        [
            {
                "code": "standard",
                "name": "Standard Regulation",
                "description": "Official rotating format using active Block Icons.",
            },
            {
                "code": "extra",
                "name": "Extra Regulation",
                "description": "Non-rotating format where all Block Icons are legal.",
            },
        ],
    )

    op.create_table(
        "format_rulesets",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("format_code", sa.String(length=32), nullable=False),
        sa.Column("version_label", sa.String(length=64), nullable=False),
        sa.Column("effective_from", sa.DateTime(timezone=True), nullable=False),
        sa.Column("allowed_block_icons", sa.JSON(), nullable=True),
        sa.Column("rotation_exempt_card_ids", sa.JSON(), nullable=False),
        sa.Column("card_restrictions", sa.JSON(), nullable=False),
        sa.Column("pair_bans", sa.JSON(), nullable=False),
        sa.Column("manifest_sha256", sa.String(length=64), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["format_code"], ["formats.code"], name="fk_format_rulesets_format_code"
        ),
        sa.PrimaryKeyConstraint("id", name="pk_format_rulesets"),
        sa.UniqueConstraint(
            "format_code",
            "version_label",
            name="uq_format_rulesets_format_version",
        ),
        sa.UniqueConstraint(
            "format_code",
            "effective_from",
            name="uq_format_rulesets_format_effective",
        ),
    )

    op.create_table(
        "decks",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("format_code", sa.String(length=32), nullable=False),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["format_code"], ["formats.code"], name="fk_decks_format_code"),
        sa.PrimaryKeyConstraint("id", name="pk_decks"),
    )

    op.create_table(
        "deck_versions",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("deck_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("version_number", sa.Integer(), nullable=False),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("version_number >= 1", name="ck_deck_versions_positive_version_number"),
        sa.ForeignKeyConstraint(
            ["deck_id"],
            ["decks.id"],
            name="fk_deck_versions_deck_id",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_deck_versions"),
        sa.UniqueConstraint(
            "deck_id",
            "version_number",
            name="uq_deck_versions_deck_version",
        ),
    )

    op.create_table(
        "deck_cards",
        sa.Column("deck_version_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("card_id", sa.String(length=32), nullable=False),
        sa.Column("quantity", sa.Integer(), nullable=False),
        sa.CheckConstraint("quantity > 0", name="ck_deck_cards_positive_quantity"),
        sa.ForeignKeyConstraint(
            ["deck_version_id"],
            ["deck_versions.id"],
            name="fk_deck_cards_deck_version_id",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(["card_id"], ["cards.card_id"], name="fk_deck_cards_card_id"),
        sa.PrimaryKeyConstraint("deck_version_id", "card_id", name="pk_deck_cards"),
    )

    op.create_table(
        "deck_printing_preferences",
        sa.Column("deck_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("printing_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("quantity", sa.Integer(), nullable=False),
        sa.CheckConstraint(
            "quantity > 0",
            name="ck_deck_printing_preferences_positive_quantity",
        ),
        sa.ForeignKeyConstraint(
            ["deck_id"],
            ["decks.id"],
            name="fk_deck_printing_preferences_deck_id",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["printing_id"],
            ["card_printings.id"],
            name="fk_deck_printing_preferences_printing_id",
        ),
        sa.PrimaryKeyConstraint("deck_id", "printing_id", name="pk_deck_printing_preferences"),
    )


def downgrade() -> None:
    op.drop_table("deck_printing_preferences")
    op.drop_table("deck_cards")
    op.drop_table("deck_versions")
    op.drop_table("decks")
    op.drop_table("format_rulesets")
    op.drop_table("formats")
    op.drop_index("ix_card_printings_card_id_is_active", table_name="card_printings")
    op.drop_table("card_printings")
    op.drop_table("cards")
    op.drop_table("sets")
    op.drop_table("sync_runs")

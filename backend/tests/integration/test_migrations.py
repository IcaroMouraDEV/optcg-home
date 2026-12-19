"""Integration tests for Alembic migrations, seeded formats, and SQLite FK enforcement."""

from datetime import UTC, datetime

import pytest
from alembic import command
from sqlalchemy import inspect, select, text
from sqlalchemy.exc import IntegrityError

from app.db.models import Deck, Format, SyncRun
from app.db.session import get_engine, get_session_factory
from tests.conftest import make_alembic_config

EXPECTED_TABLES = {
    "alembic_version",
    "sets",
    "cards",
    "card_printings",
    "sync_runs",
    "formats",
    "format_rulesets",
    "decks",
    "deck_versions",
    "deck_cards",
    "deck_printing_preferences",
}


def test_upgrade_downgrade_upgrade_cycle(temp_db_url: str) -> None:
    cfg = make_alembic_config(temp_db_url)
    command.upgrade(cfg, "head")

    engine = get_engine(temp_db_url)
    assert set(inspect(engine).get_table_names()) == EXPECTED_TABLES

    command.downgrade(cfg, "base")
    assert set(inspect(engine).get_table_names()) == {"alembic_version"}

    command.upgrade(cfg, "head")
    assert set(inspect(engine).get_table_names()) == EXPECTED_TABLES


def test_formats_seeded_and_sqlite_foreign_keys_enforced(temp_db_url: str) -> None:
    cfg = make_alembic_config(temp_db_url)
    command.upgrade(cfg, "head")

    session_factory = get_session_factory(temp_db_url)
    with session_factory() as session:
        fk_enabled = session.execute(text("PRAGMA foreign_keys")).scalar_one()
        assert fk_enabled == 1

        formats = session.scalars(select(Format).order_by(Format.code)).all()
        assert [(fmt.code, fmt.name) for fmt in formats] == [
            ("extra", "Extra Regulation"),
            ("standard", "Standard Regulation"),
        ]

        # Foreign key check must reject unknown format_code on decks
        session.add(Deck(name="Invalid", format_code="nonexistent"))
        with pytest.raises(IntegrityError):
            session.commit()
        session.rollback()


def test_utc_datetime_round_trip_on_sqlite(temp_db_url: str) -> None:
    cfg = make_alembic_config(temp_db_url)
    command.upgrade(cfg, "head")

    now = datetime(2026, 4, 1, 12, 30, 0, tzinfo=UTC)
    session_factory = get_session_factory(temp_db_url)
    with session_factory() as session:
        run = SyncRun(
            sync_type="cards",
            source_ref="local:test",
            items_upserted=1,
            items_deactivated=0,
            warnings=[],
            synced_at=now,
        )
        session.add(run)
        session.commit()
        run_id = run.id

    with session_factory() as session:
        loaded = session.get(SyncRun, run_id)
        assert loaded is not None
        assert loaded.synced_at.tzinfo == UTC
        assert loaded.synced_at == now

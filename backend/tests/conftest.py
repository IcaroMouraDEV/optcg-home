"""Shared pytest fixtures for isolated SQLite database and settings testing."""

from collections.abc import Generator
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy.orm import Session

from app.config import BACKEND_ROOT, get_settings
from app.db.session import get_session_factory, reset_engine_cache


def make_alembic_config(database_url: str) -> Config:
    """Build an Alembic Config targeting an explicit database URL."""
    cfg = Config(str(BACKEND_ROOT / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND_ROOT / "alembic"))
    cfg.set_main_option("sqlalchemy.url", database_url)
    return cfg


@pytest.fixture
def temp_db_url(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Generator[str, None, None]:
    """Configure an isolated temporary SQLite database URL and clear caches."""
    db_path = tmp_path / "test_optcg_home.db"
    db_url = f"sqlite:///{db_path}"
    monkeypatch.setenv("DATABASE_URL", db_url)
    get_settings.cache_clear()
    reset_engine_cache()
    try:
        yield db_url
    finally:
        reset_engine_cache()
        get_settings.cache_clear()


@pytest.fixture
def db_session(temp_db_url: str) -> Generator[Session, None, None]:
    """Apply Alembic migrations to a fresh SQLite DB and yield a session."""
    command.upgrade(make_alembic_config(temp_db_url), "head")
    session = get_session_factory(temp_db_url)()
    try:
        yield session
    finally:
        session.close()

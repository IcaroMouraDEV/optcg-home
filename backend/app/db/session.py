"""Lazy SQLAlchemy engine and session factory with SQLite/PostgreSQL portability."""

from collections.abc import Generator
from pathlib import Path
from typing import Any

from sqlalchemy import Engine, create_engine, event
from sqlalchemy.engine.url import make_url
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.config import get_settings

_engine_cache: dict[str, Engine] = {}
_sessionmaker_cache: dict[str, sessionmaker[Session]] = {}


def configure_sqlite_connection(dbapi_connection: Any, _connection_record: Any) -> None:
    """Enable foreign keys, WAL journal mode, and busy timeout on SQLite connections."""
    cursor = dbapi_connection.cursor()
    try:
        cursor.execute("PRAGMA foreign_keys = ON")
        cursor.execute("PRAGMA journal_mode = WAL")
        cursor.execute("PRAGMA busy_timeout = 5000")
    finally:
        cursor.close()


def ensure_sqlite_parent_dir(database_url: str) -> None:
    """Create parent directory for file-based SQLite URLs if it does not exist."""
    url = make_url(database_url)
    if url.get_backend_name() != "sqlite":
        return
    if not url.database or url.database == ":memory:":
        return
    Path(url.database).parent.mkdir(parents=True, exist_ok=True)


def build_engine(database_url: str) -> Engine:
    """Create a configured SQLAlchemy Engine for the given database URL."""
    url = make_url(database_url)
    is_sqlite = url.get_backend_name() == "sqlite"
    kwargs: dict[str, Any] = {"future": True}

    if is_sqlite:
        ensure_sqlite_parent_dir(database_url)
        kwargs["connect_args"] = {"check_same_thread": False}
        if not url.database or url.database == ":memory:":
            kwargs["poolclass"] = StaticPool

    engine = create_engine(database_url, **kwargs)
    if is_sqlite:
        event.listen(engine, "connect", configure_sqlite_connection)
    return engine


def get_engine(database_url: str | None = None) -> Engine:
    """Return a cached Engine for the configured (or explicit) database URL."""
    resolved_url = database_url or get_settings().database_url
    engine = _engine_cache.get(resolved_url)
    if engine is None:
        engine = build_engine(resolved_url)
        _engine_cache[resolved_url] = engine
    return engine


def get_session_factory(database_url: str | None = None) -> sessionmaker[Session]:
    """Return a cached sessionmaker bound to the target database URL."""
    resolved_url = database_url or get_settings().database_url
    factory = _sessionmaker_cache.get(resolved_url)
    if factory is None:
        factory = sessionmaker(
            bind=get_engine(resolved_url),
            autoflush=False,
            autocommit=False,
            expire_on_commit=False,
        )
        _sessionmaker_cache[resolved_url] = factory
    return factory


def reset_engine_cache() -> None:
    """Dispose cached engines and clear session factories (used in tests)."""
    for engine in _engine_cache.values():
        engine.dispose()
    _engine_cache.clear()
    _sessionmaker_cache.clear()


def get_db() -> Generator[Session, None, None]:
    """FastAPI dependency yielding a scoped SQLAlchemy Session."""
    session = get_session_factory()()
    try:
        yield session
    finally:
        session.close()

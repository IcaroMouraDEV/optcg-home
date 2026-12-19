"""Alembic environment configuration with SQLite/PostgreSQL portability."""

from logging.config import fileConfig

from alembic import context
from sqlalchemy import engine_from_config, event, pool
from sqlalchemy.engine.url import make_url

import app.db.models  # noqa: F401 - register all ORM models on Base.metadata
from app.config import get_settings
from app.db.base import Base
from app.db.session import configure_sqlite_connection, ensure_sqlite_parent_dir

config = context.config

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = Base.metadata


def _resolve_database_url() -> str:
    configured = config.get_main_option("sqlalchemy.url")
    if configured:
        return configured
    return get_settings().database_url


def run_migrations_offline() -> None:
    """Run migrations in offline mode without a live DB connection."""
    url = _resolve_database_url()
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        render_as_batch=True,
    )

    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    """Run migrations in online mode with SQLite PRAGMA foreign_keys enabled."""
    database_url = _resolve_database_url()
    parsed = make_url(database_url)
    is_sqlite = parsed.get_backend_name() == "sqlite"
    if is_sqlite:
        ensure_sqlite_parent_dir(database_url)

    section = config.get_section(config.config_ini_section, {})
    section["sqlalchemy.url"] = database_url

    connectable = engine_from_config(
        section,
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )
    if is_sqlite:
        event.listen(connectable, "connect", configure_sqlite_connection)

    with connectable.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            render_as_batch=True,
        )

        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()

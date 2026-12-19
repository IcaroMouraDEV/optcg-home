"""Operator CLI for catalog and format-ruleset synchronization."""

from pathlib import Path
from typing import Annotated

import typer

from app.db.session import get_session_factory
from app.ingest.catalog_sync import sync_catalog
from app.ingest.format_sync import sync_formats

app = typer.Typer(help="optcg-home operator CLI.")


@app.command("sync-cards")
def sync_cards_cmd(
    source_dir: Annotated[
        Path | None,
        typer.Option("--source-dir", help="Local punk-records directory for offline sync."),
    ] = None,
    archive_url: Annotated[
        str | None,
        typer.Option("--archive-url", help="Override GitHub tar.gz archive URL."),
    ] = None,
) -> None:
    """Sync canonical cards, printings, and sets from buhbbl/punk-records."""
    session = get_session_factory()()
    try:
        run = sync_catalog(session, source_dir=source_dir, archive_url=archive_url)
    except Exception as exc:
        typer.echo(f"sync-cards failed: {exc}", err=True)
        raise typer.Exit(code=1) from exc
    finally:
        session.close()

    typer.echo(
        f"sync-cards succeeded: run_id={run.id} upserted={run.items_upserted} "
        f"deactivated={run.items_deactivated} warnings={len(run.warnings)}"
    )


@app.command("sync-formats")
def sync_formats_cmd(
    manifests_dir: Annotated[
        Path | None,
        typer.Option("--manifests-dir", help="Override format manifests directory."),
    ] = None,
) -> None:
    """Sync append-only format ruleset snapshots from JSON manifests."""
    session = get_session_factory()()
    try:
        run = sync_formats(session, manifests_dir=manifests_dir)
    except Exception as exc:
        typer.echo(f"sync-formats failed: {exc}", err=True)
        raise typer.Exit(code=1) from exc
    finally:
        session.close()

    typer.echo(
        f"sync-formats succeeded: run_id={run.id} upserted={run.items_upserted} "
        f"deactivated={run.items_deactivated} warnings={len(run.warnings)}"
    )

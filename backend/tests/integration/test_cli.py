"""Integration tests for the Typer operator CLI."""

from pathlib import Path

from sqlalchemy.orm import Session
from typer.testing import CliRunner

from app.cli import app as cli_app

FIXTURES_ROOT = Path(__file__).resolve().parent.parent / "fixtures"
FIXTURES_PUNK_RECORDS = FIXTURES_ROOT / "punk_records"
FIXTURES_FORMATS = FIXTURES_ROOT / "formats"

runner = CliRunner()


def test_cli_sync_cards_and_sync_formats_success_and_idempotency(db_session: Session) -> None:
    _ = db_session
    res_cards = runner.invoke(
        cli_app,
        ["sync-cards", "--source-dir", str(FIXTURES_PUNK_RECORDS)],
    )
    assert res_cards.exit_code == 0, res_cards.output
    assert "sync-cards succeeded:" in res_cards.output
    assert "upserted=28" in res_cards.output

    res_formats = runner.invoke(
        cli_app,
        ["sync-formats", "--manifests-dir", str(FIXTURES_FORMATS)],
    )
    assert res_formats.exit_code == 0, res_formats.output
    assert "sync-formats succeeded:" in res_formats.output
    assert "upserted=2" in res_formats.output

    # Second run is idempotent no-op (upserted=0)
    res_formats_2 = runner.invoke(
        cli_app,
        ["sync-formats", "--manifests-dir", str(FIXTURES_FORMATS)],
    )
    assert res_formats_2.exit_code == 0
    assert "upserted=0" in res_formats_2.output


def test_cli_failure_exits_with_code_1(db_session: Session, tmp_path: Path) -> None:
    _ = db_session
    bad_cards = runner.invoke(
        cli_app,
        ["sync-cards", "--source-dir", str(tmp_path / "missing")],
    )
    assert bad_cards.exit_code == 1
    assert "sync-cards failed:" in bad_cards.output

    # Running sync-formats before sync-cards fails on unknown card_id
    bad_formats = runner.invoke(
        cli_app,
        ["sync-formats", "--manifests-dir", str(FIXTURES_FORMATS)],
    )
    assert bad_formats.exit_code == 1
    assert "sync-formats failed:" in bad_formats.output

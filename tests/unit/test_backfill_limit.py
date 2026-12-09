"""A zero symbol limit must be a usage error, not a silent empty run."""

from __future__ import annotations

from typer.testing import CliRunner

from pares.cli import app


def test_backfill_rejects_a_zero_symbol_limit() -> None:
    result = CliRunner().invoke(
        app, ["backfill", "--max-symbols", "0", "--markets", "spot"])

    assert result.exit_code == 2, result.output
    assert "--max-symbols must be at least 1" in result.output
    assert "Traceback" not in result.output

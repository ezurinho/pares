"""An empty --markets value must not look like a successful backfill."""

from __future__ import annotations

from typer.testing import CliRunner

from pares.cli import app


def test_backfill_rejects_an_empty_market_list() -> None:
    result = CliRunner().invoke(app, ["backfill", "--markets", ",", "--venue", "okx"])

    assert result.exit_code == 2, result.output
    assert "spot" in result.output, result.output
    assert "perp" in result.output, result.output
    assert "Traceback" not in result.output

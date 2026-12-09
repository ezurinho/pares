"""An unsupported candle size must read as a usage error, not a stack trace."""

from __future__ import annotations

from typer.testing import CliRunner

from pares.cli import app


def test_backfill_rejects_an_unknown_timeframe() -> None:
    result = CliRunner().invoke(
        app, ["backfill", "--timeframe", "zero", "--venue", "okx"])

    assert result.exit_code == 2, result.output
    assert "timeframe must be one of" in result.output
    assert "Traceback" not in result.output

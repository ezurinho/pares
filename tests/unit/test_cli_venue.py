"""A wrong --venue value must read as a usage error, not a stack trace."""

from __future__ import annotations

from typer.testing import CliRunner

from pares.cli import app


def test_backfill_rejects_an_unknown_venue() -> None:
    result = CliRunner().invoke(app, ["backfill", "--venue", "nope"])

    assert result.exit_code == 2, result.output
    assert "venue must be okx or gate" in result.output
    assert "Traceback" not in result.output

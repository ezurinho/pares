"""A zero symbol limit must be a usage error, not a silent empty run."""

from __future__ import annotations

import re

from typer.testing import CliRunner

from pares.cli import app


def test_backfill_rejects_a_zero_symbol_limit() -> None:
    result = CliRunner().invoke(
        app, ["backfill", "--max-symbols", "0", "--markets", "spot"])

    assert result.exit_code == 2, result.output
    plain = re.sub(r"\x1b\[[0-9;]*[A-Za-z]", "", result.output)
    message = " ".join(plain.split())
    assert "--max-symbols must be at least 1" in message
    assert "Traceback" not in result.output

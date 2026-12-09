"""The positive-control help must use English."""

from __future__ import annotations

import re

from typer.testing import CliRunner

from pares.cli import app


def test_the_positive_control_help_is_english() -> None:
    result = CliRunner().invoke(app, ["positive-control", "--help"])

    assert result.exit_code == 0, result.output
    plain = re.sub(r"\x1b\[[0-9;]*[A-Za-z]", "", result.output)
    message = " ".join(plain.split())
    assert "--half-life" in message
    assert "planted half-life" in message.lower()
    assert "plantada" not in message.lower()

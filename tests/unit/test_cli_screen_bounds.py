"""Screen must reject impossible bounds as a usage error."""

from __future__ import annotations

import re

import pytest
from typer.testing import CliRunner

from pares.cli import app


@pytest.mark.parametrize(
    ("option", "value"),
    [
        ("--min-obs", "-1"),
        ("--fdr-q", "2"),
        ("--min-corr", "2"),
    ],
)
def test_screen_rejects_an_impossible_bound(option: str, value: str) -> None:
    result = CliRunner().invoke(
        app,
        ["screen", option, value, "--no-universe-filter", "--no-save"],
    )

    assert result.exit_code == 2, result.output
    plain = re.sub(r"\x1b\[[0-9;]*[A-Za-z]", "", result.output)
    message = " ".join(plain.split())
    assert "Invalid value" in message
    assert option in message
    assert "Traceback" not in result.output

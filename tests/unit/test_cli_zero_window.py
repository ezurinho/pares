"""A zero-length window is a usage error, not a request for the default.

`days or cfg...` treated 0 as "unset", so a user who asked for zero days got
a full default run with no warning. None is the only unset value.
"""

from __future__ import annotations

from typer.testing import CliRunner

from pares.cli import app


def test_screen_rejects_zero_days() -> None:
    result = CliRunner().invoke(app, ["screen", "--days", "0"])

    assert result.exit_code == 2, result.output
    assert "--days must be at least 30" in result.output
    assert "Traceback" not in result.output


def test_stability_rejects_zero_days() -> None:
    result = CliRunner().invoke(app, ["stability", "--days", "0"])

    assert result.exit_code == 2, result.output
    assert "--days must be at least 30" in result.output


def test_walkforward_rejects_zero_window() -> None:
    result = CliRunner().invoke(app, ["walkforward", "--is-days", "0"])

    assert result.exit_code == 2, result.output
    assert "--is-days, --oos-days and --step-days must be at least 1" in result.output
    assert "Traceback" not in result.output

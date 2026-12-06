"""Command line entrypoints for the pares research system (paper only)."""

from __future__ import annotations

import typer

from pares.cli_helpers import console as console
from pares.cli_helpers import plan_windows as plan_windows
from pares.commands import carry, data, evidence, screen, serve, stability, walkforward

app = typer.Typer(add_completion=False, help="Statistical arbitrage research system (paper only).")

data.register(app)
screen.register(app)
stability.register(app)
walkforward.register(app)
serve.register(app)
app.add_typer(evidence.app, name="evidence")
app.add_typer(carry.app, name="carry")


if __name__ == "__main__":  # pragma: no cover
    app()

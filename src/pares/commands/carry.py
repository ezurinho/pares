"""CLI commands: carry."""

from __future__ import annotations

import json
from datetime import datetime
from datetime import timezone
from pathlib import Path
import typer
from rich.table import Table
from pares.lake.reader import LakeReader
from pares.cli_helpers import (
    _load,
    _names,
    _shown,
)
from pares.cli_helpers import console

app = typer.Typer(add_completion=False, help="Paper carry marks and explicit activation (no orders).")

def carry_status(
    as_json: bool = typer.Option(False, "--json", help="Print the state as JSON."),
    config_dir: Path = typer.Option(Path("config"), "--config-dir"),
) -> None:
    """Show whether the carry cohort is active."""
    from pares.carry import CarryError, CarryPaths, status_payload

    cfg = _load(config_dir)
    try:
        payload = status_payload(CarryPaths.from_config(cfg))
    except CarryError as exc:
        console.print(f"[red]{exc}[/red]")
        raise typer.Exit(code=1) from exc
    if as_json:
        console.print_json(json.dumps(payload, ensure_ascii=False))
        return
    console.print(
        f"[bold]Carry[/bold] · {payload['state']} · "
        f"active {'yes' if payload['active'] else 'no'} · "
        f"observations {payload['observations']} · "
        f"preflight {payload.get('preflight_marks', 0)}"
    )
    console.print(f"Activation: {payload['activation']}")
    if payload.get("first_data"):
        console.print(f"First mark: {payload['first_data']}")

def carry_collect(
    as_of: str | None = typer.Option(None, "--as-of", help="Date or ISO UTC; defaults to now."),
    phase: str = typer.Option(
        "auto",
        "--phase",
        help="auto, preflight or cohort; auto uses the cohort only after activation.",
    ),
    symbols: str | None = typer.Option(None, "--symbols", help="Comma-separated subset."),
    dry_run: bool = typer.Option(False, "--dry-run", help="Calculate without writing marks."),
    config_dir: Path = typer.Option(Path("config"), "--config-dir"),
) -> None:
    """Write a daily mark from the local lake; it downloads nothing and trades nothing."""
    from pares.carry import CarryError, CarryPaths, collect, parse_ts

    cfg = _load(config_dir)
    if phase not in {"auto", "preflight", "cohort"}:
        raise typer.BadParameter("phase must be auto, preflight or cohort")
    declared = [spec.symbol for spec in cfg.universe.symbols]
    selected = _names(symbols) or declared
    unknown = set(selected) - set(declared)
    if unknown:
        raise typer.BadParameter(f"symbols outside the universe: {', '.join(sorted(unknown))}")
    timestamp = parse_ts(as_of) if as_of else int(datetime.now(timezone.utc).timestamp() * 1000)
    try:
        result = collect(
            CarryPaths.from_config(cfg),
            selected,
            as_of_ms=timestamp,
            phase=phase,
            dry_run=dry_run,
        )
    except CarryError as exc:
        console.print(f"[red]{exc}[/red]")
        raise typer.Exit(code=1) from exc

    table = Table(title=f"Carry {result['phase']} · {result['mark']}", header_style="bold")
    table.add_column("Symbol")
    table.add_column("Spot", justify="right")
    table.add_column("Perp", justify="right")
    table.add_column("Basis pb", justify="right")
    table.add_column("Funding", justify="right")
    table.add_column("Coverage", justify="right")
    table.add_column("Event")
    for mark in result["marks"]:
        spot = f"{mark['spot_close']:,.4f}" if mark["spot_close"] is not None else "—"
        perp = f"{mark['perp_close']:,.4f}" if mark["perp_close"] is not None else "—"
        basis = f"{mark['basis_bp']:,.2f}" if mark["basis_bp"] is not None else "—"
        funding = f"{mark['funding_actual']}/{mark['funding_expected']}"
        coverage = f"{mark['coverage_30d']:.1%}" if mark["coverage_30d"] is not None else "—"
        table.add_row(mark["symbol"], spot, perp, basis, funding, coverage, mark["event"])
    console.print(table)
    console.print(
        f"New marks {result['added']} · total {result['total']} · "
        f"{'dry run' if dry_run else _shown(Path(result['path']))}"
    )
    if result["phase"] == "preflight":
        console.print(
            "[yellow]Preflight: these are not cohort observations and no activation "
            "was created.[/yellow]"
        )

def carry_activate(
    first_data_ts: str = typer.Option(..., "--first-data-ts", help="First Monday 00:00 UTC of the cohort."),
    confirm: bool = typer.Option(False, "--confirm", help="Required to write the activation."),
    dry_run: bool = typer.Option(False, "--dry-run", help="Calculate without writing the activation."),
    config_dir: Path = typer.Option(Path("config"), "--config-dir"),
) -> None:
    """Create the explicit activation; it does not run the cohort or send orders."""
    from pares.carry import (
        CarryError,
        CarryPaths,
        git_state,
        parse_ts,
        write_activation,
    )

    cfg = _load(config_dir)
    if not confirm:
        console.print("[red]Missing --confirm: the activation was not written.[/red]")
        raise typer.Exit(code=1)
    git = git_state(cfg.root)
    commit = str(git.get("commit") or "")
    if not commit:
        console.print("[red]Could not read the git commit; run activate from a git checkout.[/red]")
        raise typer.Exit(code=1)
    if git.get("dirty"):
        console.print("[red]The checkout has uncommitted changes; commit or stash them before activating.[/red]")
        raise typer.Exit(code=1)

    now_ms = int(datetime.now(timezone.utc).timestamp() * 1000)
    first = parse_ts(first_data_ts)
    paths = CarryPaths.from_config(cfg)
    try:
        payload = write_activation(
            paths,
            first_data_ts=first,
            commit=commit,
            reader=LakeReader(cfg.lake_dir),
            symbols=[spec.symbol for spec in cfg.universe.symbols],
            now_ms=now_ms,
            dry_run=dry_run,
        )
    except CarryError as exc:
        console.print(f"[red]{exc}[/red]")
        raise typer.Exit(code=1) from exc

    console.print(
        f"[bold]Carry activation[/bold] · {payload['first_data']} · "
        f"{sum(1 for row in payload['series'] if row['eligible'])} eligible series · "
        f"commit {payload['commit']}"
    )
    if dry_run:
        console.print("[yellow]Dry run: the activation was not written.[/yellow]")
    else:
        console.print(f"Activation: [bold]{_shown(paths.activation_path)}[/bold]")
        console.print(
            "[yellow]The cohort is active; the collector sent no orders.[/yellow]"
        )


def register() -> None:
    """Attach the commands to this sub-app."""
    app.command("status")(carry_status)
    app.command("collect")(carry_collect)
    app.command("activate")(carry_activate)


register()

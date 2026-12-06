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
    as_json: bool = typer.Option(False, "--json", help="Imprimir el estado como JSON."),
    config_dir: Path = typer.Option(Path("config"), "--config-dir"),
) -> None:
    """Mostrar si la cohorte de carry está activa."""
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
        f"activa {'sí' if payload['active'] else 'no'} · "
        f"observaciones {payload['observations']} · "
        f"preflight {payload.get('preflight_marks', 0)}"
    )
    console.print(f"Activación: {payload['activation']}")
    if payload.get("first_data"):
        console.print(f"Primera marca: {payload['first_data']}")

def carry_collect(
    as_of: str | None = typer.Option(None, "--as-of", help="Fecha o ISO UTC; por defecto, ahora."),
    phase: str = typer.Option(
        "auto",
        "--phase",
        help="auto, preflight o cohort; auto usa cohorte solo con activación.",
    ),
    symbols: str | None = typer.Option(None, "--symbols", help="Subconjunto separado por comas."),
    dry_run: bool = typer.Option(False, "--dry-run", help="Calcular sin escribir marcas."),
    config_dir: Path = typer.Option(Path("config"), "--config-dir"),
) -> None:
    """Escribir una marca diaria desde el lake local; no descarga ni opera."""
    from pares.carry import CarryError, CarryPaths, collect, parse_ts

    cfg = _load(config_dir)
    if phase not in {"auto", "preflight", "cohort"}:
        raise typer.BadParameter("phase debe ser auto, preflight o cohort")
    declared = [spec.symbol for spec in cfg.universe.symbols]
    selected = _names(symbols) or declared
    unknown = set(selected) - set(declared)
    if unknown:
        raise typer.BadParameter(f"símbolos fuera del universo: {', '.join(sorted(unknown))}")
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
    table.add_column("Símbolo")
    table.add_column("Spot", justify="right")
    table.add_column("Perp", justify="right")
    table.add_column("Basis pb", justify="right")
    table.add_column("Funding", justify="right")
    table.add_column("Cobertura", justify="right")
    table.add_column("Evento")
    for mark in result["marks"]:
        spot = f"{mark['spot_close']:,.4f}" if mark["spot_close"] is not None else "—"
        perp = f"{mark['perp_close']:,.4f}" if mark["perp_close"] is not None else "—"
        basis = f"{mark['basis_bp']:,.2f}" if mark["basis_bp"] is not None else "—"
        funding = f"{mark['funding_actual']}/{mark['funding_expected']}"
        coverage = f"{mark['coverage_30d']:.1%}" if mark["coverage_30d"] is not None else "—"
        table.add_row(mark["symbol"], spot, perp, basis, funding, coverage, mark["event"])
    console.print(table)
    console.print(
        f"Marcas nuevas {result['added']} · total {result['total']} · "
        f"{'dry run' if dry_run else _shown(Path(result['path']))}"
    )
    if result["phase"] == "preflight":
        console.print(
            "[yellow]Preflight: no son observaciones de la cohorte y no se creó "
            "ninguna activación.[/yellow]"
        )

def carry_activate(
    first_data_ts: str = typer.Option(..., "--first-data-ts", help="Primer lunes 00:00 UTC de la cohorte."),
    confirm: bool = typer.Option(False, "--confirm", help="Requerido para escribir la activación."),
    dry_run: bool = typer.Option(False, "--dry-run", help="Calcular sin escribir la activación."),
    config_dir: Path = typer.Option(Path("config"), "--config-dir"),
) -> None:
    """Crear la activación explícita; no ejecuta la cohorte ni envía órdenes."""
    from pares.carry import (
        CarryError,
        CarryPaths,
        git_state,
        parse_ts,
        write_activation,
    )

    cfg = _load(config_dir)
    if not confirm:
        console.print("[red]Falta --confirm: no se escribe la activación.[/red]")
        raise typer.Exit(code=1)
    git = git_state(cfg.root)
    commit = str(git.get("commit") or "")
    if not commit:
        console.print("[red]No se pudo leer el commit de git.[/red]")
        raise typer.Exit(code=1)
    if git.get("dirty"):
        console.print("[red]El checkout tiene cambios sin commitear; no se activa.[/red]")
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
        f"{sum(1 for row in payload['series'] if row['eligible'])} series elegibles · "
        f"commit {payload['commit']}"
    )
    if dry_run:
        console.print("[yellow]Dry run: no se escribió la activación.[/yellow]")
    else:
        console.print(f"Activación: [bold]{_shown(paths.activation_path)}[/bold]")
        console.print(
            "[yellow]La cohorte queda activa; el colector no envió ninguna orden.[/yellow]"
        )


def register() -> None:
    """Attach the commands to this sub-app."""
    app.command("status")(carry_status)
    app.command("collect")(carry_collect)
    app.command("activate")(carry_activate)


register()

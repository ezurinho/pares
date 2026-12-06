"""CLI commands: evidence."""

from __future__ import annotations

from pathlib import Path
import typer
from rich.table import Table
from pares.cli_helpers import (
    _evidence_dir,
    _load,
    _shown,
)
from pares.cli_helpers import console

from pares.commands.shadow import app as shadow_app

app = typer.Typer(add_completion=False, help="Trial inventory, config freeze and shadow book.")

app.add_typer(shadow_app, name="shadow")

def evidence_inventory(
    reports_dir: Path | None = typer.Option(
        None, "--reports-dir", help="Directorio de reportes; por defecto, el de settings."
    ),
    out_dir: Path | None = typer.Option(
        None, "--out-dir", help="Directorio de evidencia; por defecto, docs/evidence."
    ),
    check: bool = typer.Option(
        False, "--check", help="Exit with an error when the registry and reports disagree."
    ),
    config_dir: Path = typer.Option(Path("config"), "--config-dir"),
) -> None:
    """Inventariar los trials guardados y separar OOS de diagnósticos IS."""
    from pares.evidence import (
        REGISTRY_NAME,
        EvidenceError,
        inventory_issues,
        inventory_reports,
        write_inventory,
    )

    cfg = _load(config_dir)
    reports = reports_dir if reports_dir is not None else cfg.reports_dir
    output = _evidence_dir(cfg, out_dir)
    try:
        if check:
            # A gate must not mutate the archive it is checking.
            payload = inventory_reports(reports, registry_path=output / REGISTRY_NAME)
            json_path = markdown_path = None
        else:
            json_path, markdown_path, payload = write_inventory(reports, output)
    except EvidenceError as exc:
        console.print(f"[red]{exc}[/red]")
        raise typer.Exit(code=1) from exc

    summary = payload["summary"]
    table = Table(title="Inventario de trials", header_style="bold")
    table.add_column("Grupo")
    table.add_column("Trials", justify="right")
    table.add_row("OOS performance", str(summary["oos_performance_trials"]))
    table.add_row("  pre-registrados", str(summary["pre_registered_oos_trials"]))
    table.add_row("  exploratorios", str(summary["exploratory_oos_trials"]))
    table.add_row("Screen IS", str(summary["is_selection_trials"]))
    table.add_row("Sensibilidad/potencia IS", str(summary["is_sensitivity_trials"]))
    table.add_row("Otros", str(summary["other_trials"]))
    table.add_row("Total", str(summary["trials_total"]))
    console.print(table)
    console.print(
        f"Reportes: {summary['reports']} · ilegibles: {summary['unreadable_reports']}"
        f" · procedencia {summary['reports_with_provenance']}"
        f" · datos {summary['reports_with_data_hash']}"
        f" · pre-registro {summary['reports_with_preregistration_hash']}"
    )
    console.print(
        f"Registro: {summary['registry_entries']} corridas · reportes registrados "
        f"{summary['registered_reports']} · sin registro {summary['unregistered_reports']} · "
        f"obsoletos {summary['stale_registry_reports']} · solo registro "
        f"{summary['registry_only']}"
    )
    console.print(
        f"Report logs without a manifest: {summary['logs_without_manifest']} "
        "(they do not count as trials)"
    )
    console.print(
        f"Manifests: {summary['manifests_checked']} verified / "
        f"{summary['manifests_missing']} missing / "
        f"{summary['manifests_invalid']} mismatched"
    )
    if summary["unreadable_reports"]:
        console.print("[yellow]Hay reportes ilegibles; revisa `error` en el JSON.[/yellow]")
    if json_path is not None and markdown_path is not None:
        console.print(f"JSON: [bold]{_shown(json_path)}[/bold]")
        console.print(f"Markdown: [bold]{_shown(markdown_path)}[/bold]")
    issues = inventory_issues(payload)
    if check and issues:
        for issue in issues:
            console.print(f"[red]check: {issue}[/red]")
        raise typer.Exit(code=1)
    if check:
        unregistered = summary["unregistered_reports"]
        suffix = (
            f"; {unregistered} report(s) are not registered"
            if unregistered
            else ""
        )
        console.print(f"[green]check: no missing or stale registry entries{suffix}.[/green]")

def evidence_manifests(
    reports_dir: Path | None = typer.Option(
        None, "--reports-dir", help="Reports directory; defaults to settings."
    ),
    write: bool = typer.Option(
        False, "--write", help="Write the missing sidecars, then verify."
    ),
    check: bool = typer.Option(
        False, "--check", help="Report missing or mismatched sidecars; write nothing."
    ),
    config_dir: Path = typer.Option(Path("config"), "--config-dir"),
) -> None:
    """Backfill and verify the manifests next to saved reports."""
    from pares.evidence import (
        EvidenceError,
        inventory_issues,
        inventory_reports,
        write_missing_manifests,
    )

    if not write and not check:
        check = True
    cfg = _load(config_dir)
    reports = reports_dir if reports_dir is not None else cfg.reports_dir
    try:
        written = (
            write_missing_manifests(reports)
            if write
            else {"written": [], "failed": []}
        )
        payload = inventory_reports(reports)
    except EvidenceError as exc:
        console.print(f"[red]{exc}[/red]")
        raise typer.Exit(code=1) from exc

    summary = payload["summary"]
    for name in written["written"]:
        console.print(f"[green]manifest written: {name}[/green]")
    for failure in written["failed"]:
        console.print(
            f"[red]manifest not written: {failure['path']}: {failure['error']}[/red]"
        )
    console.print(
        f"Manifests: {summary['manifests_checked']} verified"
        f" · {summary['manifests_missing']} missing"
        f" · {summary['manifests_invalid']} mismatched"
    )
    issues = inventory_issues(payload)
    if issues or written["failed"]:
        for issue in issues:
            console.print(f"[red]check: {issue}[/red]")
        if check and summary["manifests_missing"]:
            console.print(
                "[yellow]Run `pares evidence manifests --write` to write the "
                "missing sidecars.[/yellow]"
            )
        raise typer.Exit(code=1)
    console.print(
        "[green]check: every report with evidence has a matching manifest.[/green]"
    )

def evidence_freeze(
    evidence_dir: Path | None = typer.Option(
        None, "--evidence-dir", help="Directorio de evidencia; por defecto, docs/evidence."
    ),
    force: bool = typer.Option(False, "--force", help="Rotar un freeze activo distinto."),
    config_dir: Path = typer.Option(Path("config"), "--config-dir"),
) -> None:
    """Congelar las hashes de configuración y el commit de git."""
    from pares.evidence import EvidenceError, freeze_config

    cfg = _load(config_dir)
    output = _evidence_dir(cfg, evidence_dir)
    try:
        active, archive, payload = freeze_config(
            config_dir, output, root=cfg.root, force=force
        )
    except EvidenceError as exc:
        console.print(f"[red]{exc}[/red]")
        raise typer.Exit(code=1) from exc

    table = Table(title="Freeze de configuración", header_style="bold")
    table.add_column("Archivo")
    table.add_column("SHA-256")
    for name, digest in payload["files"].items():
        table.add_row(name, digest[:16] + "…")
    console.print(table)
    console.print(f"Freeze: [bold]{payload['freeze_id']}[/bold]")
    console.print(f"Config combinada: {payload['combined_sha256']}")
    console.print(
        f"Código: {len(payload.get('source') or {})} archivos · "
        f"{str(payload.get('source_combined_sha256') or '—')[:16]}…"
    )
    git = payload.get("git") or {}
    dirty = git.get("dirty")
    console.print(
        f"Git: {git.get('commit') or 'sin repo'} · rama {git.get('branch') or '—'}"
    )
    if dirty:
        console.print(
            "[yellow]El checkout tiene cambios sin commitear; el freeze los registra "
            "como tales.[/yellow]"
        )
    console.print(f"Activo: [bold]{_shown(active)}[/bold]")
    console.print(f"Archivado: [bold]{_shown(archive)}[/bold]")

def evidence_verify(
    freeze: Path | None = typer.Option(
        None, "--freeze", help="Manifiesto; por defecto, docs/evidence/freeze.json."
    ),
    evidence_dir: Path | None = typer.Option(None, "--evidence-dir"),
    config_dir: Path = typer.Option(Path("config"), "--config-dir"),
) -> None:
    """Comprobar que la configuración actual sigue siendo la congelada."""
    from pares.evidence import EvidenceError, verify_freeze, verify_freeze_git

    cfg = _load(config_dir)
    path = freeze if freeze is not None else _evidence_dir(cfg, evidence_dir) / "freeze.json"
    if not path.is_file():
        console.print(f"[red]No existe el freeze: {path}[/red]")
        raise typer.Exit(code=1)
    try:
        mismatches = verify_freeze(path, config_dir)
        mismatches.extend(verify_freeze_git(path, cfg.root))
    except EvidenceError as exc:
        console.print(f"[red]{exc}[/red]")
        raise typer.Exit(code=1) from exc
    if mismatches:
        console.print("[red]La configuración o el código cambiaron desde el freeze:[/red]")
        for mismatch in mismatches:
            console.print(f"  - {mismatch}")
        raise typer.Exit(code=1)
    console.print(f"[green]Freeze válido:[/green] {_shown(path)}")


def register() -> None:
    """Attach the commands to this sub-app."""
    app.command("inventory")(evidence_inventory)
    app.command("manifests")(evidence_manifests)
    app.command("freeze")(evidence_freeze)
    app.command("verify")(evidence_verify)


register()

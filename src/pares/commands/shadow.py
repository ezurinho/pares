"""CLI commands: shadow."""

from __future__ import annotations

import json
from pathlib import Path
import typer
from rich.table import Table
from pares.cli_helpers import (
    _evidence_dir,
    _load,
    _parse_day,
    _shown,
)
from pares.cli_helpers import console

app = typer.Typer(add_completion=False, help="Prospective paper cohorts (no orders).")

def shadow_open(
    start: str = typer.Option(..., "--from", help="Inicio UTC de la IS."),
    days: int | None = typer.Option(None, "--days", help="IS en días; por defecto, la config."),
    oos_days: int | None = typer.Option(None, "--oos-days", help="OOS en días; por defecto, la config."),
    note: str | None = typer.Option(None, "--note", help="Nota de la cohorte."),
    allow_complete: bool = typer.Option(
        False, "--allow-complete", help="Ensayo explícito sobre una ventana ya cerrada."
    ),
    dry_run: bool = typer.Option(False, "--dry-run", help="Calcular sin escribir la cohorte."),
    freeze: Path | None = typer.Option(None, "--freeze"),
    book: Path | None = typer.Option(None, "--book"),
    evidence_dir: Path | None = typer.Option(None, "--evidence-dir"),
    config_dir: Path = typer.Option(Path("config"), "--config-dir"),
) -> None:
    """Abrir una cohorte shadow antes de conocer su OOS."""
    from pares.shadow import ShadowError, open_shadow

    cfg = _load(config_dir)
    base = _evidence_dir(cfg, evidence_dir)
    freeze_path = freeze if freeze is not None else base / "freeze.json"
    book_path = book if book is not None else base / "shadow_book.jsonl"
    try:
        entry = open_shadow(
            cfg,
            config_dir=config_dir,
            start_ms=_parse_day(start),
            days=days,
            oos_days=oos_days,
            freeze_path=freeze_path,
            book_path=book_path,
            allow_complete=allow_complete,
            dry_run=dry_run,
            note=note,
        )
    except (ShadowError, ValueError, KeyError, TypeError, OSError) as exc:
        console.print(f"[red]{exc}[/red]")
        raise typer.Exit(code=1) from exc

    plan = entry["plan"]
    console.print(
        f"[bold]Shadow {entry['id']}[/bold] · {plan['is_start']} → {plan['oos_end']} · "
        f"IS {plan['is_days']} d · OOS {plan['oos_days']} d"
    )
    console.print(
        f"Universo {len(entry['universe'])} · shortlist {len(entry['selection'])} · "
        f"freeze {entry['freeze_id']} · prospectivo {'sí' if entry['prospective'] else 'no'}"
    )
    if entry["selection"]:
        table = Table(title="Selección congelada", header_style="bold")
        table.add_column("Par")
        table.add_column("β", justify="right")
        table.add_column("q", justify="right")
        table.add_column("HL IS", justify="right")
        for pair in entry["selection"]:
            table.add_row(
                f"{pair['a']}–{pair['b']}",
                f"{pair['beta']:.2f}" if pair["beta"] is not None else "—",
                f"{pair['q']:.3f}" if pair["q"] is not None else "—",
                f"{pair['half_life_is_days']:.1f} d"
                if pair["half_life_is_days"] is not None
                else "—",
            )
        console.print(table)
    else:
        console.print("[yellow]La cohorte se abrió sin pares; se liquida como no_trades.[/yellow]")
    if dry_run:
        console.print("[yellow]Dry run: no se escribió el shadow book.[/yellow]")
    elif entry["prospective"]:
        console.print(
            "Cohorte prospectiva registrada antes del primer cierre OOS; no se envió "
            "ninguna orden."
        )
        console.print(f"Libro: [bold]{_shown(book_path)}[/bold]")
    else:
        console.print(
            "[yellow]Ensayo retrospectivo: queda cuarentenado y no entra en los "
            "totales prospectivos.[/yellow]"
        )
        console.print(f"Libro: [bold]{_shown(book_path)}[/bold]")

def shadow_settle(
    shadow_id: str | None = typer.Option(None, "--id", help="Liquidar una cohorte concreta."),
    dry_run: bool = typer.Option(False, "--dry-run", help="Calcular sin escribir la liquidación."),
    book: Path | None = typer.Option(None, "--book"),
    evidence_dir: Path | None = typer.Option(None, "--evidence-dir"),
    config_dir: Path = typer.Option(Path("config"), "--config-dir"),
) -> None:
    """Liquidar cohortes pendientes cuando su OOS ya está completo."""
    from pares.shadow import ShadowError, settle_shadow

    cfg = _load(config_dir)
    base = _evidence_dir(cfg, evidence_dir)
    book_path = book if book is not None else base / "shadow_book.jsonl"
    try:
        result = settle_shadow(
            cfg,
            config_dir=config_dir,
            book_path=book_path,
            shadow_id=shadow_id,
            dry_run=dry_run,
        )
    except ShadowError as exc:
        console.print(f"[red]{exc}[/red]")
        raise typer.Exit(code=1) from exc

    for settlement in result["settled"]:
        status = settlement["status"]
        result_payload = settlement.get("result") or {}
        console.print(
            f"{settlement['id']} · {status} · "
            f"trades {result_payload.get('trades', '—')} · "
            f"neto {result_payload.get('net_usd', '—')}"
        )
        if settlement.get("error"):
            console.print(f"  [red]{settlement['error']}[/red]")
    for pending in result["pending"]:
        console.print(f"[yellow]{pending['id']} pendiente: {pending['reason']}[/yellow]")
    if not result["settled"] and not result["pending"]:
        console.print("No hay cohortes pendientes.")
    if dry_run:
        console.print("[yellow]Dry run: no se escribieron liquidaciones.[/yellow]")
    bad = [s for s in result["settled"] if s["status"] not in {"closed", "no_trades"}]
    if bad:
        raise typer.Exit(code=1)

def shadow_book(
    as_json: bool = typer.Option(False, "--json", help="Imprimir el libro completo como JSON."),
    book: Path | None = typer.Option(None, "--book"),
    evidence_dir: Path | None = typer.Option(None, "--evidence-dir"),
    config_dir: Path = typer.Option(Path("config"), "--config-dir"),
) -> None:
    """Ver el shadow book y sus totales."""
    from pares.shadow import ShadowError, shadow_book_payload

    cfg = _load(config_dir)
    base = _evidence_dir(cfg, evidence_dir)
    book_path = book if book is not None else base / "shadow_book.jsonl"
    try:
        payload = shadow_book_payload(book_path)
    except ShadowError as exc:
        console.print(f"[red]{exc}[/red]")
        raise typer.Exit(code=1) from exc
    if as_json:
        console.print_json(json.dumps(payload, ensure_ascii=False))
        return
    summary = payload["summary"]
    console.print(
        f"Cohortes {summary['entries']} · prospectivas {summary['prospective_entries']} · "
        f"ensayos {summary['rehearsal_entries']} · pendientes {summary['pending']} · "
        f"prospectivas liquidadas {summary['settled']} · ensayos liquidados "
        f"{summary['rehearsal_settled']}"
    )
    console.print(
        f"Prospectivo: trades {summary['trades']} · neto {summary['net_usd']:.2f} USD · "
        f"costes {summary['costs_usd']:.2f} USD"
    )
    if summary["rehearsal_entries"]:
        console.print(
            f"[yellow]Ensayos (fuera de totales): trades {summary['rehearsal_trades']} · "
            f"neto {summary['rehearsal_net_usd']:.2f} USD[/yellow]"
        )
    if not payload["entries"]:
        console.print("El shadow book está vacío.")
        return
    table = Table(title="Shadow book", header_style="bold")
    table.add_column("ID")
    table.add_column("Apertura")
    table.add_column("Ventana OOS")
    table.add_column("Clase")
    table.add_column("Estado")
    table.add_column("Trades", justify="right")
    table.add_column("Neto USD", justify="right")
    for record in payload["entries"]:
        opened = record["opened"]
        settled = record.get("settled") or {}
        result = settled.get("result") or {}
        plan = opened.get("plan") or {}
        table.add_row(
            record["id"],
            opened.get("created_at", "—")[:10],
            f"{plan.get('oos_start', '—')} → {plan.get('oos_end', '—')}",
            "ensayo"
            if opened.get("prospective") is not True
            or opened.get("evidence_class") == "rehearsal"
            else "prospectiva",
            record["status"],
            str(result.get("trades", "—")),
            f"{result.get('net_usd', 0.0):,.2f}" if result else "—",
        )
    console.print(table)


def register() -> None:
    """Attach the commands to this sub-app."""
    app.command("open")(shadow_open)
    app.command("settle")(shadow_settle)
    app.command("book")(shadow_book)


register()

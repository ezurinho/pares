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
    start: str = typer.Option(..., "--from", help="UTC start of the in-sample window."),
    days: int | None = typer.Option(None, "--days", help="In-sample days; defaults to the config."),
    oos_days: int | None = typer.Option(None, "--oos-days", help="Out-of-sample days; defaults to the config."),
    note: str | None = typer.Option(None, "--note", help="Cohort note."),
    allow_complete: bool = typer.Option(
        False, "--allow-complete", help="Explicit trial on a window that already closed."
    ),
    dry_run: bool = typer.Option(False, "--dry-run", help="Calculate without writing the cohort."),
    freeze: Path | None = typer.Option(None, "--freeze"),
    book: Path | None = typer.Option(None, "--book"),
    evidence_dir: Path | None = typer.Option(None, "--evidence-dir"),
    config_dir: Path = typer.Option(Path("config"), "--config-dir"),
) -> None:
    """Open a shadow cohort before its out-of-sample window is known."""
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
        f"Universe {len(entry['universe'])} · shortlist {len(entry['selection'])} · "
        f"freeze {entry['freeze_id']} · prospective {'yes' if entry['prospective'] else 'no'}"
    )
    if entry["selection"]:
        table = Table(title="Frozen selection", header_style="bold")
        table.add_column("Pair")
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
        console.print("[yellow]The cohort opened without pairs; it settles as no_trades.[/yellow]")
    if dry_run:
        console.print("[yellow]Dry run: the shadow book was not written.[/yellow]")
    elif entry["prospective"]:
        console.print(
            "Prospective cohort recorded before the first OOS close; no order was sent."
        )
        console.print(f"Book: [bold]{_shown(book_path)}[/bold]")
    else:
        console.print(
            "[yellow]Retrospective trial: it is quarantined and does not enter the "
            "prospective totals.[/yellow]"
        )
        console.print(f"Book: [bold]{_shown(book_path)}[/bold]")

def shadow_settle(
    shadow_id: str | None = typer.Option(None, "--id", help="Settle one specific cohort."),
    dry_run: bool = typer.Option(False, "--dry-run", help="Calculate without writing the settlement."),
    book: Path | None = typer.Option(None, "--book"),
    evidence_dir: Path | None = typer.Option(None, "--evidence-dir"),
    config_dir: Path = typer.Option(Path("config"), "--config-dir"),
) -> None:
    """Settle pending cohorts once their out-of-sample window is complete."""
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
            f"net {result_payload.get('net_usd', '—')}"
        )
        if settlement.get("error"):
            console.print(f"  [red]{settlement['error']}[/red]")
    for pending in result["pending"]:
        console.print(f"[yellow]{pending['id']} pending: {pending['reason']}[/yellow]")
    if not result["settled"] and not result["pending"]:
        console.print("No pending cohorts.")
    if dry_run:
        console.print("[yellow]Dry run: no settlements were written.[/yellow]")
    bad = [s for s in result["settled"] if s["status"] not in {"closed", "no_trades"}]
    if bad:
        raise typer.Exit(code=1)

def shadow_book(
    as_json: bool = typer.Option(False, "--json", help="Print the full book as JSON."),
    book: Path | None = typer.Option(None, "--book"),
    evidence_dir: Path | None = typer.Option(None, "--evidence-dir"),
    config_dir: Path = typer.Option(Path("config"), "--config-dir"),
) -> None:
    """Show the shadow book and its totals."""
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
        f"Cohorts {summary['entries']} · prospective {summary['prospective_entries']} · "
        f"rehearsals {summary['rehearsal_entries']} · pending {summary['pending']} · "
        f"prospective settled {summary['settled']} · rehearsals settled "
        f"{summary['rehearsal_settled']}"
    )
    console.print(
        f"Prospective: trades {summary['trades']} · net {summary['net_usd']:.2f} USD · "
        f"costs {summary['costs_usd']:.2f} USD"
    )
    if summary["rehearsal_entries"]:
        console.print(
            f"[yellow]Rehearsals (outside totals): trades {summary['rehearsal_trades']} · "
            f"net {summary['rehearsal_net_usd']:.2f} USD[/yellow]"
        )
    if not payload["entries"]:
        console.print("The shadow book is empty.")
        return
    table = Table(title="Shadow book", header_style="bold")
    table.add_column("ID")
    table.add_column("Opened")
    table.add_column("OOS window")
    table.add_column("Class")
    table.add_column("Status")
    table.add_column("Trades", justify="right")
    table.add_column("Net USD", justify="right")
    for record in payload["entries"]:
        opened = record["opened"]
        settled = record.get("settled") or {}
        result = settled.get("result") or {}
        plan = opened.get("plan") or {}
        table.add_row(
            record["id"],
            opened.get("created_at", "—")[:10],
            f"{plan.get('oos_start', '—')} → {plan.get('oos_end', '—')}",
            "rehearsal"
            if opened.get("prospective") is not True
            or opened.get("evidence_class") == "rehearsal"
            else "prospective",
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

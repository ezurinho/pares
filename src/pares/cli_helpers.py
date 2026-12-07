"""Shared CLI helpers: dates, reporting and window planning."""

from __future__ import annotations

from pares.universe import load_latest_snapshot as load_latest_snapshot
from pares.backtest.positive_control import SyntheticSpec as SyntheticControlSpec

from rich.console import Console

from pares.universe import ADV_LOW
from pares.universe import ADV_UNMEASURED
from pares.config.loaders import AppConfig
from pares.config.loaders import ConfigError
from pares.universe import INCLUDED
from pares.universe import LISTED_SHORT
from pares.universe import LISTED_UNKNOWN
from pares.lake.reader import LakeReader
from pares.universe import NO_PERP
from pares.universe import NO_SPOT
from pathlib import Path
from pares.config.models import SymbolSpec
from rich.table import Table
from pares.universe import UniverseSelection
from datetime import datetime
from pares.config.loaders import load_config
import math
from datetime import timezone
import typer

console = Console()

_CONTROL_DEFAULTS = SyntheticControlSpec()

def _parse_day(value: str) -> int:
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise typer.BadParameter(f"invalid date: {value}") from exc
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return int(parsed.timestamp() * 1000)

def _print_positive_control(result) -> None:
    """Print one control result without mixing it with the real study."""
    table = Table(title="Synthetic positive control", header_style="bold")
    table.add_column("Check")
    table.add_column("Status")
    table.add_column("Detail")
    for check in result.checks:
        table.add_row(
            check.label,
            "pass" if check.passed else "fail",
            check.detail,
        )
    console.print(table)
    if result.planted_pair is not None:
        pair = result.planted_pair
        console.print(
            f"Planted pair: {pair.a}–{pair.b} · β {pair.beta:.3f} · "
            f"HL {pair.half_life_days:.2f} d · q {pair.q:.3f}"
        )
    if result.base is not None:
        console.print(
            f"Engine: net {result.base.net_usd:,.2f} USD · "
            f"{result.base.trades_count} trades · Sharpe {result.base_sharpe:.2f} · "
            f"stress {result.stress.net_usd:,.2f} USD"
            if result.stress is not None
            else f"Engine: net {result.base.net_usd:,.2f} USD · "
            f"{result.base.trades_count} trades"
        )
    if result.error:
        console.print(f"[red]Error: {result.error}[/red]")
    if result.passed:
        console.print(
            "[green]Synthetic positive control: PASS[/green] · real autopsy interpretable"
        )
    else:
        console.print(
            "[red]Synthetic positive control: FAIL[/red] · real autopsy NOT interpretable"
        )

def _load(config_dir: Path) -> AppConfig:
    try:
        return load_config(config_dir)
    except ConfigError as exc:
        console.print(f"[red]config error:[/red] {exc}")
        raise typer.Exit(code=2) from exc

def _fmt_day(ts: int | None) -> str:
    if ts is None:
        return "-"
    return datetime.fromtimestamp(ts / 1000, timezone.utc).strftime("%Y-%m-%d")

def _json_safe(value):
    """Replace non-finite floats with null so the report is strict JSON."""
    if isinstance(value, float):
        return value if math.isfinite(value) else None
    if isinstance(value, dict):
        return {key: _json_safe(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json_safe(item) for item in value]
    return value

def _shown(path: Path) -> str:
    try:
        return str(path.relative_to(Path.cwd()))
    except ValueError:
        return str(path)

def _universe_status(selection: UniverseSelection, decision) -> str:
    if decision.reason == INCLUDED:
        return "entra"
    if decision.reason == NO_PERP:
        return "fuera: sin instrumento perp"
    if decision.reason == NO_SPOT:
        return "fuera: sin instrumento spot"
    if decision.reason == LISTED_UNKNOWN:
        return "fuera: listTime desconocido"
    if decision.reason == LISTED_SHORT:
        days = decision.listed_days if decision.listed_days is not None else 0.0
        if days < 0:
            return "fuera: listado posterior a la ventana"
        return f"fuera: listado {days:,.0f} d < {selection.min_listed_days} d"
    if decision.reason == ADV_UNMEASURED:
        return f"fuera: ADV sin {selection.min_adv_days} d completos"
    if decision.reason == ADV_LOW:
        adv = decision.adv_usd or 0.0
        floor = selection.min_adv_usd / 1e6
        return f"fuera: ADV {adv / 1e6:,.1f} M < {floor:,.0f} M"
    return f"fuera: {decision.reason}"

def _window_has_bars(
    reader: LakeReader,
    *,
    venue: str,
    market: str,
    symbols: list[str],
    start_ms: int,
    end_ms: int,
) -> bool:
    """True when at least one declared symbol has bars overlapping the window."""
    for symbol in symbols:
        first = reader.first_bar_ts(
            venue=venue, market=market, symbol=symbol, timeframe="1h"
        )
        last = reader.last_bar_ts(
            venue=venue, market=market, symbol=symbol, timeframe="1h"
        )
        if first is not None and last is not None and last >= start_ms and first < end_ms:
            return True
    return False

def _print_universe(selection: UniverseSelection) -> None:
    table = Table(
        title=(
            f"Universo de la ventana "
            f"({len(selection.symbols)}/{len(selection.decisions)})"
        ),
        header_style="bold",
    )
    table.add_column("Símbolo")
    table.add_column("Listado", justify="right")
    table.add_column(f"ADV {selection.adv_days} d", justify="right")
    table.add_column("Estado")
    for decision in selection.decisions:
        listed = (
            "—"
            if decision.listed_days is None or decision.listed_days < 0
            else f"{decision.listed_days:,.0f} d"
        )
        adv = (
            "—"
            if decision.adv_usd is None or decision.adv_days == 0
            else f"{decision.adv_usd / 1e6:,.1f} M"
        )
        style = "green" if decision.included else "dim"
        status = _universe_status(selection, decision)
        table.add_row(decision.symbol, listed, adv, f"[{style}]{status}[/{style}]")
    console.print(table)

def plan_windows(
    first_ts: int | None,
    last_ts: int | None,
    start_ms: int,
    end_ms: int,
    step_ms: int,
) -> list[tuple[int, int]]:
    """Ranges still missing for a series, on both ends.

    A short first download (a one-week smoke run) must not block the full
    history later: resume fills backwards *and* forwards, otherwise a series
    can never reach the requested start date.
    """
    if first_ts is None or last_ts is None:
        return [(start_ms, end_ms)] if end_ms > start_ms else []

    windows: list[tuple[int, int]] = []
    if start_ms < first_ts:
        backward_end = min(first_ts - step_ms, end_ms)
        if backward_end >= start_ms:
            windows.append((start_ms, backward_end))

    forward_start = max(start_ms, last_ts + step_ms)
    if forward_start < end_ms:
        windows.append((forward_start, end_ms))
    return windows

def _names(raw: str | None) -> list[str]:
    if not raw:
        return []
    return [name.strip().upper() for name in raw.split(",") if name.strip()]

def _select_symbols(cfg: AppConfig, only: str | None, limit: int | None) -> list[SymbolSpec]:
    specs = cfg.universe.symbols
    if only:
        wanted = {name.strip().upper() for name in only.split(",") if name.strip()}
        unknown = wanted - {spec.symbol for spec in specs}
        if unknown:
            raise typer.BadParameter(f"symbols not in universe: {', '.join(sorted(unknown))}")
        specs = [spec for spec in specs if spec.symbol in wanted]
    if limit is not None:
        specs = specs[:limit]
    return specs

def _git_commit() -> str:
    import subprocess

    try:
        result = subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"],
            capture_output=True,
            text=True,
            check=True,
        )
        return result.stdout.strip() or "unknown"
    except (OSError, subprocess.CalledProcessError):
        return "unknown"

def _record_trial(
    meta: dict,
    path: Path,
    *,
    kind: str,
    cfg: AppConfig,
    trial_count: int,
    bucket: str,
    pre_registered: bool = False,
) -> None:
    """Append the run to the registry; a failure must not pass silently."""
    from pares.evidence import EvidenceError, record_run

    try:
        record_run(
            meta,
            path,
            kind=kind,
            evidence_dir=cfg.evidence_dir,
            trial_count=trial_count,
            bucket=bucket,
            pre_registered=pre_registered,
        )
    except (EvidenceError, OSError) as exc:
        console.print(f"[red]No se pudo registrar el trial: {exc}[/red]")
        raise typer.Exit(code=1) from exc

def _evidence_dir(cfg: AppConfig, override: Path | None) -> Path:
    return override if override is not None else cfg.evidence_dir
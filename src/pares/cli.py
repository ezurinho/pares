"""Command line entrypoints for Phase 1: backfill and verify-data."""

from __future__ import annotations

import hashlib
import json
import math
import shlex
import sys
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import typer
from rich.console import Console
from rich.table import Table

from pares.config.loaders import AppConfig, ConfigError, load_config
from pares.config.models import SymbolSpec
from pares.backtest.positive_control import SyntheticSpec as SyntheticControlSpec
from pares.domain.money import from_micro
from pares.domain.types import Market, timeframe_ms
from pares.lake.reader import LakeReader
from pares.lake.writer import LakeWriter
from pares.quality.checks import (
    check_bars,
    check_funding,
    compare_venues,
)
from pares.quality.report import build_report, print_report, write_report
from pares.universe import (
    ADV_LOW,
    ADV_UNMEASURED,
    INCLUDED,
    LISTED_SHORT,
    LISTED_UNKNOWN,
    NO_PERP,
    NO_SPOT,
    UniverseSelection,
    build_universe_report,
    load_latest_snapshot,
    load_snapshot,
    select_universe,
    snapshot_from_instruments,
    write_snapshot,
)
from pares.venues import build_venue
from pares.venues.base import VenueError

app = typer.Typer(add_completion=False, help="Statistical arbitrage research system (paper only).")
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
    table = Table(title="Control positivo sintético", header_style="bold")
    table.add_column("Chequeo")
    table.add_column("Estado")
    table.add_column("Detalle")
    for check in result.checks:
        table.add_row(
            check.label,
            "pasa" if check.passed else "falla",
            check.detail,
        )
    console.print(table)
    if result.planted_pair is not None:
        pair = result.planted_pair
        console.print(
            f"Par plantado: {pair.a}–{pair.b} · β {pair.beta:.3f} · "
            f"HL {pair.half_life_days:.2f} d · q {pair.q:.3f}"
        )
    if result.base is not None:
        console.print(
            f"Motor: neto {result.base.net_usd:,.2f} USD · "
            f"{result.base.trades_count} trades · Sharpe {result.base_sharpe:.2f} · "
            f"estrés {result.stress.net_usd:,.2f} USD"
            if result.stress is not None
            else f"Motor: neto {result.base.net_usd:,.2f} USD · "
            f"{result.base.trades_count} trades"
        )
    if result.error:
        console.print(f"[red]Error: {result.error}[/red]")
    if result.passed:
        console.print(
            "[green]Control positivo: PASA[/green] · autopsia real interpretable"
        )
    else:
        console.print(
            "[red]Control positivo: FALLA[/red] · autopsia real NO interpretable"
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


@app.command()
def backfill(
    timeframe: str = typer.Option("1h", "--timeframe", "-t", help="Candle size, e.g. 1h."),
    start: str = typer.Option("2023-01-01", "--from", help="UTC start date (YYYY-MM-DD)."),
    end: str | None = typer.Option(None, "--to", help="UTC end date; defaults to now."),
    markets: str = typer.Option("spot,perp", "--markets", help="Comma separated: spot,perp."),
    symbols: str | None = typer.Option(None, "--symbols", help="Comma separated subset."),
    max_symbols: int | None = typer.Option(None, "--max-symbols", help="Limit for a smoke run."),
    funding: bool = typer.Option(True, "--funding/--no-funding", help="Collect funding rates."),
    venue: str | None = typer.Option(None, "--venue", help="Override the primary venue."),
    config_dir: Path = typer.Option(Path("config"), "--config-dir"),
) -> None:
    """Download and persist OHLCV (and funding) history. Idempotent and resumable."""
    timeframe_ms(timeframe)  # fail fast on an unsupported timeframe
    cfg = _load(config_dir)
    venue_name = venue or cfg.settings.primary_venue
    specs = _select_symbols(cfg, symbols, max_symbols)

    wanted = {m.strip().lower() for m in markets.split(",") if m.strip()}
    unknown = wanted - {"spot", "perp"}
    if unknown:
        raise typer.BadParameter(f"unknown markets: {', '.join(sorted(unknown))}")

    start_ms = _parse_day(start)
    end_ms = _parse_day(end) if end else int(datetime.now(timezone.utc).timestamp() * 1000)
    if end_ms <= start_ms:
        raise typer.BadParameter("--to must be after --from")

    reader = LakeReader(cfg.lake_dir)
    writer = LakeWriter(cfg.lake_dir)
    client = build_venue(venue_name, cfg.settings)
    step = timeframe_ms(timeframe)

    failures = 0
    for spec in specs:
        for market in (Market.SPOT, Market.PERP):
            if market.value not in wanted:
                continue
            inst_id = spec.spot_id(venue_name) if market is Market.SPOT else spec.perp_id(venue_name)
            first = reader.first_bar_ts(
                venue=venue_name, market=market.value, symbol=spec.symbol, timeframe=timeframe
            )
            last = reader.last_bar_ts(
                venue=venue_name, market=market.value, symbol=spec.symbol, timeframe=timeframe
            )
            windows = plan_windows(first, last, start_ms, end_ms, step)
            if not windows:
                console.print(
                    f"[dim]{spec.symbol:5s} {market.value:4s} al día "
                    f"({_fmt_day(first)} → {_fmt_day(last)})[/dim]"
                )
                continue
            try:
                bars = []
                for window_start, window_end in windows:
                    bars.extend(
                        client.candles(
                            inst_id=inst_id,
                            symbol=spec.symbol,
                            market=market,
                            timeframe=timeframe,
                            start_ms=window_start,
                            end_ms=window_end,
                        )
                    )
            except VenueError as exc:
                failures += 1
                console.print(f"[red]{spec.symbol} {market.value}: {exc}[/red]")
                continue
            result = writer.append_bars(
                venue=venue_name,
                market=market,
                symbol=spec.symbol,
                timeframe=timeframe,
                bars=bars,
            )
            console.print(
                f"[cyan]{spec.symbol:5s} {market.value:4s}[/cyan] "
                f"+{result.added:>6,} nuevas · {result.total:>7,} total"
                + (f" · [yellow]{result.rejected} rechazadas[/yellow]" if result.rejected else "")
            )

        if funding and "perp" in wanted:
            inst_id = spec.perp_id(venue_name)
            # Only venues with a documented history cap are truncated; Gate keeps
            # serving the full range, which is exactly why it is collected.
            lookback_days = getattr(client, "funding_lookback_days", None)
            funding_start = start_ms
            if lookback_days:
                funding_start = max(start_ms, end_ms - lookback_days * 24 * 3600 * 1000)
                if funding_start > start_ms:
                    console.print(
                        f"[dim]{spec.symbol} funding: el venue solo publica "
                        f"{lookback_days} días ({_fmt_day(funding_start)} en adelante)[/dim]"
                    )
            try:
                rates = client.funding(
                    inst_id=inst_id, symbol=spec.symbol, start_ms=funding_start, end_ms=end_ms
                )
            except VenueError as exc:
                failures += 1
                console.print(f"[red]{spec.symbol} funding: {exc}[/red]")
                continue
            fresult = writer.append_funding(venue=venue_name, symbol=spec.symbol, rates=rates)
            console.print(
                f"[magenta]{spec.symbol:5s} funding[/magenta] "
                f"+{fresult.added:>4,} nuevas · {fresult.total:>5,} total"
            )

    if failures:
        console.print(f"\n[yellow]{failures} series fallaron; se puede relanzar sin duplicar.[/yellow]")
        raise typer.Exit(code=1)


@app.command("verify-data")
def verify_data(
    timeframe: str = typer.Option("1h", "--timeframe"),
    config_dir: Path = typer.Option(Path("config"), "--config-dir"),
    cross_venue: bool = typer.Option(True, "--cross-venue/--no-cross-venue"),
) -> None:
    """Run the quality gate over every series in the lake."""
    cfg = _load(config_dir)
    reader = LakeReader(cfg.lake_dir)
    all_series = [s for s in reader.list_series() if s.market in {"spot", "perp"}]
    series = [s for s in all_series if s.timeframe != "funding"]
    funding_series = [s for s in all_series if s.timeframe == "funding"]
    if not all_series:
        console.print("[yellow]El lake está vacío: ejecutá `pares backfill` primero.[/yellow]")
        raise typer.Exit(code=1)

    results = []
    for ref in series:
        frame = reader.read_bars(
            venue=ref.venue,
            market=ref.market,
            symbol=ref.symbol,
            timeframe=ref.timeframe,
        )
        results.append(
            check_bars(
                frame,
                name=f"{ref.venue}/{ref.market}/{ref.symbol}/{ref.timeframe}",
                timeframe=ref.timeframe,
            )
        )

    # funding series live under perp/<symbol>/funding.parquet
    for ref in funding_series:
        frame = reader.read_funding(venue=ref.venue, symbol=ref.symbol)
        results.append(
            check_funding(frame, name=f"{ref.venue}/funding/{ref.symbol}", interval_h=8)
        )

    if cross_venue:
        symbols = sorted({ref.symbol for ref in series if ref.market == "spot"})
        for symbol in symbols:
            okx = reader.read_bars(
                venue="okx", market="spot", symbol=symbol, timeframe=timeframe
            )
            gate = reader.read_bars(
                venue="gate", market="spot", symbol=symbol, timeframe=timeframe
            )
            if okx.empty or gate.empty:
                continue
            results.append(
                compare_venues(
                    okx, gate, name=f"basis okx-vs-gate/{symbol}", symbol=symbol
                )
            )

    report = build_report(results)
    path = write_report(report, cfg.quality_dir)
    print_report(report)
    console.print(f"\nReporte: [bold]{path}[/bold]")
    if not report.passed:
        raise typer.Exit(code=1)


@app.command()
def instruments(
    venue: str | None = typer.Option(None, "--venue", help="Override the primary venue."),
    config_dir: Path = typer.Option(Path("config"), "--config-dir"),
) -> None:
    """Snapshot live instruments (listTime, tick/lot, ctVal) for the universe rule."""
    cfg = _load(config_dir)
    venue_name = venue or cfg.settings.primary_venue
    if venue_name not in {"okx", "gate"}:
        raise typer.BadParameter("venue must be okx or gate")
    client = build_venue(venue_name, cfg.settings)
    captured = int(datetime.now(timezone.utc).timestamp() * 1000)
    found = []
    counts: dict[str, int] = {}
    for market in (Market.SPOT, Market.PERP):
        try:
            rows = client.instruments(market)
        except VenueError as exc:
            console.print(f"[red]{venue_name} {market.value}: {exc}[/red]")
            raise typer.Exit(code=1) from exc
        counts[market.value] = len(rows)
        found.extend(rows)
    try:
        snapshot = snapshot_from_instruments(
            found, venue=venue_name, captured_ms=captured
        )
        path = write_snapshot(cfg.universe_dir, snapshot)
    except ValueError as exc:
        console.print(f"[red]{exc}[/red]")
        raise typer.Exit(code=1) from exc

    spot = snapshot.by_market("spot")
    perp = snapshot.by_market("perp")
    both = listed = 0
    missing: list[str] = []
    for spec in cfg.universe.symbols:
        spot_record = spot.get(spec.spot_id(venue_name))
        perp_record = perp.get(spec.perp_id(venue_name))
        if spot_record is not None and perp_record is not None:
            both += 1
        else:
            missing.append(spec.symbol)
        if perp_record is not None and perp_record.listed_ts is not None:
            listed += 1

    console.print(
        f"\n[bold]{venue_name.upper()} instruments[/bold] · "
        f"spot {counts.get('spot', 0):,} · perp {counts.get('perp', 0):,} · "
        f"snapshot {snapshot.summary()['captured']}"
    )
    console.print(
        f"Universo: {both}/{len(cfg.universe.symbols)} con spot+perp · "
        f"{listed}/{len(cfg.universe.symbols)} con listTime en perp"
    )
    if missing:
        console.print(f"[yellow]Faltan en el snapshot: {', '.join(missing)}[/yellow]")
    if venue_name == "gate":
        console.print(
            "[yellow]Gate no publica listTime: el snapshot sirve para tick/lot, "
            "no para la regla de listado.[/yellow]"
        )
    console.print(f"Guardado: [bold]{_shown(path)}[/bold]")


@app.command()
def screen(
    start: str = typer.Option("2023-01-01", "--from", help="UTC start of the in-sample window."),
    days: int | None = typer.Option(None, "--days", help="Window length; defaults to walkforward.is_days."),
    market: str = typer.Option("perp", "--market", help="spot or perp."),
    venue: str | None = typer.Option(None, "--venue", help="Override the primary venue."),
    min_corr: float | None = typer.Option(None, "--min-corr", help="Daily-return correlation floor."),
    fdr_q: float | None = typer.Option(None, "--fdr-q", help="Benjamini-Hochberg q level."),
    min_obs: int = typer.Option(150, "--min-obs", help="Daily closes required per symbol and pair."),
    symbols: str | None = typer.Option(None, "--symbols", help="Comma separated subset."),
    exclude: str | None = typer.Option(None, "--exclude", help="Comma separated symbols to leave out."),
    snapshot: Path | None = typer.Option(None, "--snapshot", help="Instrument snapshot; defaults to the latest for the venue."),
    universe_filter: bool = typer.Option(True, "--universe-filter/--no-universe-filter", help="Apply listTime >= 365 d, ADV 30 d >= 25M and spot+perp."),
    top: int = typer.Option(0, "--top", help="Rows shown in the shortlist; 0 means all."),
    save: bool = typer.Option(True, "--save/--no-save", help="Write the JSON report."),
    config_dir: Path = typer.Option(Path("config"), "--config-dir"),
) -> None:
    """Screen pairs for one in-sample window (Phase 2, step 1)."""
    # Imported here so `pares --help` and the data commands do not pay for
    # statsmodels/scipy (several seconds) on every invocation.
    from pares.stats.screen import (
        DAY_MS,
        as_dict,
        daily_closes,
        screen_levels,
    )

    cfg = _load(config_dir)
    if market not in {"spot", "perp"}:
        raise typer.BadParameter("market must be spot or perp")

    window_days = days or cfg.strategy.walkforward.is_days
    if window_days < 30:
        raise typer.BadParameter("--days must be at least 30")
    if min_obs > window_days:
        raise typer.BadParameter("--min-obs cannot exceed the window length")

    from pares.backtest.walkforward import screen_params_from_config

    params = screen_params_from_config(
        cfg,
        is_days=window_days,
        min_obs=min_obs,
        min_corr=min_corr,
        fdr_q=fdr_q,
    )

    venue_name = venue or cfg.settings.primary_venue
    start_ms = _parse_day(start)
    end_ms = start_ms + window_days * DAY_MS
    reader = LakeReader(cfg.lake_dir)
    all_symbols = [spec.symbol for spec in cfg.universe.symbols]
    selected = _names(symbols)
    excluded = _names(exclude)
    unknown = (set(selected) | set(excluded)) - set(all_symbols)
    if unknown:
        raise typer.BadParameter(f"symbols not in universe: {', '.join(sorted(unknown))}")
    declared = [
        spec
        for spec in cfg.universe.symbols
        if (not selected or spec.symbol in selected) and spec.symbol not in excluded
    ]
    if len(declared) < 2:
        raise typer.BadParameter("at least two symbols are needed")

    universe_selection: UniverseSelection | None = None
    if universe_filter:
        try:
            snapshot_obj = (
                load_snapshot(snapshot)
                if snapshot is not None
                else load_latest_snapshot(cfg.universe_dir, venue_name)
            )
        except (ValueError, KeyError, TypeError) as exc:
            console.print(f"[red]Snapshot de instruments inválido: {exc}[/red]")
            raise typer.Exit(code=1) from exc
        if snapshot_obj is None:
            console.print(
                f"[red]No hay snapshot de instruments para {venue_name}.[/red] "
                f"Corré `pares instruments --venue {venue_name}` primero, o usá "
                "--no-universe-filter para una corrida diagnóstica."
            )
            raise typer.Exit(code=1)
        try:
            universe_selection = select_universe(
                reader,
                declared,
                snapshot_obj,
                as_of_ms=start_ms,
                filters=cfg.universe.universe_filters,
                venue=venue_name,
                market=market,
            )
        except ValueError as exc:
            console.print(f"[red]{exc}[/red]")
            raise typer.Exit(code=1) from exc
        symbols = list(universe_selection.symbols)
    else:
        symbols = [spec.symbol for spec in declared]

    if len(symbols) < 2:
        if universe_selection is not None:
            if not _window_has_bars(
                reader,
                venue=venue_name,
                market=market,
                symbols=[spec.symbol for spec in declared],
                start_ms=start_ms,
                end_ms=end_ms,
            ):
                console.print(
                    f"[yellow]No hay velas {venue_name}/{market} en esa ventana: "
                    "revisá el lake, el venue o la fecha.[/yellow]"
                )
                raise typer.Exit(code=1)
            _print_universe(universe_selection)
            console.print(
                "[red]El filtro de universo deja menos de dos símbolos; "
                "no hay nada que screenear.[/red]"
            )
        else:
            console.print("[red]Se necesitan al menos dos símbolos.[/red]")
        raise typer.Exit(code=1)

    levels = daily_closes(
        reader,
        venue=venue_name,
        market=market,
        symbols=symbols,
        start_ms=start_ms,
        end_ms=end_ms,
    )
    if levels.empty:
        console.print(
            f"[yellow]No hay velas {venue_name}/{market} en esa ventana: "
            f"revisá el lake, el venue o la fecha.[/yellow]"
        )
        raise typer.Exit(code=1)

    try:
        result = screen_levels(
            levels,
            params,
            universe=symbols,
            venue=venue_name,
            market=market,
            start_ms=start_ms,
            end_ms=end_ms,
            days=window_days,
        )
    except ValueError as exc:
        console.print(f"[yellow]{exc}[/yellow]")
        raise typer.Exit(code=1) from exc

    console.print(
        f"\n[bold]Ventana IS[/bold] {start} → {_fmt_day(end_ms)} · {window_days} d · "
        f"{venue_name}/{market}"
    )
    if universe_selection is not None:
        summary = universe_selection.snapshot.summary()
        console.print(
            f"[bold]Universo[/bold] {len(universe_selection.decisions)} declarados → "
            f"{len(symbols)} incluidos · snapshot {summary['captured']} · "
            f"ADV {universe_selection.adv_days} d "
            f"[{_fmt_day(universe_selection.adv_start_ms)}, "
            f"{_fmt_day(universe_selection.adv_end_ms)}) · "
            "listado ≥ "
            f"{universe_selection.min_listed_days} d"
        )
        _print_universe(universe_selection)
    else:
        console.print(
            "[yellow]Filtro de universo desactivado: se usan los símbolos "
            f"declarados ({len(symbols)}).[/yellow]"
        )
    if result.no_data:
        console.print(
            f"[dim]Sin datos en la ventana (no cotizaban o el lake no llega): "
            f"{', '.join(result.no_data)}[/dim]"
        )
    if result.dropped:
        console.print(
            f"[dim]Con menos de {min_obs} cierres diarios: {', '.join(result.dropped)}[/dim]"
        )

    stages = Table(box=None, pad_edge=False, show_header=True, header_style="bold")
    stages.add_column("Etapa")
    stages.add_column("Cuenta", justify="right")
    stages.add_row(
        "Universo incluido" if universe_selection is not None else "Símbolos declarados",
        str(len(symbols)),
    )
    stages.add_row(f"Símbolos con ≥{min_obs} cierres diarios", str(len(result.symbols)))
    stages.add_row("Pares posibles", str(result.pairs_total))
    stages.add_row(f"Correlación diaria ≥ {params.min_corr:.2f}", str(result.pairs_corr))
    stages.add_row("Engle-Granger con datos suficientes", str(result.pairs_tested))
    stages.add_row(f"p(EG) ≤ {params.eg_alpha:.2f}", str(result.eg_pass))
    stages.add_row(f"q(BH) ≤ {params.fdr_q:.2f}", str(result.fdr_pass))
    stages.add_row("Pasan OU (φ, t, half-life)", str(result.ou_pass))
    stages.add_row(
        f"ADF < {params.adf_alpha:.2f} y KPSS > {params.kpss_alpha:.2f}",
        str(result.stationarity_pass),
    )
    stages.add_row(
        f"β sin divergencia (> {params.max_beta_divergence:.0%})",
        f"[bold]{result.passed}[/bold]",
    )
    console.print(stages)

    if result.shortlist:
        shown = len(result.shortlist) if top <= 0 else min(top, len(result.shortlist))
        title = f"Cortos que pasan ({len(result.shortlist)})"
        if shown < len(result.shortlist):
            title += f" · mostrando {shown}"
        table = Table(title=title, header_style="bold")
        table.add_column("Par")
        table.add_column("β", justify="right")
        table.add_column("β_TLS", justify="right")
        table.add_column("div", justify="right")
        table.add_column("p(EG)", justify="right")
        table.add_column("q(BH)", justify="right")
        table.add_column("p(rev)", justify="right")
        table.add_column("half-life", justify="right")
        table.add_column("t(φ)", justify="right")
        for pair in result.shortlist[:shown]:
            half_life = (
                f"{pair.half_life_days:,.1f} d" if math.isfinite(pair.half_life_days) else "—"
            )
            table.add_row(
                f"{pair.a}–{pair.b}",
                f"{pair.beta:.2f}",
                f"{pair.beta_tls:.2f}",
                f"{pair.beta_divergence:.0%}",
                f"{pair.eg_p:.4f}",
                f"{pair.q:.3f}",
                (f"{pair.reverse_eg_p:.3f}" if math.isfinite(pair.reverse_eg_p) else "—"),
                half_life,
                f"{pair.phi_tstat:.1f}",
            )
        console.print(table)
        flagged = [pair for pair in result.pairs if pair.flagged_for_beta]
        if flagged:
            detail = ", ".join(
                f"{pair.a}–{pair.b} {pair.beta_divergence:.0%}" for pair in flagged
            )
            console.print(
                f"[dim]Marcados por β (TLS vs OLS > "
                f"{params.max_beta_divergence:.0%}, no se operan): {detail}[/dim]"
            )
        legs: dict[str, int] = {}
        for pair in result.shortlist:
            for symbol in (pair.a, pair.b):
                legs[symbol] = legs.get(symbol, 0) + 1
        shared = ", ".join(
            f"{symbol} {count}"
            for symbol, count in sorted(legs.items(), key=lambda item: (-item[1], item[0]))[:4]
        )
        console.print(
            f"[dim]Concentración del shortlist (veces que aparece cada pata): {shared}[/dim]"
        )
        one_way = [pair for pair in result.shortlist if pair.direction_dependent]
        if one_way:
            console.print(
                f"[dim]{len(one_way)} de {len(result.shortlist)} no rechazan EG en la "
                f"dirección inversa (p > {params.reverse_eg_alpha:.2f}); A→B está fijada "
                "por el diseño y no se exige bidireccionalidad.[/dim]"
            )
    else:
        console.print(
            "[yellow]Ningún par pasa el embudo en esta ventana.[/yellow] "
            "Eso también es un resultado: se reporta tal cual, no se baja el umbral."
        )

    console.print(
        f"[dim]Hurst {params.hurst_filter} · HL ≤ {params.max_half_life_days:.0f} d "
        f"(techo ADF/KPSS {params.adf_kpss_ceiling_days:.0f} d) · EG A→B con reverso "
        f"reportado · β divergente: {params.beta_divergence_action} · β y half-life "
        f"son de la ventana IS; el walk-forward OOS está en `pares walkforward`.[/dim]"
    )

    if save:
        from pares.evidence import lake_file_hashes, report_meta

        reports = Path(cfg.settings.reports_dir)
        reports.mkdir(parents=True, exist_ok=True)
        path = reports / f"screen_{venue_name}_{market}_{start}_{window_days}d.json"
        payload = as_dict(result, params)
        screen_meta = report_meta(
            config_dir,
            cfg.root,
            command="pares " + " ".join(shlex.quote(arg) for arg in sys.argv[1:]),
            data_files=lake_file_hashes(
                cfg.lake_dir, venue=venue_name, market=market, symbols=symbols
            ),
        )
        payload["meta"] = {
            "generated": screen_meta["generated"],
            "commit": (screen_meta.get("git") or {}).get("commit"),
            "command": screen_meta["command"],
            "evidence": screen_meta,
        }
        payload["universe"] = build_universe_report(
            universe_selection,
            declared=declared,
            included=symbols,
            requested=selected,
            excluded=excluded,
        )
        path.write_text(
            json.dumps(payload, indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )
        _record_trial(
            payload["meta"]["evidence"],
            path,
            kind="screen",
            cfg=cfg,
            trial_count=1,
            bucket="is_selection",
        )
        console.print(f"Reporte: [bold]{path}[/bold]")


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


@app.command()
def stability(
    start: str = typer.Option("2023-01-01", "--from", help="UTC start of the first IS window."),
    windows: int = typer.Option(41, "--windows", help="Number of IS windows to run."),
    days: int | None = typer.Option(None, "--days", help="IS length; defaults to walkforward.is_days."),
    step: int | None = typer.Option(None, "--step", help="Window step; defaults to walkforward.step_days."),
    market: str = typer.Option("perp", "--market", help="spot or perp."),
    venue: str | None = typer.Option(None, "--venue", help="Override the primary venue."),
    symbols: str | None = typer.Option(None, "--symbols", help="Comma separated subset."),
    exclude: str | None = typer.Option(None, "--exclude", help="Comma separated symbols to leave out."),
    snapshot: Path | None = typer.Option(None, "--snapshot", help="Instrument snapshot; defaults to the latest for the venue."),
    universe_filter: bool = typer.Option(
        True,
        "--universe-filter/--no-universe-filter",
        help="Apply listTime >= 365 d, ADV 30 d >= 25M and spot+perp per window.",
    ),
    grid: bool = typer.Option(True, "--grid/--no-grid", help="Run the threshold sensitivity grid."),
    null_reps: int = typer.Option(0, "--null-reps", help="Synthetic factor panels for the null; 0 skips."),
    power_reps: int = typer.Option(0, "--power-reps", help="Reps per planted half-life; 0 skips."),
    placebo_reps: int = typer.Option(20, "--placebo-reps", help="Independent-walk placebo panels."),
    power_pair: str = typer.Option("SOL,ADA", "--power-pair", help="Two symbols to plant a pair in."),
    seed: int = typer.Option(7, "--seed", help="Seed for the synthetic panels."),
    save: bool = typer.Option(True, "--save/--no-save", help="Write the JSON report."),
    output: Path | None = typer.Option(
        None, "--output", help="JSON path; defaults to the stability report name."
    ),
    report: Path | None = typer.Option(None, "--report", help="Write a Markdown report here."),
    config_dir: Path = typer.Option(Path("config"), "--config-dir"),
) -> None:
    """Run the screening on every IS window and calibrate the funnel.

    Answers whether the current shortlist is stable across windows and whether
    the funnel invents pairs on data with no cointegration. It is in-sample and
    daily: no OOS return, no costs, no frozen parameters.
    """
    from dataclasses import asdict
    from itertools import combinations

    from pares.stats.screen import DAY_MS, daily_closes
    from pares.stats.stability import (
        adjacent_jaccard,
        default_report_filename,
        fit_factor_model,
        independent_walk_placebo,
        jaccard_by_lag,
        null_calibration,
        persistence,
        power_curve,
        render_markdown,
        run_selections,
        sensitivity_grid,
        walkforward_power,
        window_specs,
    )

    cfg = _load(config_dir)
    if market not in {"spot", "perp"}:
        raise typer.BadParameter("market must be spot or perp")
    if windows < 2:
        raise typer.BadParameter(
            "--windows must be at least 2; use `pares screen` for a single window"
        )
    if null_reps < 0 or power_reps < 0 or placebo_reps < 0:
        raise typer.BadParameter("repetitions cannot be negative")

    window_days = days or cfg.strategy.walkforward.is_days
    step_days = step or cfg.strategy.walkforward.step_days
    if window_days < 30:
        raise typer.BadParameter("--days must be at least 30")

    from pares.backtest.walkforward import screen_params_from_config

    params = screen_params_from_config(cfg, is_days=window_days)

    universe = [spec.symbol for spec in cfg.universe.symbols]
    selected = _names(symbols)
    excluded = _names(exclude)
    unknown = (set(selected) | set(excluded)) - set(universe)
    if unknown:
        raise typer.BadParameter(f"symbols not in universe: {', '.join(sorted(unknown))}")
    chosen = [symbol for symbol in universe if (not selected or symbol in selected)]
    chosen = [symbol for symbol in chosen if symbol not in excluded]
    if len(chosen) < 2:
        raise typer.BadParameter("at least two symbols are needed")

    venue_name = venue or cfg.settings.primary_venue
    start_ms = _parse_day(start)
    total_end = start_ms + ((windows - 1) * step_days + window_days) * DAY_MS
    reader = LakeReader(cfg.lake_dir)

    console.print(
        f"\n[bold]Estabilidad[/bold] {start} · {windows} ventanas IS de {window_days} d · "
        f"paso {step_days} d · {venue_name}/{market} · {len(chosen)} símbolos declarados"
    )
    specs = window_specs(
        start_ms, windows=windows, is_days=window_days, step_days=step_days
    )
    universes: list[list[str]] | None = None
    if universe_filter:
        try:
            snapshot_obj = (
                load_snapshot(snapshot)
                if snapshot is not None
                else load_latest_snapshot(cfg.universe_dir, venue_name)
            )
        except (ValueError, KeyError, TypeError) as exc:
            console.print(f"[red]Snapshot de instruments inválido: {exc}[/red]")
            raise typer.Exit(code=1) from exc
        if snapshot_obj is None:
            console.print(
                f"[red]No hay snapshot de instruments para {venue_name}.[/red] "
                f"Corré `pares instruments --venue {venue_name}` primero, o usá "
                "--no-universe-filter para una corrida diagnóstica."
            )
            raise typer.Exit(code=1)
        declared_specs = [spec for spec in cfg.universe.symbols if spec.symbol in chosen]
        universes = []
        for spec in specs:
            try:
                selection = select_universe(
                    reader,
                    declared_specs,
                    snapshot_obj,
                    as_of_ms=spec.start_ms,
                    filters=cfg.universe.universe_filters,
                    venue=venue_name,
                    market=market,
                )
            except ValueError as exc:
                console.print(f"[red]Universo de la ventana {spec.index}: {exc}[/red]")
                raise typer.Exit(code=1) from exc
            if len(selection.symbols) < 2:
                console.print(
                    f"[red]La ventana {spec.index} ({spec.start}) deja menos de dos "
                    "símbolos tras el filtro de universo.[/red]"
                )
                raise typer.Exit(code=1)
            universes.append(list(selection.symbols))
        union = sorted({symbol for window_symbols in universes for symbol in window_symbols})
        console.print(
            f"[green]Filtro de universo por ventana activo[/green] · unión "
            f"{len(union)} símbolos · primera ventana {len(universes[0])} símbolos"
        )
    else:
        console.print(
            "[yellow]Universo fijo: sin filtro de listado/ADV por ventana; "
            "los conteos no son los del universo actual.[/yellow]"
        )
    levels = daily_closes(
        reader,
        venue=venue_name,
        market=market,
        symbols=chosen,
        start_ms=start_ms,
        end_ms=total_end,
    )
    if levels.empty:
        console.print("[yellow]No hay velas en el rango pedido.[/yellow]")
        raise typer.Exit(code=1)

    try:
        selections, pools = run_selections(
            levels,
            params,
            specs,
            universe=chosen,
            universes=universes,
            venue=venue_name,
            market=market,
        )
    except ValueError as exc:
        console.print(
            f"[yellow]{exc}[/yellow]\n"
            "[dim]Probá con menos ventanas o una fecha de inicio más temprana.[/dim]"
        )
        raise typer.Exit(code=1) from exc

    # Cross-window thresholds are the same screen, not a frozen IS->OOS study:
    # the independent OOS window is still a plan, so the report says so here.
    console.print(
        "[dim]Thresholds are fixed across the IS windows; they are not frozen "
        "from IS to OOS (the independent OOS window is still planned).[/dim]"
    )

    counts = [selection.result.passed for selection in selections]
    summary = Table(box=None, pad_edge=False, header_style="bold")
    summary.add_column("Ventanas")
    summary.add_column("Pares/ventana", justify="right")
    summary.add_column("Vacías", justify="right")
    summary.add_column("Máx", justify="right")
    summary.add_row(
        str(len(selections)),
        f"{sum(counts) / len(counts):.2f}",
        str(sum(1 for value in counts if value == 0)),
        str(max(counts)),
    )
    console.print(summary)

    rows = persistence(selections)
    table = Table(title=f"Persistencia ({len(rows)} pares distintos)", header_style="bold")
    table.add_column("Par")
    table.add_column("Ventanas", justify="right")
    table.add_column("%", justify="right")
    table.add_column("Tested", justify="right")
    table.add_column("HL med", justify="right")
    table.add_column("q med", justify="right")
    table.add_column("β med", justify="right")
    for row in rows[:15]:
        table.add_row(
            f"{row.a}–{row.b}",
            str(row.windows_passed),
            f"{row.fraction:.0%}",
            str(row.windows_tested),
            f"{row.median_half_life_days:.1f} d",
            f"{row.median_q:.3f}",
            f"{row.median_beta:.2f}",
        )
    console.print(table)
    if len(rows) > 15:
        console.print(f"[dim]{len(rows) - 15} pares más en el reporte.[/dim]")

    adjacent = adjacent_jaccard(selections)
    if adjacent:
        values = [row.value for row in adjacent]
        console.print(
            f"\n[bold]Jaccard adyacente[/bold] media {sum(values) / len(values):.2f} · "
            f"mediana {sorted(values)[len(values) // 2]:.2f} · mín {min(values):.2f} · "
            f"máx {max(values):.2f}"
        )
        lag = jaccard_by_lag(selections)
        nonempty = [row for row in adjacent if row.left_size and row.right_size]
        lag_nonempty = jaccard_by_lag(selections, skip_empty=True)
        if nonempty:
            nonempty_values = [row.value for row in nonempty]
            console.print(
                f"[dim]Solo vecinas no vacías ({len(nonempty)}): media "
                f"{sum(nonempty_values) / len(nonempty_values):.2f} · mediana "
                f"{sorted(nonempty_values)[len(nonempty_values) // 2]:.2f}[/dim]"
            )
        console.print(
            "[dim]Por lag: "
            + ", ".join(f"{key}→{value:.2f}" for key, value in lag.items())
            + "[/dim]"
        )
    else:
        lag = {}
        nonempty = []
        lag_nonempty = {}

    baseline_pairs = [
        ("SOL", "ADA"),
        ("AVAX", "DOT"),
        ("NEAR", "UNI"),
        ("ETH", "XRP"),
    ]
    available = {
        symbol for selection in selections for symbol in (selection.universe or selection.result.symbols)
    }
    targets = [pair for pair in baseline_pairs if pair[0] in available and pair[1] in available]
    target_labels = [f"{a}–{b}" for a, b in targets]
    sensitivity = (
        sensitivity_grid(
            pools, specs, params, targets=targets, max_half_lives=(3.0, 5.0, 8.0)
        )
        if grid
        else []
    )
    if sensitivity:
        console.print("\n[bold]Sensibilidad[/bold] (ventanas en que aparece cada par, sobre 27 grillas)")
        sensitive = Table(box=None, pad_edge=False, header_style="bold")
        sensitive.add_column("Par")
        sensitive.add_column("Mín", justify="right")
        sensitive.add_column("Mediana", justify="right")
        sensitive.add_column("Máx", justify="right")
        for label in target_labels:
            values = sorted(row.target_windows.get(label, 0) for row in sensitivity)
            sensitive.add_row(
                label,
                str(values[0]),
                f"{values[len(values) // 2]:.0f}",
                str(values[-1]),
            )
        console.print(sensitive)

    model = None
    null = placebo = None
    powers = []
    if null_reps or power_reps or placebo_reps:
        complete = [
            column
            for column in levels.columns
            if column in available and levels[column].notna().all()
        ]
        if len(complete) < 2:
            console.print("[yellow]No hay suficientes símbolos completos para simular.[/yellow]")
        else:
            model = fit_factor_model(levels[complete])

    if model is not None and null_reps:
        console.print(f"\n[bold]Nulo[/bold] {null_reps} paneles con factor común…")

        def _null_progress(done: int, total: int) -> None:
            if done == total or done % max(1, total // 10) == 0:
                console.print(f"[dim]  {done}/{total}[/dim]")

        null = null_calibration(
            model,
            params,
            reps=null_reps,
            days=window_days,
            seed=seed,
            on_rep=_null_progress,
        )
        if placebo_reps:
            console.print(f"[dim]Placebo con caminatas independientes: {placebo_reps} paneles…[/dim]")
            placebo = independent_walk_placebo(
                model.symbols, params, reps=placebo_reps, days=window_days, seed=seed + 1
            )
        console.print(
            f"Paneles con pase: [bold]{null.panels_with_pass}/{null.reps}[/bold] · "
            f"pases totales {null.passed_total} · media {null.mean_passed:.3f}"
        )

    if model is not None and power_reps:
        wanted = _names(power_pair)
        if len(wanted) != 2 or any(name not in model.symbols for name in wanted):
            console.print(
                f"[dim]Par de potencia {power_pair} no está en el modelo; uso "
                f"{model.symbols[0]}/{model.symbols[1]}.[/dim]"
            )
            wanted = [model.symbols[0], model.symbols[1]]
        console.print(
            f"\n[bold]Potencia[/bold] par plantado {wanted[0]}–{wanted[1]} · "
            f"{power_reps} reps × 6 half-lives…"
        )

        def _power_progress(done: int, total: int) -> None:
            if done == total or done % max(1, total // 10) == 0:
                console.print(f"[dim]  {done}/{total}[/dim]")

        powers = power_curve(
            model,
            params,
            pair=(wanted[0], wanted[1]),
            reps=power_reps,
            days=window_days,
            seed=seed + 2,
            on_rep=_power_progress,
        )
        power_table = Table(title="Detección del par plantado", header_style="bold")
        power_table.add_column("HL")
        power_table.add_column("ρ", justify="right")
        power_table.add_column("EG", justify="right")
        power_table.add_column("BH", justify="right")
        power_table.add_column("OU", justify="right")
        power_table.add_column("ADF/KPSS", justify="right")
        power_table.add_column("Detectado", justify="right")
        for point in powers:
            power_table.add_row(
                f"{point.half_life_days:,.0f} d",
                str(point.corr_pass),
                str(point.eg_pass),
                str(point.q_pass),
                str(point.ou_pass),
                str(point.stat_pass),
                f"{point.detected}/{point.reps} ({point.rate:.0%})",
            )
        console.print(power_table)

    active_windows = sum(1 for value in counts if value > 0)
    wf_effective = active_windows >= 2
    planned_wf = walkforward_power(
        windows=windows, oos_days=cfg.strategy.walkforward.oos_days
    )
    wf = (
        walkforward_power(windows=active_windows, oos_days=cfg.strategy.walkforward.oos_days)
        if wf_effective
        else planned_wf
    )
    if wf_effective:
        console.print(
            f"\n[bold]Potencia del walk-forward[/bold] {active_windows} ventanas activas de "
            f"{windows} · {wf.years:.2f} años · IC 95 % del Sharpe "
            f"±{wf.ci_half_width:.2f} · mínimo detectable al 80 %: "
            + (f"{wf.min_sharpe_80:.2f}" if wf.min_sharpe_80 is not None else "—")
            + f" · con las {windows} planned: ±{planned_wf.ci_half_width:.2f} / "
            + (
                f"{planned_wf.min_sharpe_80:.2f}"
                if planned_wf.min_sharpe_80 is not None
                else "—"
            )
        )
    else:
        console.print(
            f"\n[yellow]Solo {active_windows} ventana(s) con selección: no alcanza para "
            f"estimar potencia efectiva. Con las {windows} planned: "
            f"±{planned_wf.ci_half_width:.2f} / "
            + (
                f"{planned_wf.min_sharpe_80:.2f}"
                if planned_wf.min_sharpe_80 is not None
                else "—"
            )
            + ".[/yellow]"
        )

    stable = [row for row in rows if row.fraction >= 0.3]
    empty_windows = sum(1 for value in counts if value == 0)
    union_names = {
        f"{left}–{right}"
        for left, right in combinations(sorted(available), 2)
    }
    tested_names = {
        f"{left}–{right}" for selection in selections for left, right in selection.tested
    }
    passed_names = {
        f"{min(row.a, row.b)}–{max(row.a, row.b)}" for row in rows
    }
    never_pairs = sorted(tested_names - passed_names)
    untested_pairs = sorted(union_names - tested_names)
    possible_pairs = len(tested_names)
    never_passed = len(never_pairs)
    baseline_rows = {
        f"{row.a}–{row.b}": row for row in rows
    }
    parts: list[str] = []
    if rows:
        parts.append(
            f"{len(rows)} pares distintos pasaron al menos una vez; "
            f"{len(stable)} aparecen en ≥30 % de las {len(selections)} ventanas; "
            f"{empty_windows}/{len(selections)} ventanas vacías y {never_passed}/"
            f"{possible_pairs} pares testeados nunca pasaron; "
            f"{len(untested_pairs)} combinaciones de la unión no se testearon."
        )
    else:
        parts.append(f"Ningún par pasó el embudo en las {len(selections)} ventanas.")
    for label in target_labels:
        row = baseline_rows.get(label)
        parts.append(
            f"{label}: {row.windows_passed}/{row.windows_total} ventanas"
            if row
            else f"{label}: 0/{len(selections)} ventanas"
        )
    if null is not None:
        at_least_four = sum(1 for passed in null.panel_passed if passed >= 4)
        q02 = sum(1 for q in null.pass_q if q <= 0.02)
        q06 = sum(1 for q in null.pass_q if q <= 0.06)
        strict = sum(1 for passed in null.panel_q06 if passed >= 4)
        heaviest = max(selections, key=lambda selection: selection.result.passed)
        baseline_q = [pair.q for pair in selections[0].result.shortlist]
        inside = ""
        if baseline_q and null.pass_q:
            low, high = min(baseline_q), max(baseline_q)
            in_range = sum(1 for q in null.pass_q if low <= q <= high)
            inside = (
                f" {in_range}/{len(null.pass_q)} pases del nulo "
                f"({in_range / len(null.pass_q):.0%}) tienen q en el rango del baseline "
                f"({low:.3f}–{high:.3f})."
            )
        parts.append(
            f"Nulo: {null.panels_with_pass}/{null.reps} paneles con al menos un pase "
            f"({null.passed_total} pares); {q02} con q≤0,02 y {q06} con q≤0,06; "
            f"{at_least_four}/{null.reps} paneles con 4 o más y {strict}/{null.reps} con "
            f"4 o más y todos q≤0,06.{inside} La ventana real más cargada tuvo "
            f"{max(counts)} pares ({heaviest.spec.start})."
        )
        if strict:
            parts.append(
                f"{strict}/{null.reps} paneles del nulo tienen 4 o más pases con q≤0,06: "
                "una ventana de 4 pares no es atípica."
            )
    if powers:
        fast = next((p for p in powers if p.half_life_days == 4.0), powers[0])
        slow = next((p for p in powers if p.half_life_days == 8.0), powers[-1])
        parts.append(
            f"Potencia de detección (cota inferior genérica): {fast.rate:.0%} con HL 4 d y "
            f"{slow.rate:.0%} con HL 8 d."
        )
    if wf_effective and wf.min_sharpe_80 is not None:
        parts.append(
            f"Walk-forward: {active_windows} ventanas con selección de {windows}; "
            f"detecta al 80 % un Sharpe anualizado ≥ {wf.min_sharpe_80:.2f} "
            f"(IC 95 % ±{wf.ci_half_width:.2f}). Son un techo: si un par no opera en su "
            f"OOS, hay menos ventanas y el mínimo sube; con {empty_windows}/{windows} vacías, "
            f"el kill de {cfg.strategy.kill.min_closed_trades} trades cerrados es difícil de "
            f"alcanzar. Con las {windows} planned: ≥ {planned_wf.min_sharpe_80:.2f} "
            f"(IC ±{planned_wf.ci_half_width:.2f})."
        )
    elif not wf_effective:
        parts.append(
            f"Solo {active_windows} ventana(s) con selección: no alcanza para estimar potencia "
            f"efectiva; con las {windows} planned el mínimo sería "
            f"{planned_wf.min_sharpe_80 if planned_wf.min_sharpe_80 is not None else '—'} "
            f"(IC ±{planned_wf.ci_half_width:.2f})."
        )
    verdict = " ".join(parts)

    generated = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    payload = {
        "meta": {
            "generated": generated,
            "commit": _git_commit(),
            "start": start,
            "windows": len(selections),
            "is_days": window_days,
            "step_days": step_days,
            "venue": venue_name,
            "market": market,
            "symbols": chosen,
            "universe_filter": universe_filter,
            "universe_union": sorted(available),
            "universes": [
                {
                    "index": selection.spec.index,
                    "start": selection.spec.start,
                    "symbols": list(selection.universe or selection.result.symbols),
                }
                for selection in selections
            ],
            "excluded": excluded,
            "command": "pares " + " ".join(shlex.quote(arg) for arg in sys.argv[1:]),
            "seed": seed,
            "placebo_seed": seed + 1,
            "power_seed": seed + 2,
            "null_reps": null_reps,
            "power_reps": power_reps,
            "placebo_reps": placebo_reps,
            "block": 10,
            "grid": grid,
        },
        "params": asdict(params),
        "windows": [
            {
                "index": selection.spec.index,
                "start": selection.spec.start,
                "end": selection.spec.end,
                "symbols": len(selection.result.symbols),
                "universe": list(selection.universe or selection.result.symbols),
                "pairs_corr": selection.result.pairs_corr,
                "pairs_tested": selection.result.pairs_tested,
                "eg_pass": selection.result.eg_pass,
                "fdr_pass": selection.result.fdr_pass,
                "ou_pass": selection.result.ou_pass,
                "stationarity_pass": selection.result.stationarity_pass,
                "passed": selection.result.passed,
                "pairs": [
                    {
                        "pair": f"{pair.a}–{pair.b}",
                        "q": pair.q,
                        "half_life_days": pair.half_life_days,
                        "beta": pair.beta,
                    }
                    for pair in selection.result.shortlist
                ],
            }
            for selection in selections
        ],
        "persistence": [
            {
                "pair": f"{row.a}–{row.b}",
                "windows": row.windows_passed,
                "fraction": row.fraction,
                "fraction_tested": row.fraction_tested,
                "tested": row.windows_tested,
                "median_hl": row.median_half_life_days,
                "median_q": row.median_q,
                "median_beta": row.median_beta,
                "first": row.first_date,
                "last": row.last_date,
            }
            for row in rows
        ],
        "persistence_summary": {
            "possible": possible_pairs,
            "passed": len(rows),
            "never": never_passed,
            "union_pairs": len(union_names),
            "untested": len(untested_pairs),
        },
        "never_pairs": never_pairs,
        "untested_pairs": untested_pairs,
        "jaccard": {
            "adjacent": [
                {
                    "left": row.left_window,
                    "right": row.right_window,
                    "left_date": row.left_date,
                    "right_date": row.right_date,
                    "intersection": row.intersection,
                    "value": row.value,
                }
                for row in adjacent
            ],
            "mean": float(np.mean([row.value for row in adjacent])) if adjacent else 0.0,
            "median": float(np.median([row.value for row in adjacent])) if adjacent else 0.0,
            "min": float(min(row.value for row in adjacent)) if adjacent else 0.0,
            "max": float(max(row.value for row in adjacent)) if adjacent else 0.0,
            "by_lag": lag,
            "nonempty": (
                {
                    "n": len(nonempty),
                    "mean": float(np.mean([row.value for row in nonempty])),
                    "median": float(np.median([row.value for row in nonempty])),
                    "min": float(min(row.value for row in nonempty)),
                    "max": float(max(row.value for row in nonempty)),
                }
                if nonempty
                else None
            ),
            "by_lag_nonempty": lag_nonempty,
        },
        "sensitivity": [
            {
                "label": run.point.label,
                "min_corr": run.point.min_corr,
                "q": run.point.fdr_q,
                "max_half_life": run.point.max_half_life_days,
                "mean_passed": run.mean_passed,
                "distinct_pairs": run.distinct_pairs,
                "targets": run.target_windows,
            }
            for run in sensitivity
        ],
        "targets": target_labels,
        "null": (
            {
                "reps": null.reps,
                "panels_with_pass": null.panels_with_pass,
                "passed_total": null.passed_total,
                "mean_pairs_corr": null.mean_pairs_corr,
                "mean_eg_pass": null.mean_eg_pass,
                "mean_fdr_pass": null.mean_fdr_pass,
                "mean_ou_pass": null.mean_ou_pass,
                "mean_passed": null.mean_passed,
                "pair_counts": null.pair_counts,
                "panel_passed": list(null.panel_passed),
                "pass_q": list(null.pass_q),
                "panel_q06": list(null.panel_q06),
            }
            if null is not None
            else None
        ),
        "placebo": (
            {
                "reps": placebo.reps,
                "panels_with_pass": placebo.panels_with_pass,
                "passed_total": placebo.passed_total,
                "mean_pairs_corr": placebo.mean_pairs_corr,
                "mean_passed": placebo.mean_passed,
            }
            if placebo is not None
            else None
        ),
        "power": [
            {
                "half_life": point.half_life_days,
                "reps": point.reps,
                "corr_pass": point.corr_pass,
                "eg_pass": point.eg_pass,
                "q_pass": point.q_pass,
                "ou_pass": point.ou_pass,
                "stat_pass": point.stat_pass,
                "detected": point.detected,
                "rate": point.rate,
                "ci_low": point.ci_low,
                "ci_high": point.ci_high,
                "median_half_life": point.median_half_life_estimate,
                "median_q": point.median_q,
            }
            for point in powers
        ],
        "wf_power": {
            "windows": active_windows,
            "planned_windows": windows,
            "effective": active_windows >= 2,
            "oos_days": wf.oos_days,
            "years": wf.years,
            "ci_half_width": wf.ci_half_width,
            "points": [list(point) for point in wf.points],
            "min_sharpe_80": wf.min_sharpe_80,
            "windows_for_sharpe": wf.windows_for_sharpe,
            "planned": {
                "windows": planned_wf.windows,
                "years": planned_wf.years,
                "ci_half_width": planned_wf.ci_half_width,
                "min_sharpe_80": planned_wf.min_sharpe_80,
            },
        },
        "verdict": verdict,
    }

    console.print(f"\n[bold]Veredicto[/bold] {verdict}")

    if save:
        from pares.evidence import lake_file_hashes, report_meta

        reports = Path(cfg.settings.reports_dir)
        path = output or reports / default_report_filename(
            venue_name, market, start, windows, universe_filter=universe_filter
        )
        path.parent.mkdir(parents=True, exist_ok=True)
        payload["meta"]["evidence"] = report_meta(
            config_dir,
            cfg.root,
            command="pares " + " ".join(shlex.quote(arg) for arg in sys.argv[1:]),
            data_files=lake_file_hashes(
                cfg.lake_dir, venue=venue_name, market=market, symbols=chosen
            ),
        )
        path.write_text(
            json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
        )
        _record_trial(
            payload["meta"]["evidence"],
            path,
            kind="stability",
            cfg=cfg,
            trial_count=1
            + len(payload.get("sensitivity", []))
            + len(payload.get("power", [])),
            bucket="is_sensitivity",
        )
        console.print(f"Reporte: [bold]{path}[/bold]")
    if report is not None:
        report.parent.mkdir(parents=True, exist_ok=True)
        report.write_text(render_markdown(payload), encoding="utf-8")
        console.print(f"Markdown: [bold]{report}[/bold]")


@app.command("walkforward")
def walkforward(
    start: str = typer.Option("2023-01-01", "--from", help="UTC start of the first IS window."),
    windows: int = typer.Option(41, "--windows", help="Number of OOS windows."),
    is_days: int | None = typer.Option(None, "--is-days", help="IS length; defaults to walkforward.is_days."),
    oos_days: int | None = typer.Option(None, "--oos-days", help="OOS length; defaults to walkforward.oos_days."),
    step_days: int | None = typer.Option(None, "--step-days", help="Window step; defaults to walkforward.step_days."),
    market: str = typer.Option("perp", "--market", help="spot or perp."),
    venue: str | None = typer.Option(None, "--venue", help="Override the primary venue."),
    null_reps: int = typer.Option(100, "--null-reps", help="Reps per null mode; 0 skips both nulls."),
    bootstrap_reps: int = typer.Option(1_000, "--bootstrap-reps", help="Moving-block bootstrap reps."),
    bootstrap_block_days: int = typer.Option(10, "--bootstrap-block-days", help="Bootstrap block length in days."),
    seed: int = typer.Option(7, "--seed", help="Seed for the null and bootstrap."),
    kill: bool = typer.Option(True, "--kill/--no-kill", help="Enable the configured drawdown kill."),
    save: bool = typer.Option(True, "--save/--no-save", help="Write the JSON report."),
    report: Path | None = typer.Option(None, "--report", help="Write the Markdown report here."),
    config_dir: Path = typer.Option(Path("config"), "--config-dir"),
) -> None:
    """Run the OOS walk-forward with costs, funding and an integrated null.

    This is the first (and only) command that looks at OOS PnL. It does not
    change the gate or the universe; it consumes their current configuration.
    """
    from dataclasses import asdict, replace

    from pares.backtest.costs import CostModel
    from pares.backtest.positive_control import (
        SyntheticSpec,
        positive_control_payload,
        run_positive_control,
    )
    from pares.backtest.runner import render_markdown, run_study, study_payload
    from pares.backtest.walkforward import (
        EngineParams,
        WalkForwardPlan,
        load_funding,
        load_market,
        prepare_windows,
    )
    cfg = _load(config_dir)
    if market not in {"spot", "perp"}:
        raise typer.BadParameter("market must be spot or perp")
    if windows < 1:
        raise typer.BadParameter("--windows must be at least 1")
    if null_reps < 0 or bootstrap_reps < 1 or bootstrap_block_days < 1:
        raise typer.BadParameter("null/bootstrap repetitions must be positive")

    wf = cfg.strategy.walkforward
    is_days = is_days or wf.is_days
    oos_days = oos_days or wf.oos_days
    step_days = step_days or wf.step_days
    if step_days < oos_days:
        raise typer.BadParameter("--step-days must be >= --oos-days")

    plan = WalkForwardPlan(
        start_ms=_parse_day(start),
        windows=windows,
        is_days=is_days,
        oos_days=oos_days,
        step_days=step_days,
    )

    # A real OOS autopsy is interpretable only when the same engine recovers a
    # known synthetic edge. Mirror the requested real plan in the synthetic
    # control, including the kill switch; a failure stops the real run instead
    # of producing a misleading report from a broken engine.
    try:
        control_spec = SyntheticSpec(
            seed=seed,
            windows=windows,
            is_days=is_days,
            oos_days=oos_days,
            step_days=step_days,
            kill_enabled=kill,
            market=market,
        )
    except ValueError as exc:
        raise typer.BadParameter(str(exc)) from exc
    control = run_positive_control(cfg, spec=control_spec)
    reference_shape = (
        windows == SyntheticSpec().windows
        and is_days == wf.is_days
        and oos_days == wf.oos_days
        and step_days == wf.step_days
        and market == "perp"
    )
    if not control.passed:
        if reference_shape:
            _print_positive_control(control)
            console.print(
                "[red]Walk-forward bloqueado: el control positivo sintético falló; "
                "no interpretes la autopsia real hasta corregir el motor.[/red]"
            )
            raise typer.Exit(code=1)
        console.print(
            "[yellow]Control sintético no aplicable al plan diagnóstico; "
            "la corrida se marca como no interpretable.[/yellow]"
        )
    if control.passed:
        console.print(
            f"[dim]Control positivo sintético: "
            f"PASA{' (diagnóstico)' if not reference_shape else ''} · "
            f"{control.base.trades_count if control.base is not None else 0} trades · "
            f"neto {control.base.net_usd if control.base is not None else 0:,.2f} USD[/dim]"
        )
    else:
        console.print(
            "[yellow]Control positivo sintético: FALLA en plan diagnóstico; "
            "el reporte queda marcado como no interpretable.[/yellow]"
        )

    from pares.backtest.walkforward import screen_params_from_config

    params = screen_params_from_config(cfg, is_days=is_days)
    venue_name = venue or cfg.settings.primary_venue
    try:
        snapshot = load_latest_snapshot(cfg.universe_dir, venue_name)
    except (ValueError, KeyError, TypeError) as exc:
        console.print(f"[red]Snapshot de instruments inválido: {exc}[/red]")
        raise typer.Exit(code=1) from exc
    if snapshot is None:
        console.print(
            f"[red]No hay snapshot de instruments para {venue_name}.[/red] "
            f"Corré `pares instruments --venue {venue_name}` primero."
        )
        raise typer.Exit(code=1)

    declared = list(cfg.universe.symbols)
    all_symbols = [spec.symbol for spec in declared]
    if "BTC" not in all_symbols:
        all_symbols.append("BTC")
    reader = LakeReader(cfg.lake_dir)
    console.print(
        f"\n[bold]Walk-forward[/bold] {start} · {windows} ventanas · "
        f"IS {is_days} d · OOS {oos_days} d · paso {step_days} d · "
        f"{venue_name}/{market} · {len(declared)} declarados"
    )
    console.print(
        "[yellow]Paper only: sin ejecución real. Gate y universo sin cambios; "
        "cada ventana re-selecciona con la regla actual.[/yellow]"
    )
    console.print(
        f"[dim]OOS {plan.window(0).oos_start} → "
        f"{plan.window(windows - 1).oos_end} · z horario · fill al open siguiente[/dim]"
    )

    market_data = load_market(
        reader,
        venue=venue_name,
        market=market,
        symbols=all_symbols,
        start_ms=plan.data_start_ms,
        end_ms=plan.data_end_ms,
    )
    funding = load_funding(reader, venue=venue_name, symbols=all_symbols)
    missing = [symbol for symbol in all_symbols if symbol not in market_data.frames]
    if missing:
        console.print(
            f"[yellow]Sin barras horarias para: {', '.join(missing)}[/yellow]"
        )
    if "BTC" not in market_data.frames:
        console.print("[yellow]BTC no está en el lake: el benchmark BTC queda vacío.[/yellow]")

    def _window_progress(done: int, total: int, window) -> None:
        console.print(
            f"[dim]  ventana {done}/{total} · IS {window.is_start} → "
            f"{window.is_end} · OOS {window.oos_start} → {window.oos_end}[/dim]"
        )

    windows_data = prepare_windows(
        reader,
        cfg,
        plan=plan,
        params=params,
        declared=declared,
        snapshot=snapshot,
        venue=venue_name,
        market=market,
        progress=_window_progress,
    )
    errors = [window for window in windows_data if window.error]
    if errors:
        console.print(f"[yellow]{len(errors)} ventanas sin selección:[/yellow]")
        for window in errors[:5]:
            console.print(
                f"[dim]  {window.plan.index}: {window.error}[/dim]"
            )
        if len(errors) > 5:
            console.print(f"[dim]  … {len(errors) - 5} más[/dim]")

    engine = EngineParams.from_config(cfg)
    if not kill:
        engine = replace(engine, kill_enabled=False)
    costs = CostModel.from_config(cfg.costs)

    def _study_progress(stage: str, done: int, total: int) -> None:
        if stage.startswith("nulo"):
            if done == total or done % max(1, total // 10) == 0:
                console.print(f"[dim]  {stage}: {done}/{total}[/dim]")
        elif done == 1:
            console.print(f"[dim]  {stage}: listo[/dim]")

    console.print("\n[bold]Simulando[/bold] base, estrés, delay y funding realizado…")
    study = run_study(
        windows_data,
        market_data,
        plan=plan,
        engine=engine,
        costs=costs,
        funding=funding,
        null_reps=null_reps,
        bootstrap_reps=bootstrap_reps,
        bootstrap_block_days=bootstrap_block_days,
        seed=seed,
        progress=_study_progress,
    )

    from pares.evidence import lake_file_hashes, report_meta

    payload = study_payload(
        study,
        costs=costs,
        engine=engine,
        commit=_git_commit(),
        command="pares " + " ".join(shlex.quote(arg) for arg in sys.argv[1:]),
        positive_control=positive_control_payload(control),
    )
    payload["meta"]["evidence"] = report_meta(
        config_dir,
        cfg.root,
        command="pares " + " ".join(shlex.quote(arg) for arg in sys.argv[1:]),
        data_files=lake_file_hashes(
            cfg.lake_dir,
            venue=venue_name,
            market=market,
            symbols=list(market_data.frames),
        ),
    )
    payload["params"] = asdict(params)
    # The real autopsy is only interpretable when the same engine recovered
    # the planted edge. `study_payload` keeps that evidence next to the OOS
    # result instead of relying on a separate console line.
    if not reference_shape:
        payload["meta"]["diagnostic"] = True
        payload["limits"].append(
            "Corrida diagnóstica: el plan/mercado no coincide con la autopsia "
            "de referencia 41×30 perp; el control sintético no la certifica."
        )

    first = study.base.windows[0]
    first_selection = study.windows[0]
    console.print("\n[bold]Primer resultado OOS[/bold]")
    console.print(
        f"Ventana 0 · OOS {first.plan.oos_start} → {first.plan.oos_end} · "
        f"{len(first_selection.symbols)} símbolos · "
        f"{len(first_selection.shortlist)} pares en el shortlist"
    )
    if first_selection.shortlist:
        first_table = Table(box=None, pad_edge=False, header_style="bold")
        first_table.add_column("Par")
        first_table.add_column("β", justify="right")
        first_table.add_column("HL IS", justify="right")
        first_table.add_column("q", justify="right")
        for pair in first_selection.shortlist:
            first_table.add_row(
                f"{pair.a}–{pair.b}",
                f"{pair.beta:.2f}",
                f"{pair.half_life_days:.1f} d",
                f"{pair.q:.3f}",
            )
        console.print(first_table)
    else:
        console.print("[yellow]La ventana 0 no tiene pares en el shortlist.[/yellow]")
    console.print(
        f"Neto ventana 0: [bold]{first.net_usd:,.2f} USD[/bold] · "
        f"trades {first.trades} · MaxDD {from_micro(first.max_drawdown_micro):,.2f} USD · "
        f"funding {from_micro(first.funding_micro):,.2f} USD"
    )
    first_trades = [trade for trade in study.base.trades if trade.window == 0]
    if first_trades:
        console.print("[dim]Primeras operaciones de la ventana 0:[/dim]")
        for trade in first_trades[:5]:
            console.print(
                f"[dim]  {trade.a}–{trade.b} side {trade.spread_side:+d} · "
                f"{_fmt_day(trade.entry_ts)} → {_fmt_day(trade.exit_ts)} · "
                f"neto {from_micro(trade.net_micro):,.2f} USD · {trade.reason}[/dim]"
            )
    else:
        console.print("[dim]Sin operaciones cerradas en la ventana 0.[/dim]")

    summary = Table(title="Resultado agregado", header_style="bold")
    summary.add_column("Bloque")
    summary.add_column("Neto USD", justify="right")
    summary.add_column("Retorno", justify="right")
    summary.add_column("Sharpe", justify="right")
    summary.add_column("MaxDD", justify="right")
    summary.add_column("Trades", justify="right")
    for label, perf, result in (
        ("Base", study.base_performance, study.base),
        ("Estrés 2× slippage", study.stress_performance, study.stress),
        ("Delay 2 barras", study.delay_performance, study.delay),
    ):
        summary.add_row(
            label,
            f"{perf.trades.net_usd:,.2f}",
            f"{perf.total_return:.2%}",
            f"{perf.sharpe:.2f}" if math.isfinite(perf.sharpe) else "—",
            f"{perf.max_drawdown:.2%}",
            str(result.trades_count),
        )
    if study.realized_performance is not None:
        perf = study.realized_performance
        summary.add_row(
            "Funding realizado",
            f"{perf.trades.net_usd:,.2f}",
            f"{perf.total_return:.2%}",
            f"{perf.sharpe:.2f}" if math.isfinite(perf.sharpe) else "—",
            f"{perf.max_drawdown:.2%}",
            str(study.realized.trades_count if study.realized else 0),
        )
    console.print(summary)

    null_table = Table(title="Benchmark nulo", header_style="bold")
    null_table.add_column("Nulo")
    null_table.add_column("Percentil", justify="right")
    null_table.add_column("p", justify="right")
    null_table.add_column("Mediana", justify="right")
    null_table.add_column("P95", justify="right")
    for label, null in (("Pares aleatorios", study.null_pairs), ("Entradas y lados", study.null_all)):
        null_table.add_row(
            label,
            f"{null.percentile:.1%}" if math.isfinite(null.percentile) else "—",
            f"{null.p_value:.3f}" if math.isfinite(null.p_value) else "—",
            f"{null.median:.2%}" if math.isfinite(null.median) else "—",
            f"{null.p95:.2%}" if math.isfinite(null.p95) else "—",
        )
    console.print(null_table)
    console.print(
        f"Bootstrap Sharpe IC 95 %: "
        f"[{study.bootstrap.sharpe_low:.2f}, {study.bootstrap.sharpe_high:.2f}] · "
        f"mediana {study.bootstrap.sharpe_median:.2f}"
        if math.isfinite(study.bootstrap.sharpe_low)
        else "Bootstrap Sharpe: sin muestra suficiente."
    )
    if study.benchmark is not None:
        console.print(
            f"BTC buy-and-hold: retorno {study.benchmark.total_return:.2%} · "
            f"Sharpe {study.benchmark.sharpe:.2f} · MaxDD {study.benchmark.max_drawdown:.2%}"
        )
    console.print(
        f"Funding: {study.funding.actual_events}/{study.funding.events} eventos "
        f"realizados ({study.funding.coverage:.1%}) · break-even "
        f"{study.funding.break_even_8h_bps:.2f} pb/8 h"
    )
    console.print(f"Kill: {'cumple' if study.kill.passed else 'no cumple'}")
    console.print(f"\n[bold]Veredicto[/bold] {study.verdict}")

    if save:
        reports = Path(cfg.settings.reports_dir)
        reports.mkdir(parents=True, exist_ok=True)
        suffix = "" if engine.kill_enabled else "_nokill"
        path = reports / f"walkforward_{venue_name}_{market}_{start}_{windows}w{suffix}.json"
        path.write_text(
            json.dumps(_json_safe(payload), indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )
        # The manifest travels next to the JSON: it lets a reader verify the
        # run without opening the report and without rerunning git or the lake.
        from pares.manifest import ManifestError, build_manifest, write_manifest

        try:
            manifest = build_manifest(
                payload["meta"]["evidence"],
                kind="walkforward",
                report_path=path,
            )
            manifest_path = write_manifest(path, manifest)
        except (ManifestError, OSError) as exc:
            console.print(f"[red]No se pudo escribir el manifiesto: {exc}[/red]")
            raise typer.Exit(code=1) from exc
        _record_trial(
            payload["meta"]["evidence"],
            path,
            kind="walkforward",
            cfg=cfg,
            trial_count=len(payload.get("performance", {})),
            bucket="oos_performance",
            pre_registered="_nokill" not in path.stem
            and bool(payload["meta"].get("preregistration")),
        )
        console.print(f"Reporte: [bold]{path}[/bold]")
        console.print(f"Manifest: [bold]{manifest_path}[/bold]")
        markdown_path = report or Path(
            "docs/studies"
        ) / f"walkforward_{venue_name}_{market}_{start}_{windows}w{suffix}.md"
        markdown_path.parent.mkdir(parents=True, exist_ok=True)
        markdown_path.write_text(render_markdown(payload), encoding="utf-8")
        console.print(f"Markdown: [bold]{markdown_path}[/bold]")


@app.command("positive-control")
def positive_control(
    seed: int = typer.Option(_CONTROL_DEFAULTS.seed, "--seed", help="Semilla determinista del panel sintético."),
    windows: int = typer.Option(_CONTROL_DEFAULTS.windows, "--windows", help="Ventanas del plan real (41×30 por defecto)."),
    is_days: int = typer.Option(_CONTROL_DEFAULTS.is_days, "--is-days", help="Días IS del panel sintético."),
    oos_days: int = typer.Option(_CONTROL_DEFAULTS.oos_days, "--oos-days", help="Días OOS del panel sintético."),
    step_days: int = typer.Option(_CONTROL_DEFAULTS.step_days, "--step-days", help="Días entre ventanas del plan."),
    market: str = typer.Option(_CONTROL_DEFAULTS.market, "--market", help="spot o perp del panel sintético."),
    half_life_days: float = typer.Option(_CONTROL_DEFAULTS.half_life_days, "--half-life", help="Half-life plantada del par A–B."),
    spread_sd: float = typer.Option(_CONTROL_DEFAULTS.spread_sd, "--spread-sd", help="Desvío del spread plantado."),
    beta: float = typer.Option(_CONTROL_DEFAULTS.beta, "--beta", help="β plantada del par A–B."),
    kill: bool = typer.Option(_CONTROL_DEFAULTS.kill_enabled, "--kill/--no-kill", help="Probar el kill configurado."),
    save: bool = typer.Option(True, "--save/--no-save", help="Guardar el JSON del control."),
    config_dir: Path = typer.Option(Path("config"), "--config-dir"),
) -> None:
    """Control positivo sintético: selección y motor deben recuperar el edge.

    Si falla, el walk-forward real no debe interpretarse. Este comando no lee
    el lake ni escribe el registro de trials; solo prueba la maquinaria.
    """
    from pares.backtest.positive_control import (
        SyntheticSpec,
        positive_control_payload,
        run_positive_control,
    )

    cfg = _load(config_dir)
    try:
        spec = SyntheticSpec(
            seed=seed,
            windows=windows,
            is_days=is_days,
            oos_days=oos_days,
            step_days=step_days,
            half_life_days=half_life_days,
            spread_sd=spread_sd,
            beta=beta,
            kill_enabled=kill,
            market=market,
        )
    except ValueError as exc:
        raise typer.BadParameter(str(exc)) from exc
    result = run_positive_control(cfg, spec=spec)
    _print_positive_control(result)
    if save:
        controls = cfg.reports_dir / "controls"
        controls.mkdir(parents=True, exist_ok=True)
        fingerprint = hashlib.sha256(repr(spec).encode("utf-8")).hexdigest()[:10]
        path = controls / (
            f"positive_control_{seed}_{windows}x{is_days}_{oos_days}_{step_days}_"
            f"{fingerprint}.json"
        )
        path.write_text(
            json.dumps(
                _json_safe(positive_control_payload(result)),
                indent=2,
                ensure_ascii=False,
            )
            + "\n",
            encoding="utf-8",
        )
        console.print(f"Control JSON: [bold]{_shown(path)}[/bold]")
    if not result.passed:
        raise typer.Exit(code=1)


evidence_app = typer.Typer(add_completion=False, help="Trial inventory, config freeze and shadow book.")
shadow_app = typer.Typer(add_completion=False, help="Prospective paper cohorts (no orders).")
carry_app = typer.Typer(add_completion=False, help="Paper carry marks and explicit activation (no orders).")
evidence_app.add_typer(shadow_app, name="shadow")
app.add_typer(evidence_app, name="evidence")
app.add_typer(carry_app, name="carry")


def _evidence_dir(cfg: AppConfig, override: Path | None) -> Path:
    return override if override is not None else cfg.evidence_dir


@evidence_app.command("inventory")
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


@evidence_app.command("manifests")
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


@evidence_app.command("freeze")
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


@evidence_app.command("verify")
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


@shadow_app.command("open")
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


@shadow_app.command("settle")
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


@shadow_app.command("book")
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


@carry_app.command("status")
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


@carry_app.command("collect")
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


@carry_app.command("activate")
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


@app.command()
def serve(
    host: str = typer.Option("127.0.0.1", "--host", help="Loopback only by default."),
    port: int | None = typer.Option(None, "--port", help="Defaults to app_port in settings."),
    config_dir: Path = typer.Option(Path("config"), "--config-dir"),
) -> None:
    """Serve the read-only dashboard (price, funding, coverage)."""
    import uvicorn

    from pares.api.app import create_app

    cfg = _load(config_dir)
    chosen = port or cfg.settings.app_port
    if not 1024 <= chosen <= 65535:
        raise typer.BadParameter("port must be between 1024 and 65535")
    application = create_app(cfg)
    console.print(f"[bold]Pares[/bold] · paper · http://{host}:{chosen}")
    uvicorn.run(application, host=host, port=chosen, log_level="warning")


if __name__ == "__main__":  # pragma: no cover
    app()

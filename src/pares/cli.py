"""Command line entrypoints for Phase 1: backfill and verify-data."""

from __future__ import annotations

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

def _parse_day(value: str) -> int:
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise typer.BadParameter(f"invalid date: {value}") from exc
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return int(parsed.timestamp() * 1000)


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
        ScreenParams,
        as_dict,
        daily_closes,
        screen_levels,
    )

    cfg = _load(config_dir)
    if market not in {"spot", "perp"}:
        raise typer.BadParameter("market must be spot or perp")

    selection = cfg.strategy.selection
    window_days = days or cfg.strategy.walkforward.is_days
    if window_days < 30:
        raise typer.BadParameter("--days must be at least 30")
    if min_obs > window_days:
        raise typer.BadParameter("--min-obs cannot exceed the window length")

    params = ScreenParams(
        min_corr=selection.min_daily_corr if min_corr is None else min_corr,
        min_obs=min_obs,
        eg_alpha=selection.eg_alpha,
        fdr_q=selection.fdr_q if fdr_q is None else fdr_q,
        min_half_life_days=selection.min_half_life_hours / 24.0,
        max_half_life_days=selection.max_half_life_days,
        adf_kpss_ceiling_days=selection.adf_kpss_ceiling_days,
        adf_alpha=selection.adf_alpha,
        kpss_alpha=selection.kpss_alpha,
        min_phi_tstat=selection.min_phi_tstat,
        hurst_filter=selection.hurst_filter,
        eg_direction=selection.eg_direction,
        require_bidirectional=selection.require_bidirectional,
        reverse_eg_alpha=selection.reverse_eg_alpha,
        max_beta_divergence=selection.beta_divergence_flag,
        beta_divergence_action=selection.beta_divergence_action,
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
        reports = Path(cfg.settings.reports_dir)
        reports.mkdir(parents=True, exist_ok=True)
        path = reports / f"screen_{venue_name}_{market}_{start}_{window_days}d.json"
        payload = as_dict(result, params)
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
    grid: bool = typer.Option(True, "--grid/--no-grid", help="Run the threshold sensitivity grid."),
    null_reps: int = typer.Option(0, "--null-reps", help="Synthetic factor panels for the null; 0 skips."),
    power_reps: int = typer.Option(0, "--power-reps", help="Reps per planted half-life; 0 skips."),
    placebo_reps: int = typer.Option(20, "--placebo-reps", help="Independent-walk placebo panels."),
    power_pair: str = typer.Option("SOL,ADA", "--power-pair", help="Two symbols to plant a pair in."),
    seed: int = typer.Option(7, "--seed", help="Seed for the synthetic panels."),
    save: bool = typer.Option(True, "--save/--no-save", help="Write the JSON report."),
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

    from pares.stats.screen import DAY_MS, ScreenParams, daily_closes
    from pares.stats.stability import (
        adjacent_jaccard,
        fit_factor_model,
        independent_walk_placebo,
        jaccard_by_lag,
        null_calibration,
        pair_key,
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

    selection = cfg.strategy.selection
    window_days = days or cfg.strategy.walkforward.is_days
    step_days = step or cfg.strategy.walkforward.step_days
    if window_days < 30:
        raise typer.BadParameter("--days must be at least 30")

    params = ScreenParams(
        min_corr=selection.min_daily_corr,
        min_obs=min(150, window_days),
        eg_alpha=selection.eg_alpha,
        fdr_q=selection.fdr_q,
        min_half_life_days=selection.min_half_life_hours / 24.0,
        max_half_life_days=selection.max_half_life_days,
        adf_kpss_ceiling_days=selection.adf_kpss_ceiling_days,
        adf_alpha=selection.adf_alpha,
        kpss_alpha=selection.kpss_alpha,
        min_phi_tstat=selection.min_phi_tstat,
        hurst_filter=selection.hurst_filter,
        eg_direction=selection.eg_direction,
        require_bidirectional=selection.require_bidirectional,
        reverse_eg_alpha=selection.reverse_eg_alpha,
        max_beta_divergence=selection.beta_divergence_flag,
        beta_divergence_action=selection.beta_divergence_action,
    )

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
        f"paso {step_days} d · {venue_name}/{market} · {len(chosen)} símbolos"
    )
    console.print(
        "[yellow]Universo fijo: este estudio no aplica la regla de listado/ADV "
        "(#3); sus conteos son pre-universo.[/yellow]"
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

    specs = window_specs(
        start_ms, windows=windows, is_days=window_days, step_days=step_days
    )
    try:
        selections, pools = run_selections(
            levels, params, specs, universe=chosen, venue=venue_name, market=market
        )
    except ValueError as exc:
        console.print(
            f"[yellow]{exc}[/yellow]\n"
            "[dim]Probá con menos ventanas o una fecha de inicio más temprana.[/dim]"
        )
        raise typer.Exit(code=1) from exc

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
    available = set(chosen)
    targets = [pair for pair in baseline_pairs if pair[0] in available and pair[1] in available]
    target_labels = [f"{a}–{b}" for a, b in targets]
    sensitivity = (
        sensitivity_grid(pools, specs, params, targets=targets) if grid else []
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
        complete = [column for column in levels.columns if levels[column].notna().all()]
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
    possible_names = {
        f"{left}–{right}"
        for left, right in combinations(sorted(selections[0].result.symbols), 2)
    }
    passed_names = {
        f"{min(row.a, row.b)}–{max(row.a, row.b)}" for row in rows
    }
    never_pairs = sorted(possible_names - passed_names)
    possible_pairs = len(possible_names)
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
            f"{possible_pairs} pares posibles nunca pasaron."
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
        },
        "never_pairs": never_pairs,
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
        reports = Path(cfg.settings.reports_dir)
        reports.mkdir(parents=True, exist_ok=True)
        path = reports / f"stability_{venue_name}_{market}_{start}_{windows}w.json"
        path.write_text(
            json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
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
    from pares.backtest.runner import render_markdown, run_study, study_payload
    from pares.backtest.walkforward import (
        EngineParams,
        WalkForwardPlan,
        load_funding,
        load_market,
        prepare_windows,
    )
    from pares.stats.screen import ScreenParams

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

    selection = cfg.strategy.selection
    params = ScreenParams(
        min_corr=selection.min_daily_corr,
        min_obs=min(150, is_days),
        eg_alpha=selection.eg_alpha,
        fdr_q=selection.fdr_q,
        min_half_life_days=selection.min_half_life_hours / 24.0,
        max_half_life_days=selection.max_half_life_days,
        adf_kpss_ceiling_days=selection.adf_kpss_ceiling_days,
        adf_alpha=selection.adf_alpha,
        kpss_alpha=selection.kpss_alpha,
        min_phi_tstat=selection.min_phi_tstat,
        hurst_filter=selection.hurst_filter,
        eg_direction=selection.eg_direction,
        require_bidirectional=selection.require_bidirectional,
        reverse_eg_alpha=selection.reverse_eg_alpha,
        max_beta_divergence=selection.beta_divergence_flag,
        beta_divergence_action=selection.beta_divergence_action,
    )
    venue_name = venue or cfg.settings.primary_venue
    start_ms = _parse_day(start)
    plan = WalkForwardPlan(
        start_ms=start_ms,
        windows=windows,
        is_days=is_days,
        oos_days=oos_days,
        step_days=step_days,
    )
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

    payload = study_payload(
        study,
        costs=costs,
        engine=engine,
        commit=_git_commit(),
        command="pares " + " ".join(shlex.quote(arg) for arg in sys.argv[1:]),
    )
    payload["params"] = asdict(params)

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
        console.print(f"Reporte: [bold]{path}[/bold]")
        markdown_path = report or Path(
            "docs/studies"
        ) / f"walkforward_{venue_name}_{market}_{start}_{windows}w{suffix}.md"
        markdown_path.parent.mkdir(parents=True, exist_ok=True)
        markdown_path.write_text(render_markdown(payload), encoding="utf-8")
        console.print(f"Markdown: [bold]{markdown_path}[/bold]")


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

"""Command line entrypoints for Phase 1: backfill and verify-data."""

from __future__ import annotations

import json
import math
from datetime import datetime, timezone
from pathlib import Path

import typer
from rich.console import Console
from rich.table import Table

from pares.config.loaders import AppConfig, ConfigError, load_config
from pares.config.models import SymbolSpec
from pares.domain.types import Market, timeframe_ms
from pares.lake.reader import LakeReader
from pares.lake.writer import LakeWriter
from pares.quality.checks import (
    check_bars,
    check_funding,
    compare_venues,
)
from pares.quality.report import build_report, print_report, write_report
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
def screen(
    start: str = typer.Option("2023-01-01", "--from", help="UTC start of the in-sample window."),
    days: int | None = typer.Option(None, "--days", help="Window length; defaults to walkforward.is_days."),
    market: str = typer.Option("perp", "--market", help="spot or perp."),
    venue: str | None = typer.Option(None, "--venue", help="Override the primary venue."),
    min_corr: float | None = typer.Option(None, "--min-corr", help="Daily-return correlation floor."),
    fdr_q: float | None = typer.Option(None, "--fdr-q", help="Benjamini-Hochberg q level."),
    min_obs: int = typer.Option(150, "--min-obs", help="Daily closes required per symbol and pair."),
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
    )

    venue_name = venue or cfg.settings.primary_venue
    start_ms = _parse_day(start)
    end_ms = start_ms + window_days * DAY_MS
    reader = LakeReader(cfg.lake_dir)
    symbols = [spec.symbol for spec in cfg.universe.symbols]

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
        f"{venue_name}/{market} · {len(symbols)} símbolos en el universo"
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
        one_way = [pair for pair in result.shortlist if pair.reverse_eg_p > 0.10]
        if one_way:
            console.print(
                f"[dim]{len(one_way)} de {len(result.shortlist)} no rechazan EG en la "
                f"dirección inversa (p > 0,10); A→B está fijada por el diseño.[/dim]"
            )
    else:
        console.print(
            "[yellow]Ningún par pasa los cuatro filtros en esta ventana.[/yellow] "
            "Eso también es un resultado: se reporta tal cual, no se baja el umbral."
        )

    console.print(
        f"[dim]Dirección fijada A→B por orden del universo · β y half-life son de la "
        f"ventana IS; el walk-forward todavía no existe.[/dim]"
    )

    if save:
        reports = Path(cfg.settings.reports_dir)
        reports.mkdir(parents=True, exist_ok=True)
        path = reports / f"screen_{venue_name}_{market}_{start}_{window_days}d.json"
        path.write_text(
            json.dumps(as_dict(result, params), indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )
        console.print(f"Reporte: [bold]{path}[/bold]")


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

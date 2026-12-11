"""CLI commands: data."""

from __future__ import annotations

from datetime import datetime
from datetime import timezone
from pathlib import Path
import typer
from pares.domain.types import Market
from pares.domain.types import TIMEFRAME_MINUTES
from pares.domain.types import timeframe_ms
from pares.lake.reader import LakeReader
from pares.lake.writer import LakeWriter
from pares.quality.checks import check_bars
from pares.quality.checks import check_funding
from pares.quality.checks import compare_venues
from pares.quality.report import build_report
from pares.quality.report import print_report
from pares.quality.report import write_report
from pares.universe import snapshot_from_instruments
from pares.universe import write_snapshot
from pares.venues import KNOWN_VENUES
from pares.venues import build_venue
from pares.venues.base import VenueError
from pares.cli_helpers import (
    _fmt_day,
    _load,
    _parse_day,
    _select_symbols,
    _shown,
    plan_windows,
)
from pares.cli_helpers import console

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
    try:
        timeframe_ms(timeframe)  # fail fast on an unsupported timeframe
    except ValueError as exc:
        allowed = ", ".join(TIMEFRAME_MINUTES)
        raise typer.BadParameter(
            f"timeframe must be one of {allowed}") from exc
    if max_symbols is not None and max_symbols < 1:
        raise typer.BadParameter("--max-symbols must be at least 1")
    # An empty --markets list used to skip every series and exit 0, which
    # looks like a successful backfill. Reject it before touching the lake.
    wanted = {m.strip().lower() for m in markets.split(",") if m.strip()}
    if not wanted:
        raise typer.BadParameter("--markets must include spot or perp")
    unknown = wanted - {"spot", "perp"}
    if unknown:
        raise typer.BadParameter(f"unknown markets: {', '.join(sorted(unknown))}")

    cfg = _load(config_dir)
    venue_name = venue or cfg.settings.primary_venue
    if venue_name not in KNOWN_VENUES:
        raise typer.BadParameter("venue must be okx or gate")
    specs = _select_symbols(cfg, symbols, max_symbols)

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
                    f"[dim]{spec.symbol:5s} {market.value:4s} per day "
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
                f"+{result.added:>6,} new · {result.total:>7,} total"
                + (f" · [yellow]{result.rejected} rejected[/yellow]" if result.rejected else "")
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
                        f"[dim]{spec.symbol} funding: the venue only publishes "
                        f"{lookback_days} days (from {_fmt_day(funding_start)})[/dim]"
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
                f"+{fresult.added:>4,} new · {fresult.total:>5,} total"
            )

    if failures:
        console.print(f"\n[yellow]{failures} series failed; rerun without duplicating.[/yellow]")
        raise typer.Exit(code=1)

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
        console.print("[yellow]The lake is empty: run `pares backfill` first.[/yellow]")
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
    console.print(f"\nReport: [bold]{path}[/bold]")
    if not report.passed:
        raise typer.Exit(code=1)

def instruments(
    venue: str | None = typer.Option(None, "--venue", help="Override the primary venue."),
    config_dir: Path = typer.Option(Path("config"), "--config-dir"),
) -> None:
    """Snapshot live instruments (listTime, tick/lot, ctVal) for the universe rule."""
    cfg = _load(config_dir)
    venue_name = venue or cfg.settings.primary_venue
    if venue_name not in KNOWN_VENUES:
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
        f"Universe: {both}/{len(cfg.universe.symbols)} with spot+perp · "
        f"{listed}/{len(cfg.universe.symbols)} with listTime on perp"
    )
    if missing:
        console.print(f"[yellow]Missing from the snapshot: {', '.join(missing)}[/yellow]")
    if venue_name == "gate":
        console.print(
            "[yellow]Gate does not publish listTime: the snapshot is for tick/lot, "
            "not for the listing rule.[/yellow]"
        )
    console.print(f"Saved: [bold]{_shown(path)}[/bold]")


def register(app: typer.Typer) -> None:
    """Attach the commands to the root app."""
    app.command()(backfill)
    app.command("verify-data")(verify_data)
    app.command()(instruments)

"""CLI commands: screen."""

from __future__ import annotations

import json
import math
import shlex
import sys
from pathlib import Path
import typer
from rich.table import Table
from pares.lake.reader import LakeReader
from pares.universe import UniverseSelection
from pares.universe import build_universe_report
from pares.universe import load_latest_snapshot
from pares.universe import load_snapshot
from pares.universe import select_universe
from pares.cli_helpers import (
    _fmt_day,
    _load,
    _names,
    _parse_day,
    _print_universe,
    _record_trial,
    _window_has_bars,
)
from pares.cli_helpers import console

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

    # 0 is a value, not an unset option: `days or default` turned a zero-day
    # request into a full run. Only None means "use the configured length".
    window_days = cfg.strategy.walkforward.is_days if days is None else days
    if window_days < 30:
        raise typer.BadParameter("--days must be at least 30")
    if min_obs < 20:
        raise typer.BadParameter("--min-obs must be at least 20")
    if min_obs > window_days:
        raise typer.BadParameter("--min-obs cannot exceed the window length")
    if fdr_q is not None and not 0.0 < fdr_q < 1.0:
        raise typer.BadParameter("--fdr-q must be between 0 and 1")
    if min_corr is not None and not -1.0 <= min_corr <= 1.0:
        raise typer.BadParameter("--min-corr must be between -1 and 1")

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
            console.print(f"[red]Invalid instruments snapshot: {exc}; run pares instruments for this venue.[/red]")
            raise typer.Exit(code=1) from exc
        if snapshot_obj is None:
            console.print(
                f"[red]No instruments snapshot for {venue_name}.[/red] "
                f"Run `pares instruments --venue {venue_name}` first, or use "
                "--no-universe-filter for a diagnostic run."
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
                    f"[yellow]No {venue_name}/{market} candles in that window: "
                    "check the lake, the venue or the date.[/yellow]"
                )
                raise typer.Exit(code=1)
            _print_universe(universe_selection)
            console.print(
                "[red]The universe filter leaves fewer than two symbols; "
                "there is nothing to screen.[/red]"
            )
        else:
            console.print("[red]At least two symbols are required; check --symbols and the universe.[/red]")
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
            f"[yellow]No {venue_name}/{market} candles in that window: "
            f"check the lake, the venue or the date.[/yellow]"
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
        f"\n[bold]IS window[/bold] {start} → {_fmt_day(end_ms)} · {window_days} d · "
        f"{venue_name}/{market}"
    )
    if universe_selection is not None:
        summary = universe_selection.snapshot.summary()
        console.print(
            f"[bold]Universe[/bold] {len(universe_selection.decisions)} declared -> "
            f"{len(symbols)} included · snapshot {summary['captured']} · "
            f"ADV {universe_selection.adv_days} d "
            f"[{_fmt_day(universe_selection.adv_start_ms)}, "
            f"{_fmt_day(universe_selection.adv_end_ms)}) · "
            "listed ≥ "
            f"{universe_selection.min_listed_days} d"
        )
        _print_universe(universe_selection)
    else:
        console.print(
            "[yellow]Universe filter off: using the declared symbols "
            f"({len(symbols)}).[/yellow]"
        )
    if result.no_data:
        console.print(
            f"[dim]No data in the window (not listed or the lake does not reach): "
            f"{', '.join(result.no_data)}[/dim]"
        )
    if result.dropped:
        console.print(
            f"[dim]With fewer than {min_obs} daily closes: {', '.join(result.dropped)}[/dim]"
        )

    stages = Table(box=None, pad_edge=False, show_header=True, header_style="bold")
    stages.add_column("Stage")
    stages.add_column("Count", justify="right")
    stages.add_row(
        "Included universe" if universe_selection is not None else "Declared symbols",
        str(len(symbols)),
    )
    stages.add_row(f"Symbols with ≥{min_obs} daily closes", str(len(result.symbols)))
    stages.add_row("Possible pairs", str(result.pairs_total))
    stages.add_row(f"Daily correlation ≥ {params.min_corr:.2f}", str(result.pairs_corr))
    stages.add_row("Engle-Granger with enough data", str(result.pairs_tested))
    stages.add_row(f"p(EG) ≤ {params.eg_alpha:.2f}", str(result.eg_pass))
    stages.add_row(f"q(BH) ≤ {params.fdr_q:.2f}", str(result.fdr_pass))
    stages.add_row("Pass OU (φ, t, half-life)", str(result.ou_pass))
    stages.add_row(
        f"ADF < {params.adf_alpha:.2f} y KPSS > {params.kpss_alpha:.2f}",
        str(result.stationarity_pass),
    )
    stages.add_row(
        f"β without divergence (> {params.max_beta_divergence:.0%})",
        f"[bold]{result.passed}[/bold]",
    )
    console.print(stages)

    if result.shortlist:
        shown = len(result.shortlist) if top <= 0 else min(top, len(result.shortlist))
        title = f"Shortlist passes ({len(result.shortlist)})"
        if shown < len(result.shortlist):
            title += f" · showing {shown}"
        table = Table(title=title, header_style="bold")
        table.add_column("Pair")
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
                f"[dim]Flagged for β (TLS vs OLS > "
                f"{params.max_beta_divergence:.0%}, not traded): {detail}[/dim]"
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
            f"[dim]Shortlist concentration (times each leg appears): {shared}[/dim]"
        )
        one_way = [pair for pair in result.shortlist if pair.direction_dependent]
        if one_way:
            console.print(
                f"[dim]{len(one_way)} of {len(result.shortlist)} do not reject EG in the "
                f"reverse direction (p > {params.reverse_eg_alpha:.2f}); A→B is fixed "
                "by design and bidirectionality is not required.[/dim]"
            )
    else:
        console.print(
            "[yellow]No pair passes the funnel in this window.[/yellow] "
            "That is a result too: it is reported as-is, not by lowering the threshold."
        )

    console.print(
        f"[dim]Hurst {params.hurst_filter} · HL ≤ {params.max_half_life_days:.0f} d "
        f"(ADF/KPSS ceiling {params.adf_kpss_ceiling_days:.0f} d) · EG A→B with reverse "
        f"reported · diverging β: {params.beta_divergence_action} · β and half-life "
        f"are from the IS window; walk-forward OOS is in `pares walkforward`.[/dim]"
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
        console.print(f"Report: [bold]{path}[/bold]")


def register(app: typer.Typer) -> None:
    """Attach the commands to the root app."""
    app.command()(screen)

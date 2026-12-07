"""CLI commands: stability."""

from __future__ import annotations

import json
import shlex
import sys
from datetime import datetime
from datetime import timezone
from pathlib import Path
import numpy as np
import typer
from rich.table import Table
from pares.lake.reader import LakeReader
from pares.universe import load_latest_snapshot
from pares.universe import load_snapshot
from pares.universe import select_universe
from pares.cli_helpers import (
    _git_commit,
    _load,
    _names,
    _parse_day,
    _record_trial,
)
from pares.cli_helpers import console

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
        STABILITY_SCOPE,
        adjacent_jaccard,
        default_report_filename,
        fit_factor_model,
        independent_walk_placebo,
        jaccard_by_lag,
    jaccard_summary,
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
            console.print(f"[red]Invalid instruments snapshot: {exc}; run pares instruments for this venue.[/red]")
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
                console.print(f"[red]Universe for window {spec.index}: {exc}; check the instruments snapshot and listing dates.[/red]")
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

    # The report owns this sentence; the CLI prints the same text, not a copy.
    console.print(f"[dim]{STABILITY_SCOPE}[/dim]")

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
        console.print(f"[dim]{len(rows) - 15} more pairs in the report.[/dim]")

    adjacent = adjacent_jaccard(selections)
    if adjacent:
        values = [row.value for row in adjacent]
        console.print(
            f"\n[bold]Jaccard adyacente[/bold] {jaccard_summary(values)}"
        )
        lag = jaccard_by_lag(selections)
        nonempty = [row for row in adjacent if row.left_size and row.right_size]
        lag_nonempty = jaccard_by_lag(selections, skip_empty=True)
        if nonempty:
            nonempty_values = [row.value for row in nonempty]
            console.print(
                f"[dim]Solo vecinas no vacías ({len(nonempty)}): "
                f"{jaccard_summary(nonempty_values)}[/dim]"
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
        console.print("\n[bold]Sensitivity[/bold] (windows where each pair appears, across 27 grids)")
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
            console.print("[yellow]Not enough complete symbols to simulate; run backfill and verify-data first.[/yellow]")
        else:
            model = fit_factor_model(levels[complete])

    if model is not None and null_reps:
        console.print(f"\n[bold]Null[/bold] {null_reps} panels with a common factor…")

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


def register(app: typer.Typer) -> None:
    """Attach the commands to the root app."""
    app.command()(stability)

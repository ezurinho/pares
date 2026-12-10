"""CLI commands: walkforward."""

from __future__ import annotations

import hashlib
import json
import math
import shlex
import sys
from pathlib import Path
import typer
from rich.table import Table
from pares.domain.money import from_micro
from pares.lake.reader import LakeReader
from pares import cli_helpers
from pares.cli_helpers import (
    _fmt_day,
    _git_commit,
    _json_safe,
    _load,
    _parse_day,
    _print_positive_control,
    _record_trial,
    _shown,
)
from pares.cli_helpers import console
from pares.cli_helpers import _CONTROL_DEFAULTS

def walkforward(
    start: str | None = typer.Option(None, "--from", help="UTC start of the first IS window; defaults to the sub-universe start or 2023-01-01."),
    subuniverse: Path | None = typer.Option(None, "--subuniverse", help="YAML slice with its own symbols and start date."),
    windows: int = typer.Option(41, "--windows", help="Number of OOS windows."),
    is_days: int | None = typer.Option(None, "--is-days", help="IS length; defaults to walkforward.is_days."),
    oos_days: int | None = typer.Option(None, "--oos-days", help="OOS length; defaults to walkforward.oos_days."),
    step_days: int | None = typer.Option(None, "--step-days", help="Window step; defaults to walkforward.step_days."),
    market: str = typer.Option("perp", "--market", help="spot or perp."),
    venue: str | None = typer.Option(None, "--venue", help="Override the primary venue."),
    null_reps: int = typer.Option(100, "--null-reps", help="Reps per null mode; 0 skips both nulls."),
    cost_scale: float = typer.Option(1.0, "--cost-scale", help="Multiply fees and slippage; 1.0 is the configured model."),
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
        no_window_reached,
        prepare_windows,
    )
    cfg = _load(config_dir)
    sub = None
    if subuniverse is not None:
        from pares.config.subuniverse import load_subuniverse

        try:
            sub = load_subuniverse(subuniverse, list(cfg.universe.symbols))
        except ValueError as exc:
            raise typer.BadParameter(str(exc)) from exc
        if start is not None and start != sub.start:
            console.print(
                f"[yellow]--from {start} overrides the sub-universe start "
                f"{sub.start}.[/yellow]"
            )
    start = start or (sub.start if sub is not None else "2023-01-01")
    if market not in {"spot", "perp"}:
        raise typer.BadParameter("market must be spot or perp")
    if windows < 1:
        raise typer.BadParameter("--windows must be at least 1")
    if null_reps < 0 or bootstrap_reps < 1 or bootstrap_block_days < 1:
        raise typer.BadParameter("null/bootstrap repetitions must be positive")

    wf = cfg.strategy.walkforward
    # A zero window is a usage error. `value or default` silently ran the
    # configured length instead, so the report described a window the caller
    # never asked for.
    is_days = wf.is_days if is_days is None else is_days
    oos_days = wf.oos_days if oos_days is None else oos_days
    step_days = wf.step_days if step_days is None else step_days
    if is_days < 1 or oos_days < 1 or step_days < 1:
        raise typer.BadParameter(
            "--is-days, --oos-days and --step-days must be at least 1"
        )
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
                "[red]Walk-forward blocked: the synthetic positive control failed; "
                "do not interpret the real autopsy until the engine is fixed.[/red]"
            )
            raise typer.Exit(code=1)
        console.print(
            "[yellow]Synthetic control not applicable to the diagnostic plan; "
            "the run is marked not interpretable.[/yellow]"
        )
    if control.passed:
        console.print(
            f"[dim]Synthetic positive control: "
            f"PASS{' (diagnostic)' if not reference_shape else ''} · "
            f"{control.base.trades_count if control.base is not None else 0} trades · "
            f"net {control.base.net_usd if control.base is not None else 0:,.2f} USD[/dim]"
        )
    else:
        console.print(
            "[yellow]Synthetic positive control: FAILED on the diagnostic plan; "
            "the report is marked not interpretable.[/yellow]"
        )

    from pares.backtest.walkforward import screen_params_from_config

    params = screen_params_from_config(cfg, is_days=is_days)
    venue_name = venue or cfg.settings.primary_venue
    try:
        snapshot = cli_helpers.load_latest_snapshot(cfg.universe_dir, venue_name)
    except (ValueError, KeyError, TypeError) as exc:
        console.print(f"[red]Invalid instruments snapshot: {exc}; run pares instruments for this venue.[/red]")
        raise typer.Exit(code=1) from exc
    if snapshot is None:
        console.print(
            f"[red]No instruments snapshot for {venue_name}.[/red] "
            f"Run `pares instruments --venue {venue_name}` first."
        )
        raise typer.Exit(code=1)

    if sub is None:
        declared = list(cfg.universe.symbols)
    else:
        by_symbol = {spec.symbol: spec for spec in cfg.universe.symbols}
        declared = [by_symbol[name] for name in sub.symbols]
    all_symbols = [spec.symbol for spec in declared]
    if "BTC" not in all_symbols:
        all_symbols.append("BTC")
    reader = LakeReader(cfg.lake_dir)
    console.print(
        f"\n[bold]Walk-forward[/bold] {start} · {windows} windows · "
        f"IS {is_days} d · OOS {oos_days} d · step {step_days} d · "
        f"{venue_name}/{market} · {len(declared)} declared"
        + (f" · sub-universe {sub.name} from {sub.start}" if sub is not None else "")
        + (f" · cost x{cost_scale:g}" if cost_scale != 1.0 else "")
    )
    if sub is not None:
        console.print(f"[dim]{sub.why}[/dim]")
    console.print(
        "[yellow]Paper only: no live execution. Gate and universe unchanged; "
        "each window reselects with the current rule.[/yellow]"
    )
    console.print(
        f"[dim]OOS {plan.window(0).oos_start} → "
        f"{plan.window(windows - 1).oos_end} · hourly z · fill at the next open[/dim]"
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

    # Fail closed before the screen: a series with missing bars, a short
    # window or no funding cannot produce an interpretable OOS result.
    from pares.quality.report import build_report, print_report, write_report

    gate_results = list(market_data.quality)
    if market == "perp":
        gate_results.extend(funding.quality)
    gate = build_report(gate_results)
    print_report(gate)
    write_report(gate, Path(cfg.settings.quality_dir))
    if not gate.passed or not gate_results:
        console.print(
            "[red]Walk-forward blocked: the data-quality gate failed. "
            "Repair or backfill the lake; do not analyze a failed series.[/red]"
        )
        raise typer.Exit(code=1)

    missing = [symbol for symbol in all_symbols if symbol not in market_data.frames]
    if missing:
        console.print(
            f"[yellow]No hourly bars for: {', '.join(missing)}[/yellow]"
        )
    if "BTC" not in market_data.frames:
        console.print("[yellow]BTC is not in the lake; the BTC benchmark will be empty. Run backfill --symbols BTC.[/yellow]")

    def _window_progress(done: int, total: int, window) -> None:
        console.print(
            f"[dim]  window {done}/{total} · IS {window.is_start} → "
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
    # A run where every window stopped at the universe has no trades and no
    # marks. Reporting it as "no edge" would claim a test that never happened.
    blocked = no_window_reached(windows_data)
    if blocked is not None:
        console.print(
            "[red]Walk-forward blocked: no window reached the screen. "
            f"The universe rule left no pair in any window: {blocked}[/red]"
        )
        console.print(
            "[yellow]No report was written. Fix the universe or pick a start "
            "date the lake and the rule support.[/yellow]"
        )
        raise typer.Exit(code=1)
    if errors:
        console.print(f"[yellow]{len(errors)} windows without a selection:[/yellow]")
        for window in errors[:5]:
            console.print(
                f"[dim]  {window.plan.index}: {window.error}[/dim]"
            )
        if len(errors) > 5:
            console.print(f"[dim]  … {len(errors) - 5} more[/dim]")

    engine = EngineParams.from_config(cfg)
    if not kill:
        engine = replace(engine, kill_enabled=False)
    if not cost_scale > 0:
        raise typer.BadParameter("--cost-scale must be positive")
    costs = CostModel.from_config(cfg.costs).scaled(cost_scale)

    def _study_progress(stage: str, done: int, total: int) -> None:
        if stage.startswith("nulo"):
            if done == total or done % max(1, total // 10) == 0:
                console.print(f"[dim]  {stage}: {done}/{total}[/dim]")
        elif done == 1:
            console.print(f"[dim]  {stage}: listo[/dim]")

    console.print("\n[bold]Simulating[/bold] base, stress, delay and realised funding…")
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
    if cost_scale != 1.0:
        payload["meta"]["cost_scale"] = cost_scale
        payload["limits"].append(
            f"Costs scaled by {cost_scale:g}: fees and slippage are multiplied, "
            "funding and borrow are not."
        )
    if sub is not None:
        # The slice answer must travel with the slice name and start date: a
        # reader who files it under the full universe would compare two sample
        # sizes that have nothing to do with each other.
        payload["meta"]["subuniverse"] = sub.as_dict()
        payload["limits"].append(
            f"Sub-universe {sub.name}: {len(declared)} symbols from {sub.start}. "
            "These figures are not comparable to the full-universe report."
        )
    # The real autopsy is only interpretable when the same engine recovered
    # the planted edge. `study_payload` keeps that evidence next to the OOS
    # result instead of relying on a separate console line.
    if not reference_shape:
        payload["meta"]["diagnostic"] = True
        payload["limits"].append(
            "Diagnostic run: the plan/market does not match the reference "
            "41x30 perp autopsy; the synthetic control does not certify it."
        )

    first = study.base.windows[0]
    first_selection = study.windows[0]
    console.print("\n[bold]First OOS result[/bold]")
    console.print(
        f"Window 0 · OOS {first.plan.oos_start} → {first.plan.oos_end} · "
        f"{len(first_selection.symbols)} symbols · "
        f"{len(first_selection.shortlist)} pairs in the shortlist"
    )
    if first_selection.shortlist:
        first_table = Table(box=None, pad_edge=False, header_style="bold")
        first_table.add_column("Pair")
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
        console.print("[yellow]Window 0 has no pairs in the shortlist; check the screening report.[/yellow]")
    console.print(
        f"Window 0 net: [bold]{first.net_usd:,.2f} USD[/bold] · "
        f"trades {first.trades} · MaxDD {from_micro(first.max_drawdown_micro):,.2f} USD · "
        f"funding {from_micro(first.funding_micro):,.2f} USD"
    )
    first_trades = [trade for trade in study.base.trades if trade.window == 0]
    if first_trades:
        console.print("[dim]First trades in window 0:[/dim]")
        for trade in first_trades[:5]:
            console.print(
                f"[dim]  {trade.a}–{trade.b} side {trade.spread_side:+d} · "
                f"{_fmt_day(trade.entry_ts)} → {_fmt_day(trade.exit_ts)} · "
                f"neto {from_micro(trade.net_micro):,.2f} USD · {trade.reason}[/dim]"
            )
    else:
        console.print("[dim]No closed trades in window 0.[/dim]")

    summary = Table(title="Aggregated result", header_style="bold")
    summary.add_column("Bloque")
    summary.add_column("Neto USD", justify="right")
    summary.add_column("Retorno", justify="right")
    summary.add_column("Sharpe", justify="right")
    summary.add_column("MaxDD", justify="right")
    summary.add_column("Trades", justify="right")
    for label, perf, result in (
        ("Base", study.base_performance, study.base),
        ("Stress 2x slippage", study.stress_performance, study.stress),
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
        f"Bootstrap Sharpe 95% CI: "
        f"[{study.bootstrap.sharpe_low:.2f}, {study.bootstrap.sharpe_high:.2f}] · "
        f"median {study.bootstrap.sharpe_median:.2f}"
        if math.isfinite(study.bootstrap.sharpe_low)
        else "Bootstrap Sharpe: not enough samples."
    )
    if study.benchmark is not None:
        console.print(
            f"BTC buy-and-hold: return {study.benchmark.total_return:.2%} · "
            f"Sharpe {study.benchmark.sharpe:.2f} · MaxDD {study.benchmark.max_drawdown:.2%}"
        )
    console.print(
        f"Funding: {study.funding.actual_events}/{study.funding.events} eventos "
        f"realizados ({study.funding.coverage:.1%}) · break-even "
        f"{study.funding.break_even_8h_bps:.2f} pb/8 h"
    )
    console.print(f"Kill: {'passes' if study.kill.passed else 'does not pass'}")
    console.print(f"\n[bold]Veredicto[/bold] {study.verdict}")

    if save:
        reports = Path(cfg.settings.reports_dir)
        reports.mkdir(parents=True, exist_ok=True)
        suffix = "" if engine.kill_enabled else "_nokill"
        tag = f"_{sub.name}" if sub is not None else ""
        if cost_scale != 1.0:
            tag += f"_cost{cost_scale:g}x"
        path = reports / f"walkforward_{venue_name}_{market}_{start}_{windows}w{suffix}{tag}.json"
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
            console.print(f"[red]Could not write the manifest: {exc}[/red]")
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
        console.print(f"Report: [bold]{path}[/bold]")
        console.print(f"Manifest: [bold]{manifest_path}[/bold]")
        markdown_path = report or Path(
            "docs/studies"
        ) / f"walkforward_{venue_name}_{market}_{start}_{windows}w{suffix}{tag}.md"
        markdown_path.parent.mkdir(parents=True, exist_ok=True)
        markdown_path.write_text(render_markdown(payload), encoding="utf-8")
        console.print(f"Markdown: [bold]{markdown_path}[/bold]")

def positive_control(
    seed: int = typer.Option(_CONTROL_DEFAULTS.seed, "--seed", help="Deterministic seed for the synthetic panel."),
    windows: int = typer.Option(_CONTROL_DEFAULTS.windows, "--windows", help="Windows of the real plan (41x30 by default)."),
    is_days: int = typer.Option(_CONTROL_DEFAULTS.is_days, "--is-days", help="In-sample days for the synthetic panel."),
    oos_days: int = typer.Option(_CONTROL_DEFAULTS.oos_days, "--oos-days", help="Out-of-sample days for the synthetic panel."),
    step_days: int = typer.Option(_CONTROL_DEFAULTS.step_days, "--step-days", help="Days between windows."),
    market: str = typer.Option(_CONTROL_DEFAULTS.market, "--market", help="spot or perp for the synthetic panel."),
    half_life_days: float = typer.Option(_CONTROL_DEFAULTS.half_life_days, "--half-life", help="Planted half-life of pair A-B."),
    spread_sd: float = typer.Option(_CONTROL_DEFAULTS.spread_sd, "--spread-sd", help="Standard deviation of the planted spread."),
    beta: float = typer.Option(_CONTROL_DEFAULTS.beta, "--beta", help="Planted beta of the A-B pair."),
    kill: bool = typer.Option(_CONTROL_DEFAULTS.kill_enabled, "--kill/--no-kill", help="Test the configured drawdown kill."),
    save: bool = typer.Option(True, "--save/--no-save", help="Save the control JSON."),
    config_dir: Path = typer.Option(Path("config"), "--config-dir"),
) -> None:
    """Synthetic positive control: selection and engine must recover the edge.

    If it fails, the real walk-forward must not be interpreted. This command
    reads no lake and writes no trial registry; it only tests the machinery.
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


def register(app: typer.Typer) -> None:
    """Attach the commands to the root app."""
    app.command("walkforward")(walkforward)
    app.command("positive-control")(positive_control)

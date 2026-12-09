"""Orchestration and reporting for the paper walk-forward study.

The study keeps every comparison on the same active OOS horizon (the plan is 41
windows; a kill truncates the comparison) and the same cost rules:

* base: conservative funding, one-bar fill delay;
* stress: doubled slippage;
* delay: two-bar fill delay;
* realized: actual funding where the whole interval is covered, conservative
  otherwise;
* null: random pairs (same signals) and random pairs with random entries/sides;
* block bootstrap of daily returns;
* BTC buy-and-hold over the same OOS span;
* kill criteria with an explicit minimum sample.

Nothing in this module talks to a venue or writes orders. It is a research
runner: the CLI owns file names and presentation.
"""

from __future__ import annotations

import math
from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace
from datetime import datetime, timezone

import numpy as np

from pares.backtest.costs import CostModel
from pares.backtest.metrics import (
    BootstrapResult,
    Performance,
    annualized_sharpe,
    block_bootstrap,
    daily_returns,
    funding_coverage,
    max_drawdown,
    performance,
    utc_day,
)
from pares.backtest.walkforward import (
    DAY_MS,
    EngineParams,
    FundingTable,
    MarketData,
    Trade,
    WalkForwardPlan,
    WalkForwardResult,
    WindowData,
    WindowResult,
    run_walkforward,
)
from pares.domain.money import from_micro

NULL_SEED_OFFSET = 1_000


@dataclass(frozen=True, slots=True)
class NullSummary:
    mode: str
    reps: int
    seed: int
    net_returns: tuple[float, ...]
    sharpes: tuple[float, ...]
    trades: tuple[int, ...]
    percentile: float
    p_value: float
    sharpe_percentile: float
    sharpe_p_value: float
    strategy_net_return: float
    strategy_sharpe: float
    mean: float
    median: float
    p95: float
    worst: float
    best: float
    positive_share: float
    skipped: int

    @property
    def beats_null(self) -> bool:
        return self.p_value <= 0.05


@dataclass(frozen=True, slots=True)
class BenchmarkResult:
    label: str
    start: str
    end: str
    total_return: float
    sharpe: float
    max_drawdown: float
    net_usd: float


@dataclass(frozen=True, slots=True)
class FundingSummary:
    events: int
    actual_events: int
    coverage: float
    break_even_8h_bps: float
    base_funding_usd: float
    base_net_usd: float
    realized_net_usd: float | None
    realized_delta_usd: float | None
    windows_with_actual: int
    windows: int


@dataclass(frozen=True, slots=True)
class KillCheck:
    label: str
    passed: bool
    detail: str


@dataclass(frozen=True, slots=True)
class KillSummary:
    checks: tuple[KillCheck, ...]
    passed: bool
    reasons: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class StudyResult:
    plan: WalkForwardPlan
    windows: tuple[WindowData, ...]
    base: WalkForwardResult
    stress: WalkForwardResult
    delay: WalkForwardResult
    realized: WalkForwardResult | None
    null_pairs: NullSummary
    null_all: NullSummary
    bootstrap: BootstrapResult
    benchmark: BenchmarkResult | None
    funding: FundingSummary
    kill: KillSummary
    base_performance: Performance
    stress_performance: Performance
    delay_performance: Performance
    realized_performance: Performance | None
    verdict: str


def _net_return(result: WalkForwardResult) -> float:
    if result.initial_micro <= 0:
        return 0.0
    return result.final_micro / result.initial_micro - 1.0


def active_horizon_end(result: WalkForwardResult, plan: WalkForwardPlan) -> int:
    """Last mark the strategy actually traded, or the planned end."""
    if result.killed_ts is not None:
        return result.killed_ts
    if result.equity_curve:
        return result.equity_curve[-1][0]
    return plan.window(plan.windows - 1).oos_end_ms


def _entry_probs(base: WalkForwardResult) -> dict[int, float]:
    probs: dict[int, float] = {}
    for window in base.windows:
        if window.entry_opportunities > 0:
            probs[window.plan.index] = min(
                1.0, window.entries / window.entry_opportunities
            )
        else:
            probs[window.plan.index] = 0.0
    return probs


def _null_distribution(
    *,
    mode: str,
    reps: int,
    seed: int,
    strategy_net_return: float,
    strategy_sharpe: float,
    net_returns: list[float],
    sharpes: list[float],
    trades: list[int],
    skipped: int,
) -> NullSummary:
    values = np.asarray(net_returns, dtype=float)
    finite = values[np.isfinite(values)]
    sharpe_values = np.asarray([s for s in sharpes if np.isfinite(s)], dtype=float)
    if finite.size == 0:
        return NullSummary(
            mode=mode,
            reps=reps,
            seed=seed,
            net_returns=tuple(net_returns),
            sharpes=tuple(sharpes),
            trades=tuple(trades),
            percentile=float("nan"),
            p_value=float("nan"),
            sharpe_percentile=float("nan"),
            sharpe_p_value=float("nan"),
            strategy_net_return=strategy_net_return,
            strategy_sharpe=strategy_sharpe,
            mean=float("nan"),
            median=float("nan"),
            p95=float("nan"),
            worst=float("nan"),
            best=float("nan"),
            positive_share=float("nan"),
            skipped=skipped,
        )
    percentile = float(np.mean(finite <= strategy_net_return))
    p_value = float((1 + np.sum(finite >= strategy_net_return)) / (finite.size + 1))
    if sharpe_values.size:
        sharpe_percentile = float(np.mean(sharpe_values <= strategy_sharpe))
        sharpe_p = float(
            (1 + np.sum(sharpe_values >= strategy_sharpe)) / (sharpe_values.size + 1)
        )
    else:
        sharpe_percentile = float("nan")
        sharpe_p = float("nan")
    return NullSummary(
        mode=mode,
        reps=reps,
        seed=seed,
        net_returns=tuple(net_returns),
        sharpes=tuple(sharpes),
        trades=tuple(trades),
        percentile=percentile,
        p_value=p_value,
        sharpe_percentile=sharpe_percentile,
        sharpe_p_value=sharpe_p,
        strategy_net_return=strategy_net_return,
        strategy_sharpe=strategy_sharpe,
        mean=float(np.mean(finite)),
        median=float(np.median(finite)),
        p95=float(np.percentile(finite, 95)),
        worst=float(np.min(finite)),
        best=float(np.max(finite)),
        positive_share=float(np.mean(finite > 0)),
        skipped=skipped,
    )


def empty_null(
    *, mode: str, seed: int, strategy_net_return: float, strategy_sharpe: float
) -> NullSummary:
    return NullSummary(
        mode=mode,
        reps=0,
        seed=seed,
        net_returns=(),
        sharpes=(),
        trades=(),
        percentile=float("nan"),
        p_value=float("nan"),
        sharpe_percentile=float("nan"),
        sharpe_p_value=float("nan"),
        strategy_net_return=strategy_net_return,
        strategy_sharpe=strategy_sharpe,
        mean=float("nan"),
        median=float("nan"),
        p95=float("nan"),
        worst=float("nan"),
        best=float("nan"),
        positive_share=float("nan"),
        skipped=0,
    )


def run_null(
    windows: Sequence[WindowData],
    market: MarketData,
    *,
    engine: EngineParams,
    costs: CostModel,
    funding: FundingTable,
    mode: str,
    reps: int,
    seed: int,
    strategy_net_return: float,
    strategy_sharpe: float,
    entry_probs: dict[int, float] | None = None,
    fill_delay: int = 1,
    stop_ms: int | None = None,
    progress: Callable[[int, int], None] | None = None,
) -> NullSummary:
    """Run the integrated null; every rep uses the same active horizon and rules."""
    if mode not in ("random_pairs", "random_all"):
        raise ValueError(f"unknown null mode: {mode}")
    if reps <= 0:
        raise ValueError("reps must be positive")
    net_returns: list[float] = []
    sharpes: list[float] = []
    trades: list[int] = []
    skipped = 0
    for index in range(reps):
        result = run_walkforward(
            windows,
            market,
            engine=engine,
            costs=costs,
            funding=funding,
            mode=mode,
            seed=seed + index,
            entry_probs=entry_probs,
            fill_delay=fill_delay,
            stop_ms=stop_ms,
        )
        if result.trades_count == 0:
            skipped += 1
        net_returns.append(_net_return(result))
        sharpes.append(
            annualized_sharpe(
                daily_returns(result.equity_curve, initial_micro=result.initial_micro)
            )
        )
        trades.append(result.trades_count)
        if progress is not None:
            progress(index + 1, reps)
    return _null_distribution(
        mode=mode,
        reps=reps,
        seed=seed,
        strategy_net_return=strategy_net_return,
        strategy_sharpe=strategy_sharpe,
        net_returns=net_returns,
        sharpes=sharpes,
        trades=trades,
        skipped=skipped,
    )


def btc_benchmark(
    market: MarketData,
    *,
    plan: WalkForwardPlan,
    initial_micro: int,
    end_ms: int | None = None,
) -> BenchmarkResult | None:
    """BTC buy-and-hold over exactly the OOS span, no costs."""
    frame = market.frames.get("BTC")
    if frame is None or frame.empty:
        return None
    start_ms = plan.window(0).oos_start_ms
    end_ms = end_ms or plan.window(plan.windows - 1).oos_end_ms
    end_ms = min(end_ms, plan.window(plan.windows - 1).oos_end_ms)
    frame = frame[
        (frame["open_ts"] >= start_ms) & (frame["open_ts"] + 3_600_000 <= end_ms)
    ]
    if len(frame) < 2:
        return None
    first = float(frame["close"].iloc[0])
    if first <= 0:
        return None
    curve = [
        (int(row.open_ts), int(initial_micro * float(row.close) / first))
        for row in frame.itertuples(index=False)
    ]
    returns = daily_returns(curve, initial_micro=initial_micro)
    total = float(frame["close"].iloc[-1]) / first - 1.0
    return BenchmarkResult(
        label="BTC buy-and-hold",
        start=utc_day(start_ms),
        end=utc_day(end_ms),
        total_return=total,
        sharpe=annualized_sharpe(returns),
        max_drawdown=max_drawdown(curve, initial_micro=initial_micro),
        net_usd=float(from_micro(initial_micro)) * total,
    )


def funding_summary(
    base: WalkForwardResult,
    realized: WalkForwardResult | None,
    *,
    assumed_rate: float,
) -> FundingSummary:
    events = sum(window.funding_events for window in base.windows)
    actual = sum(window.actual_funding_events for window in base.windows)
    coverage, break_even = funding_coverage(
        events=events,
        actual_events=actual,
        funding_micro=base.funding_micro,
        net_micro=base.net_micro,
        assumed_rate=assumed_rate,
    )
    realized_net = realized.net_micro if realized is not None else None
    return FundingSummary(
        events=events,
        actual_events=actual,
        coverage=coverage,
        break_even_8h_bps=break_even * 10_000.0 if math.isfinite(break_even) else float("nan"),
        base_funding_usd=float(from_micro(base.funding_micro)),
        base_net_usd=float(from_micro(base.net_micro)),
        realized_net_usd=(
            float(from_micro(realized_net)) if realized_net is not None else None
        ),
        realized_delta_usd=(
            float(from_micro(realized_net - base.net_micro))
            if realized_net is not None
            else None
        ),
        windows_with_actual=sum(
            1 for window in base.windows if window.actual_funding_events > 0
        ),
        windows=len(base.windows),
    )


def kill_summary(
    base: WalkForwardResult,
    *,
    min_closed_trades: int,
    min_oos_days: int,
    max_drawdown_usd: float,
    min_net_cost_ratio: float,
) -> KillSummary:
    curve = base.equity_curve
    if curve:
        oos_days = (curve[-1][0] - curve[0][0]) / DAY_MS
    else:
        oos_days = 0.0
    drawdown = base.max_drawdown_usd
    ratio = base.net_cost_ratio
    checks = (
        KillCheck(
            "Minimum closed trades",
            base.trades_count >= min_closed_trades,
            f"{base.trades_count} of {min_closed_trades}",
        ),
        KillCheck(
            "OOS days",
            oos_days >= min_oos_days,
            f"{oos_days:.0f} of {min_oos_days}",
        ),
        KillCheck(
            "Maximum drawdown",
            drawdown <= max_drawdown_usd,
            f"{drawdown:,.2f} USD of {max_drawdown_usd:,.2f} USD",
        ),
        KillCheck(
            "Net/costs",
            ratio is not None and ratio >= min_net_cost_ratio,
            (
                f"{ratio:.2f} of {min_net_cost_ratio:.2f}"
                if ratio is not None
                else "no costs"
            ),
        ),
    )
    reasons = tuple(check.label for check in checks if not check.passed)
    return KillSummary(checks=checks, passed=not reasons, reasons=reasons)


def _verdict(
    base: WalkForwardResult,
    *,
    null_pairs: NullSummary,
    null_all: NullSummary,
    bootstrap: BootstrapResult,
    kill: KillSummary,
    stress: WalkForwardResult,
) -> str:
    net = base.net_micro
    if net <= 0:
        return (
            "No OOS edge: the strategy net is negative after costs. "
            "No variant is promoted."
        )
    if not kill.passed:
        return (
            "Positive net, but it fails the sample/risk kill criteria: "
            + ", ".join(kill.reasons)
            + ". That is not enough to claim an edge."
        )
    if not np.isfinite(bootstrap.sharpe_low) or bootstrap.sharpe_low <= 0:
        return (
            "Positive net, but the Sharpe bootstrap CI includes zero: "
            "the result cannot be distinguished from noise with this sample."
        )
    if (
        not np.isfinite(null_pairs.p_value)
        or not np.isfinite(null_all.p_value)
        or (null_pairs.p_value > 0.05 and null_all.p_value > 0.05)
    ):
        return (
            "Positive net and kill criteria met, but no valid null supports "
            "ruling out noise: no edge is claimed."
        )
    if stress.net_micro <= 0:
        return (
            "The baseline net is positive but disappears under stressed slippage: "
            "the result depends on the cost assumption."
        )
    return (
        "Conditional OOS candidate: positive net, kill criteria met, bootstrap CI "
        "above zero and it beats at least one null. This is not production approval; "
        "validation with more complete funding data and an independent review are "
        "still missing."
    )


def run_study(
    windows: Sequence[WindowData],
    market: MarketData,
    *,
    plan: WalkForwardPlan,
    engine: EngineParams,
    costs: CostModel,
    funding: FundingTable,
    null_reps: int = 100,
    bootstrap_reps: int = 1_000,
    bootstrap_block_days: int = 10,
    seed: int = 7,
    progress: Callable[[str, int, int], None] | None = None,
) -> StudyResult:
    """Run base, stress, delay, realized funding, both nulls and BTC."""
    if market.quality and not all(result.passed for result in market.quality):
        raise ValueError("data quality gate failed; do not analyze this market")

    def notify(stage: str, done: int, total: int) -> None:
        if progress is not None:
            progress(stage, done, total)

    base = run_walkforward(
        windows,
        market,
        engine=engine,
        costs=costs,
        funding=funding,
        mode="strategy",
        seed=seed,
        fill_delay=1,
    )
    notify("base", 1, 1)
    # Stress, delay and realized funding are sensitivities of the same capital
    # path, so they stop at the same active OOS horizon as the base.
    active_end = active_horizon_end(base, plan)
    stress = run_walkforward(
        windows,
        market,
        engine=engine,
        costs=replace(costs, stress=True),
        funding=funding,
        mode="strategy",
        seed=seed,
        fill_delay=1,
        stop_ms=active_end,
    )
    notify("estres", 1, 1)
    delay = run_walkforward(
        windows,
        market,
        engine=engine,
        costs=costs,
        funding=funding,
        mode="strategy",
        seed=seed,
        fill_delay=2,
        stop_ms=active_end,
    )
    notify("delay", 1, 1)
    realized = run_walkforward(
        windows,
        market,
        engine=engine,
        costs=costs,
        funding=funding,
        mode="strategy",
        seed=seed,
        funding_mode="realized",
        fill_delay=1,
        stop_ms=active_end,
    )
    notify("funding", 1, 1)

    base_perf = performance(
        curve=base.equity_curve,
        trades=base.trades,
        initial_micro=base.initial_micro,
        final_micro=base.final_micro,
    )
    stress_perf = performance(
        curve=stress.equity_curve,
        trades=stress.trades,
        initial_micro=stress.initial_micro,
        final_micro=stress.final_micro,
    )
    delay_perf = performance(
        curve=delay.equity_curve,
        trades=delay.trades,
        initial_micro=delay.initial_micro,
        final_micro=delay.final_micro,
    )
    realized_perf = (
        performance(
            curve=realized.equity_curve,
            trades=realized.trades,
            initial_micro=realized.initial_micro,
            final_micro=realized.final_micro,
        )
        if realized.trades_count
        else None
    )

    bootstrap = block_bootstrap(
        daily_returns(base.equity_curve, initial_micro=base.initial_micro),
        reps=bootstrap_reps,
        block_days=bootstrap_block_days,
        seed=seed,
    )
    strategy_net = _net_return(base)
    strategy_sharpe = annualized_sharpe(
        daily_returns(base.equity_curve, initial_micro=base.initial_micro)
    )
    # If the strategy is killed, compare null and BTC on the same active
    # horizon. Otherwise the percentile would compare 24 days against 41
    # windows and would be uninterpretable.
    if null_reps > 0:
        null_pairs = run_null(
            windows,
            market,
            engine=engine,
            costs=costs,
            funding=funding,
            mode="random_pairs",
            reps=null_reps,
            seed=seed + NULL_SEED_OFFSET,
            strategy_net_return=strategy_net,
            strategy_sharpe=strategy_sharpe,
            fill_delay=1,
            stop_ms=active_end,
            progress=lambda done, total: notify("nulo pares", done, total),
        )
        null_all = run_null(
            windows,
            market,
            engine=engine,
            costs=costs,
            funding=funding,
            mode="random_all",
            reps=null_reps,
            seed=seed + 2 * NULL_SEED_OFFSET,
            strategy_net_return=strategy_net,
            strategy_sharpe=strategy_sharpe,
            entry_probs=_entry_probs(base),
            fill_delay=1,
            stop_ms=active_end,
            progress=lambda done, total: notify("nulo total", done, total),
        )
    else:
        null_pairs = empty_null(
            mode="random_pairs",
            seed=seed + NULL_SEED_OFFSET,
            strategy_net_return=strategy_net,
            strategy_sharpe=strategy_sharpe,
        )
        null_all = empty_null(
            mode="random_all",
            seed=seed + 2 * NULL_SEED_OFFSET,
            strategy_net_return=strategy_net,
            strategy_sharpe=strategy_sharpe,
        )
    benchmark = btc_benchmark(
        market, plan=plan, initial_micro=base.initial_micro, end_ms=active_end
    )
    funding_info = funding_summary(
        base, realized, assumed_rate=costs.funding_conservative_8h
    )
    kill = kill_summary(
        base,
        min_closed_trades=engine.min_closed_trades,
        min_oos_days=engine.min_oos_days,
        max_drawdown_usd=engine.max_drawdown_usd,
        min_net_cost_ratio=engine.min_net_cost_ratio,
    )
    verdict = _verdict(
        base,
        null_pairs=null_pairs,
        null_all=null_all,
        bootstrap=bootstrap,
        kill=kill,
        stress=stress,
    )
    return StudyResult(
        plan=plan,
        windows=tuple(windows),
        base=base,
        stress=stress,
        delay=delay,
        realized=realized,
        null_pairs=null_pairs,
        null_all=null_all,
        bootstrap=bootstrap,
        benchmark=benchmark,
        funding=funding_info,
        kill=kill,
        base_performance=base_perf,
        stress_performance=stress_perf,
        delay_performance=delay_perf,
        realized_performance=realized_perf,
        verdict=verdict,
    )


# ---------------------------------------------------------------------------
# Serialization
# ---------------------------------------------------------------------------


def _perf_dict(perf: Performance) -> dict[str, object]:
    return {
        "total_return": perf.total_return,
        "annualized_return": perf.annualized_return,
        "sharpe": perf.sharpe,
        "sortino": perf.sortino,
        "max_drawdown": perf.max_drawdown,
        "calmar": perf.calmar,
        "years": perf.years,
        "net_cost_ratio": perf.net_cost_ratio,
        "trades": {
            "count": perf.trades.count,
            "hit_rate": perf.trades.hit_rate,
            "avg_holding_days": perf.trades.avg_holding_days,
            "avg_net_usd": perf.trades.avg_net_usd,
            "gross_usd": perf.trades.gross_usd,
            "fees_usd": perf.trades.fees_usd,
            "slippage_usd": perf.trades.slippage_usd,
            "funding_usd": perf.trades.funding_usd,
            "net_usd": perf.trades.net_usd,
            "turnover_x": perf.trades.turnover_x,
            "median_half_life_is_days": perf.trades.median_half_life_is_days,
            "median_half_life_oos_days": perf.trades.median_half_life_oos_days,
        },
    }


def _trade_dict(trade: Trade) -> dict[str, object]:
    return {
        "window": trade.window,
        "pair": f"{trade.a}–{trade.b}",
        "a": trade.a,
        "b": trade.b,
        "spread_side": trade.spread_side,
        "entry": utc_day(trade.entry_ts),
        "exit": utc_day(trade.exit_ts),
        "entry_z": trade.entry_z,
        "exit_z": trade.exit_z,
        "reason": trade.reason,
        "notional_usd": trade.notional_usd,
        "entry_open_a": trade.entry_open_a,
        "entry_open_b": trade.entry_open_b,
        "gross_usd": float(from_micro(trade.gross_micro)),
        "fees_usd": float(from_micro(trade.fees_micro)),
        "slippage_usd": float(from_micro(trade.slippage_micro)),
        "funding_usd": float(from_micro(trade.funding_micro)),
        "net_usd": float(from_micro(trade.net_micro)),
        "holding_days": trade.holding_days,
        "half_life_is_days": trade.half_life_is_days,
        "half_life_oos_days": trade.half_life_oos_days,
    }


def _window_dict(window: WindowResult) -> dict[str, object]:
    return {
        "index": window.plan.index,
        "is_start": window.plan.is_start,
        "is_end": window.plan.is_end,
        "oos_start": window.plan.oos_start,
        "oos_end": window.plan.oos_end,
        "symbols": window.symbols,
        "passed": window.passed,
        "start_equity_usd": float(from_micro(window.start_equity_micro)),
        "end_equity_usd": float(from_micro(window.end_equity_micro)),
        "net_usd": window.net_usd,
        "gross_usd": float(from_micro(window.gross_micro)),
        "fees_usd": float(from_micro(window.fees_micro)),
        "slippage_usd": float(from_micro(window.slippage_micro)),
        "funding_usd": float(from_micro(window.funding_micro)),
        "trades": window.trades,
        "entries": window.entries,
        "max_drawdown_usd": float(from_micro(window.max_drawdown_micro)),
        "funding_events": window.funding_events,
        "actual_funding_events": window.actual_funding_events,
        "killed": window.killed,
        "error": window.error,
    }


def _null_dict(summary: NullSummary) -> dict[str, object]:
    return {
        "mode": summary.mode,
        "reps": summary.reps,
        "seed": summary.seed,
        "percentile": summary.percentile,
        "p_value": summary.p_value,
        "sharpe_percentile": summary.sharpe_percentile,
        "sharpe_p_value": summary.sharpe_p_value,
        "strategy_net_return": summary.strategy_net_return,
        "strategy_sharpe": summary.strategy_sharpe,
        "mean": summary.mean,
        "median": summary.median,
        "p95": summary.p95,
        "worst": summary.worst,
        "best": summary.best,
        "positive_share": summary.positive_share,
        "skipped": summary.skipped,
        "net_returns": list(summary.net_returns),
        "sharpes": list(summary.sharpes),
        "trades": list(summary.trades),
    }


def study_payload(
    study: StudyResult,
    *,
    costs: CostModel,
    engine: EngineParams,
    generated: str | None = None,
    commit: str = "unknown",
    command: str = "",
    preregistration: str = "docs/preregistration.md",
    amendment: str = "docs/decisions/walkforward-horizon-2026-11-28.md",
    positive_control: dict[str, object] | None = None,
) -> dict[str, object]:
    """JSON-ready payload; every number keeps its units in the key or meta."""
    generated = generated or datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    plan = study.plan
    if study.base.killed_ts is not None:
        active_end = study.base.killed_ts
    elif study.base.equity_curve:
        active_end = study.base.equity_curve[-1][0]
    else:
        active_end = plan.window(plan.windows - 1).oos_end_ms
    active_windows = sum(1 for window in study.base.windows if window.equity_curve)
    active_days = (active_end - plan.window(0).oos_start_ms) / DAY_MS
    payload: dict[str, object] = {
        "meta": {
            "generated": generated,
            "commit": commit,
            "command": command,
            "preregistration": preregistration,
            "amendment": amendment,
            "mode": "paper",
            "live_enabled": False,
            "plan": {
                "start": utc_day(plan.start_ms),
                "windows": plan.windows,
                "is_days": plan.is_days,
                "oos_days": plan.oos_days,
                "step_days": plan.step_days,
                "oos_start": utc_day(plan.window(0).oos_start_ms),
                "oos_end": utc_day(plan.window(plan.windows - 1).oos_end_ms),
                "active_end": utc_day(active_end),
                "active_windows": active_windows,
                "active_days": active_days,
                "z_frequency": "hourly",
                "fill_delay_bars": 1,
            },
            "engine": {
                "capital_usd": engine.capital_usd,
                "entry_z": engine.entry_z,
                "exit_z": engine.exit_z,
                "stop_z": engine.stop_z,
                "time_stop_days": engine.time_stop_days,
                "max_pairs": engine.max_pairs,
                "per_pair_gross_pct": engine.per_pair_gross_pct,
                "aggregate_stop_risk_usd": engine.aggregate_stop_risk_usd,
                "max_drawdown_usd": engine.max_drawdown_usd,
                "kill_enabled": engine.kill_enabled,
                "neutrality": engine.neutrality,
            },
            "costs": {
                "taker_fee": costs.taker_fee,
                "slippage_alpha": costs.slippage_alpha,
                "slippage_floor_bps": costs.slippage_floor_bps,
                "slippage_cap_bps": costs.slippage_cap_bps,
                "slippage_stress_multiplier": costs.slippage_stress_multiplier,
                "funding_conservative_8h": costs.funding_conservative_8h,
                "borrow_daily": costs.borrow_daily,
            },
        },
        "summary": {
            "initial_usd": float(from_micro(study.base.initial_micro)),
            "final_usd": float(from_micro(study.base.final_micro)),
            "net_usd": float(from_micro(study.base.net_micro)),
            "net_return": study.base_performance.total_return,
            "sharpe": study.base_performance.sharpe,
            "max_drawdown": study.base_performance.max_drawdown,
            "trades": study.base.trades_count,
            "active_end": utc_day(active_end),
            "active_windows": active_windows,
            "active_days": active_days,
            "verdict": study.verdict,
            "beats_null_pairs": study.null_pairs.beats_null,
            "beats_null_all": study.null_all.beats_null,
        },
        "performance": {
            "base": _perf_dict(study.base_performance),
            "stress": _perf_dict(study.stress_performance),
            "delay_2_bars": _perf_dict(study.delay_performance),
            "realized_funding": (
                _perf_dict(study.realized_performance)
                if study.realized_performance is not None
                else None
            ),
        },
        "windows": [_window_dict(window) for window in study.base.windows],
        "first_oos": {
            "window": _window_dict(study.base.windows[0]),
            "pairs": [
                {
                    "pair": f"{pair.a}–{pair.b}",
                    "beta": pair.beta,
                    "half_life_is_days": pair.half_life_days,
                    "q": pair.q,
                }
                for pair in study.windows[0].shortlist
            ]
            if study.windows
            else [],
        },
        "trades": [_trade_dict(trade) for trade in study.base.trades],
        "null": {
            "random_pairs": _null_dict(study.null_pairs),
            "random_all": _null_dict(study.null_all),
        },
        "bootstrap": {
            "reps": study.bootstrap.reps,
            "block_days": study.bootstrap.block_days,
            "sharpe_low": study.bootstrap.sharpe_low,
            "sharpe_median": study.bootstrap.sharpe_median,
            "sharpe_high": study.bootstrap.sharpe_high,
            "return_low": study.bootstrap.return_low,
            "return_median": study.bootstrap.return_median,
            "return_high": study.bootstrap.return_high,
        },
        "benchmark": (
            {
                "label": study.benchmark.label,
                "start": study.benchmark.start,
                "end": study.benchmark.end,
                "total_return": study.benchmark.total_return,
                "sharpe": study.benchmark.sharpe,
                "max_drawdown": study.benchmark.max_drawdown,
                "net_usd": study.benchmark.net_usd,
            }
            if study.benchmark is not None
            else None
        ),
        "funding": {
            "events": study.funding.events,
            "actual_events": study.funding.actual_events,
            "coverage": study.funding.coverage,
            "break_even_8h_bps": study.funding.break_even_8h_bps,
            "base_funding_usd": study.funding.base_funding_usd,
            "base_net_usd": study.funding.base_net_usd,
            "realized_net_usd": study.funding.realized_net_usd,
            "realized_delta_usd": study.funding.realized_delta_usd,
            "windows_with_actual": study.funding.windows_with_actual,
            "windows": study.funding.windows,
        },
        "kill": {
            "passed": study.kill.passed,
            "checks": [
                {"label": check.label, "passed": check.passed, "detail": check.detail}
                for check in study.kill.checks
            ],
            "reasons": list(study.kill.reasons),
        },
        "limits": [
            "Conservative funding across almost the whole OOS: only windows with complete coverage use the realized rate.",
            "The stop and time stop are evaluated at the close and filled at the next open; there is no intrabar stop.",
            "The BTC benchmark is buy-and-hold without costs, not a traded portfolio.",
            "The random_all null uses the entry probabilities observed in the strategy, not a perfectly independent distribution.",
            "The gate and the universe were not changed in this study.",
            "Minimum free margin is not implemented. Per-pair realized drawdown now blocks a pair; the portfolio kill still uses aggregate drawdown and the minimum sample.",
            "The pre-registration lives in docs/preregistration.md and was added in the same commit as the engine, after the run; it is not a pre-registration committed before looking at OOS.",
        ],
    }
    if positive_control is not None:
        payload["positive_control"] = positive_control
    return payload


def render_markdown(payload: dict[str, object]) -> str:
    """Human-readable report in neutral Spanish, generated from the JSON payload."""
    meta = payload["meta"]  # type: ignore[assignment]
    summary = payload["summary"]  # type: ignore[assignment]
    perf = payload["performance"]  # type: ignore[assignment]
    base = perf["base"]  # type: ignore[assignment]
    stress = perf["stress"]  # type: ignore[assignment]
    delay = perf["delay_2_bars"]  # type: ignore[assignment]
    realized = perf.get("realized_funding")  # type: ignore[assignment]
    bootstrap = payload["bootstrap"]  # type: ignore[assignment]
    null = payload["null"]  # type: ignore[assignment]
    funding = payload["funding"]  # type: ignore[assignment]
    kill = payload["kill"]  # type: ignore[assignment]
    benchmark = payload.get("benchmark")  # type: ignore[assignment]

    def usd(value: object) -> str:
        try:
            return f"{float(value):,.2f}"
        except (TypeError, ValueError):
            return "—"

    def pct(value: object) -> str:
        try:
            return f"{float(value):.2%}"
        except (TypeError, ValueError):
            return "—"

    def num(value: object, digits: int = 2) -> str:
        try:
            return f"{float(value):,.{digits}f}"
        except (TypeError, ValueError):
            return "—"

    lines: list[str] = [
        "# Walk-forward OOS with costs, null and funding",
        "",
        f"Generated: {meta['generated']} · base commit `{meta['commit']}` · paper, `live_enabled=false`.",
        f"Pre-registration: `{meta['preregistration']}` · horizon amendment: `{meta['amendment']}`.",
        "",
        f"Plan: {meta['plan']['windows']} windows, IS {meta['plan']['is_days']} d, "
        f"OOS {meta['plan']['oos_days']} d, step {meta['plan']['step_days']} d; "
        f"OOS {meta['plan']['oos_start']} → {meta['plan']['oos_end']}. "
        "β, μ and σ are frozen in the IS; z is estimated from the hourly spread; "
        "the fill is at the next bar open.",
        "",
    ]
    if meta.get("diagnostic"):
        lines += [
            "**Diagnostic run:** the plan or the market does not match the "
            "41×30 perp reference autopsy; the positive control does not certify it.",
            "",
        ]
    lines += [
        f"Active strategy horizon: {summary['active_windows']} of "
        f"{meta['plan']['windows']} windows, through {summary['active_end']} "
        f"({summary['active_days']:.0f} OOS days). The null and BTC are trimmed to the "
        "same horizon so the percentile is comparable.",
        f"Kill: {'active' if meta['engine'].get('kill_enabled', True) else 'disabled (diagnostic)'}.",
        "",
        "## Baseline result",
        "",
        "| Metric | Base | 2× slippage stress | 2-bar delay |",
        "|---|---:|---:|---:|",
        f"| Net | {usd(summary['net_usd'])} USD | {usd(stress['trades']['net_usd'])} USD | {usd(delay['trades']['net_usd'])} USD |",
        f"| Total return | {pct(base['total_return'])} | {pct(stress['total_return'])} | {pct(delay['total_return'])} |",
        f"| Annualized Sharpe | {num(base['sharpe'])} | {num(stress['sharpe'])} | {num(delay['sharpe'])} |",
        f"| Sortino | {num(base['sortino'])} | {num(stress['sortino'])} | {num(delay['sortino'])} |",
        f"| MaxDD MTM | {pct(base['max_drawdown'])} | {pct(stress['max_drawdown'])} | {pct(delay['max_drawdown'])} |",
        f"| Calmar | {num(base['calmar'])} | {num(stress['calmar'])} | {num(delay['calmar'])} |",
        f"| Trades | {base['trades']['count']} | {stress['trades']['count']} | {delay['trades']['count']} |",
        f"| Hit rate | {pct(base['trades']['hit_rate'])} | {pct(stress['trades']['hit_rate'])} | {pct(delay['trades']['hit_rate'])} |",
        f"| Average holding | {num(base['trades']['avg_holding_days'])} d | {num(stress['trades']['avg_holding_days'])} d | {num(delay['trades']['avg_holding_days'])} d |",
        f"| Half-life IS / OOS (median) | {num(base['trades']['median_half_life_is_days'])} / {num(base['trades']['median_half_life_oos_days'])} d | {num(stress['trades']['median_half_life_is_days'])} / {num(stress['trades']['median_half_life_oos_days'])} d | {num(delay['trades']['median_half_life_is_days'])} / {num(delay['trades']['median_half_life_oos_days'])} d |",
        f"| Net/costs | {num(base['net_cost_ratio'])} | {num(stress['net_cost_ratio'])} | {num(delay['net_cost_ratio'])} |",
        "",
        f"Baseline costs: fees {usd(base['trades']['fees_usd'])} USD, slippage "
        f"{usd(base['trades']['slippage_usd'])} USD, funding "
        f"{usd(base['trades']['funding_usd'])} USD. Gross "
        f"{usd(base['trades']['gross_usd'])} USD; net {usd(base['trades']['net_usd'])} USD. "
        f"Turnover {num(base['trades']['turnover_x'])}× capital per year "
        "(one leg; both legs double the turnover).",
        "",
    ]
    if realized is not None:
        lines += [
            f"With realized funding where coverage is complete, the net is "
            f"{usd(realized['trades']['net_usd'])} USD (delta "
            f"{usd(funding['realized_delta_usd'])} USD versus the conservative model).",
            "",
        ]

    first = payload.get("first_oos") or {}
    first_window = first.get("window") if isinstance(first, dict) else None
    if isinstance(first_window, dict):
        lines += [
            "## First OOS result",
            "",
            f"Window 0: OOS {first_window['oos_start']} → {first_window['oos_end']} · "
            f"{first_window['symbols']} symbols · {first_window['passed']} pairs in the shortlist · "
            f"net {usd(first_window['net_usd'])} USD · {first_window['trades']} trades · "
            f"MaxDD {usd(first_window['max_drawdown_usd'])} USD.",
            "",
        ]
        pairs = first.get("pairs") if isinstance(first, dict) else None
        if pairs:
            lines += ["| Pair | β | Half-life IS | q |", "|---|---:|---:|---:|"]
            for pair in pairs:
                lines.append(
                    f"| {pair['pair']} | {num(pair['beta'])} | "
                    f"{num(pair['half_life_is_days'])} d | {num(pair['q'], 3)} |"
                )
            lines.append("")

    lines += [
        "## Integrated null",
        "",
        "The null uses the same rules and costs and is trimmed to the same active "
        "horizon as the strategy. `random_pairs` picks random pairs from each "
        "window's candidates and keeps the real signals; `random_all` also "
        "randomizes entries and sides with the entry probability observed in the "
        "strategy.",
        "",
    ]
    if null["random_pairs"]["reps"]:
        lines += [
            "| Null | Reps | Net percentile | p (net) | Sharpe percentile | p (Sharpe) | Median net | P95 net | Best net | No trades |",
            "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
        ]
        for key, label in (("random_pairs", "Random pairs"), ("random_all", "Random entries and sides")):
            row = null[key]
            lines.append(
                f"| {label} | {row['reps']} | {pct(row['percentile'])} | "
                f"{num(row['p_value'], 3)} | {pct(row['sharpe_percentile'])} | "
                f"{num(row['sharpe_p_value'], 3)} | {pct(row['median'])} | "
                f"{pct(row['p95'])} | {pct(row['best'])} | {row['skipped']} |"
            )
        lines += [
            "",
            f"The strategy sits at percentile {pct(null['random_pairs']['percentile'])} "
            f"of the random-pairs null and {pct(null['random_all']['percentile'])} "
            "of the null that also randomizes entries and sides. A low percentile "
            "(near 0) means the strategy did worse than almost every null; a high "
            "percentile alone is not enough if the bootstrap CI includes zero.",
        ]
    else:
        lines.append("Null not run in this diagnostic run (`--null-reps 0`).")
    lines += [
        "",
        "## Bootstrap and benchmark",
        "",
        f"Block bootstrap of {bootstrap['block_days']} days, "
        f"{bootstrap['reps']} repeats: Sharpe 95% CI "
        f"[{num(bootstrap['sharpe_low'])}, {num(bootstrap['sharpe_high'])}], "
        f"median {num(bootstrap['sharpe_median'])}; return 95% CI "
        f"[{pct(bootstrap['return_low'])}, {pct(bootstrap['return_high'])}].",
        "",
    ]
    if benchmark is not None:
        lines.append(
            f"BTC buy-and-hold over the same OOS span: return "
            f"{pct(benchmark['total_return'])}, Sharpe {num(benchmark['sharpe'])}, "
            f"MaxDD {pct(benchmark['max_drawdown'])}, net "
            f"{usd(benchmark['net_usd'])} USD on the initial capital."
        )
    else:
        lines.append("BTC buy-and-hold: not available in the lake for this span.")
    lines += [
        "",
        "## Funding",
        "",
        f"Funding events per leg: {funding['actual_events']} realized of "
        f"{funding['events']} ({pct(funding['coverage'])}). Windows with a realized "
        f"event: {funding['windows_with_actual']}/{funding['windows']}. "
        f"Conservative funding: {usd(funding['base_funding_usd'])} USD. "
        f"Funding rate per 8 h that brings net to zero: "
        f"{num(funding['break_even_8h_bps'])} bp.",
        "",
        "Most of the OOS has no complete funding history. The conservative model "
        "charges the adverse rate to both legs; the realized column only replaces "
        "that assumption when the whole interval is covered. Rates are not mixed "
        "within one interval.",
        "",
        "## Kill criteria",
        "",
        "| Criterio | Estado | Detalle |",
        "|---|---|---|",
    ]
    for check in kill["checks"]:
        lines.append(
            f"| {check['label']} | {'pass' if check['passed'] else 'fail'} | "
            f"{check['detail']} |"
        )
    lines += [
        "",
        f"Global kill: **{'pass' if kill['passed'] else 'fail'}**"
        + (f" ({'; '.join(kill['reasons'])})" if kill["reasons"] else "."),
        "Kill drawdown is measured in USD from the run's equity peak; the "
        "percentage MaxDD uses that same peak as its denominator.",
        "",
    ]

    control = payload.get("positive_control")
    if isinstance(control, dict):
        synthetic = control.get("synthetic", {})
        selection = control.get("selection", {})
        engine = control.get("engine", {})
        lines += [
            "## Synthetic positive control",
            "",
            f"Result: **{'PASS' if control.get('passed') else 'FAIL'}**; "
            f"real autopsy {'interpretable' if control.get('real_autopsy_interpretable') else 'NOT interpretable'}.",
            f"Panel: {synthetic.get('windows')} windows × OOS {synthetic.get('oos_days')} d "
            f"(IS {synthetic.get('is_days')} d), seed {synthetic.get('seed')}; "
            f"A–B selected in {len(selection.get('selected_windows', []))} windows.",
            f"Synthetic engine: {usd(engine.get('net_usd'))} USD, "
            f"{engine.get('trades', '—')} trades, Sharpe {num(engine.get('sharpe'))}, "
            f"stress {usd(engine.get('stress_net_usd'))} USD; "
            f"kill {'passes' if engine.get('kill_passed') else 'does not pass'}.",
            "",
            "| Check | Status | Detail |",
            "|---|---|---|",
        ]
        for check in control.get("checks", []):
            lines.append(
                f"| {check.get('label', '—')} | "
                f"{'pass' if check.get('passed') else 'fail'} | "
                f"{check.get('detail', '—')} |"
            )
        lines += ["", "---", ""]

    lines += [
        "## Verdict",
        "",
        summary["verdict"],
        "",
        "## Limits",
        "",
    ]
    lines += [f"- {limit}" for limit in payload["limits"]]  # type: ignore[union-attr]
    lines += [
        "",
        "This report changes neither the gate nor the universe. The run is paper: "
        "there is no real execution path, credentials or orders.",
        "",
    ]
    return "\n".join(lines)

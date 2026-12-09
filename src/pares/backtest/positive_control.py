"""Synthetic positive control for the paper walk-forward engine.

The control is independent of the real lake, but it does not bypass the study
pipeline. It builds a deterministic market with one known cointegrated pair,
feeds it through the same instruments snapshot, universe, ``prepare_windows``,
screen, funding table and simulated engine as the real walk-forward, and then
checks that the planted edge survives costs and slippage stress.

It is a behavioural check of the machinery, not a market result and not a trial
of the real strategy. The real walk-forward must only be interpreted after this
control passes; the CLI applies that gate before it reads any lake data.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, replace
from typing import Any

import numpy as np
import pandas as pd

from pares.backtest.costs import CostModel
from pares.backtest.metrics import Performance
from pares.backtest.runner import KillSummary, StudyResult, run_study
from pares.backtest.walkforward import (
    EngineParams,
    FundingTable,
    MarketData,
    WalkForwardPlan,
    WalkForwardResult,
    WindowData,
    load_market,
    prepare_windows,
    run_walkforward,
    screen_params_from_config,
)
from pares.config.loaders import AppConfig
from pares.config.models import SymbolSpec
from pares.stats.screen import PairResult
from pares.universe import InstrumentRecord, InstrumentSnapshot

HOUR_MS = 3_600_000
DAY_MS = 86_400_000
BASE_MS = 1_672_531_200_000  # 2023-01-01 00:00 UTC
VENUE = "okx"
MARKET = "perp"
SYMBOLS = ("A", "B", "D0", "D1")
PLANTED_PAIR = ("A", "B")
PAIR_SET = frozenset(PLANTED_PAIR)


@dataclass(frozen=True, slots=True)
class SyntheticSpec:
    """Knobs of the synthetic panel. Defaults mirror the real study shape."""

    seed: int = 7
    windows: int = 41
    is_days: int = 180
    oos_days: int = 30
    step_days: int = 30
    half_life_days: float = 2.0
    spread_sd: float = 0.02
    beta: float = 1.0
    common_vol: float = 0.0025
    kill_enabled: bool = True
    market: str = MARKET

    def __post_init__(self) -> None:
        if self.seed < 0:
            raise ValueError("seed must be non-negative")
        if self.windows < 1:
            raise ValueError("windows must be at least 1")
        if self.is_days < 30:
            raise ValueError("is_days must be at least 30")
        if self.oos_days < 1:
            raise ValueError("oos_days must be positive")
        if self.step_days < self.oos_days:
            raise ValueError("step_days must be >= oos_days")
        if self.half_life_days <= 0:
            raise ValueError("half_life_days must be positive")
        if self.spread_sd <= 0:
            raise ValueError("spread_sd must be positive")
        if self.common_vol <= 0:
            raise ValueError("common_vol must be positive")
        if self.market not in {"spot", "perp"}:
            raise ValueError("market must be spot or perp")


@dataclass(frozen=True, slots=True)
class SyntheticPanel:
    """Prepared windows and loaded market for one synthetic universe."""

    plan: WalkForwardPlan
    market: MarketData
    windows: tuple[WindowData, ...]
    planted_pair: PairResult | None
    selected_windows: tuple[int, ...]


@dataclass(frozen=True, slots=True)
class ControlCheck:
    label: str
    passed: bool
    detail: str


@dataclass(frozen=True, slots=True)
class PositiveControlResult:
    spec: SyntheticSpec
    checks: tuple[ControlCheck, ...]
    windows: tuple[WindowData, ...]
    selected_windows: tuple[int, ...]
    negative_selected_windows: tuple[int, ...]
    planted_pair: PairResult | None
    base: WalkForwardResult | None
    stress: WalkForwardResult | None
    base_performance: Performance | None
    stress_performance: Performance | None
    kill: KillSummary | None
    study: StudyResult | None
    negative_trades: int
    negative_net_usd: float
    fills_ok: bool
    lookahead_ok: bool
    gross_usd: float
    error: str | None = None

    @property
    def passed(self) -> bool:
        return self.error is None and bool(self.checks) and all(
            check.passed for check in self.checks
        )

    @property
    def real_autopsy_interpretable(self) -> bool:
        """The real OOS report is interpretable only after this control."""
        return self.passed

    @property
    def base_sharpe(self) -> float:
        return (
            self.base_performance.sharpe
            if self.base_performance is not None
            else float("nan")
        )

    @property
    def stress_sharpe(self) -> float:
        return (
            self.stress_performance.sharpe
            if self.stress_performance is not None
            else float("nan")
        )


class _SyntheticReader:
    """The read-only subset of ``LakeReader`` that ``prepare_windows`` uses."""

    def __init__(self, frames: dict[str, pd.DataFrame]) -> None:
        self.frames = frames

    def read_bars(
        self,
        *,
        venue: str,
        market: str,
        symbol: str,
        timeframe: str,
        start_ms: int | None = None,
        end_ms: int | None = None,
    ) -> pd.DataFrame:
        frame = self.frames.get(symbol)
        if frame is None:
            return pd.DataFrame()
        if start_ms is not None:
            frame = frame[frame["open_ts"] >= start_ms]
        if end_ms is not None:
            frame = frame[frame["open_ts"] <= end_ms]
        return frame.reset_index(drop=True)


def _synthetic_specs() -> list[SymbolSpec]:
    return [
        SymbolSpec(
            symbol=symbol,
            group="control",
            okx_spot=f"{symbol}-USDT",
            okx_perp=f"{symbol}-USDT-SWAP",
        )
        for symbol in SYMBOLS
    ]


def _synthetic_snapshot() -> InstrumentSnapshot:
    records: list[InstrumentRecord] = []
    for symbol in SYMBOLS:
        for market, inst_id in (
            ("spot", f"{symbol}-USDT"),
            ("perp", f"{symbol}-USDT-SWAP"),
        ):
            records.append(
                InstrumentRecord(
                    venue=VENUE,
                    market=market,
                    symbol=symbol,
                    inst_id=inst_id,
                    tick_size=0.01,
                    lot_size=0.001,
                    listed_ts=BASE_MS - 500 * DAY_MS,
                )
            )
    return InstrumentSnapshot(
        venue=VENUE,
        captured_ms=BASE_MS,
        valid_from=BASE_MS,
        valid_to=None,
        instruments=tuple(records),
    )


def _synthetic_frames(
    spec: SyntheticSpec, *, planted: bool
) -> dict[str, pd.DataFrame]:
    rng = np.random.default_rng(spec.seed)
    bars = (
        (spec.windows - 1) * spec.step_days
        + spec.is_days
        + spec.oos_days
        + 1
    ) * 24
    common = np.cumsum(rng.normal(0.0, spec.common_vol, bars))
    if planted:
        phi = 0.5 ** (1.0 / (spec.half_life_days * 24.0))
        spread = np.empty(bars)
        spread[0] = rng.normal(0.0, spec.spread_sd)
        innovation = spec.spread_sd * math.sqrt(1.0 - phi * phi)
        for index in range(1, bars):
            spread[index] = phi * spread[index - 1] + rng.normal(0.0, innovation)
    else:
        spread = np.cumsum(rng.normal(0.0, spec.common_vol * 1.5, bars))
    prices: dict[str, np.ndarray] = {
        "A": 100.0 * np.exp(spec.beta * common + spread),
        "B": 100.0 * np.exp(common),
    }
    for index in (0, 1):
        prices[f"D{index}"] = 100.0 * np.exp(
            np.cumsum(rng.normal(0.0, spec.common_vol * 2.0, bars))
        )

    timestamps = BASE_MS + np.arange(bars) * HOUR_MS
    frames: dict[str, pd.DataFrame] = {}
    for symbol, close in prices.items():
        # The open is not the signal bar's close: a look-ahead fill would now
        # produce a different PnL than the intended next-open fill.
        open_ = np.r_[close[0], close[:-1]] * np.exp(
            rng.normal(0.0, spec.common_vol * 0.32, bars)
        )
        high = np.maximum(open_, close) * 1.001
        low = np.minimum(open_, close) * 0.999
        frames[symbol] = pd.DataFrame(
            {
                "open_ts": timestamps,
                "open": open_,
                "high": high,
                "low": low,
                "close": close,
                "volume_base": np.full(bars, 100_000.0),
                "volume_quote": np.full(bars, 4_000_000.0),
            }
        )
    return frames


def _selected_windows(
    windows: tuple[WindowData, ...],
) -> tuple[tuple[int, ...], PairResult | None]:
    selected: list[int] = []
    first_pair: PairResult | None = None
    for window in windows:
        pair = next(
            (
                item
                for item in window.shortlist
                if frozenset((item.a, item.b)) == PAIR_SET
            ),
            None,
        )
        if pair is not None:
            selected.append(window.plan.index)
            if first_pair is None:
                first_pair = pair
    return tuple(selected), first_pair


def build_synthetic_panel(
    cfg: AppConfig,
    *,
    spec: SyntheticSpec | None = None,
    planted: bool = True,
) -> SyntheticPanel:
    """Generate the market and run the real ``prepare_windows`` path on it.

    ``planted=False`` replaces the stationary spread with a random walk. It is
    used by the negative control: a screen that selects A/B there is not
    specific and the positive control is not trustworthy.
    """
    spec = spec or SyntheticSpec()
    # The synthetic panel has no BTC series. The regime gate is a real-market
    # risk rule, so the control disables it instead of blocking every window.
    strategy = cfg.strategy.model_copy(deep=True)
    strategy.selection.regime_filter = False
    cfg = replace(cfg, strategy=strategy)
    frames = _synthetic_frames(spec, planted=planted)
    plan = WalkForwardPlan(
        start_ms=BASE_MS,
        windows=spec.windows,
        is_days=spec.is_days,
        oos_days=spec.oos_days,
        step_days=spec.step_days,
    )
    params = screen_params_from_config(cfg, is_days=spec.is_days)
    reader = _SyntheticReader(frames)
    windows = tuple(
        prepare_windows(
            reader,
            cfg,
            plan=plan,
            params=params,
            declared=_synthetic_specs(),
            snapshot=_synthetic_snapshot(),
            venue=VENUE,
            market=spec.market,
        )
    )
    market = load_market(
        reader,
        venue=VENUE,
        market=spec.market,
        symbols=SYMBOLS,
        start_ms=plan.data_start_ms,
        end_ms=plan.data_end_ms,
    )
    selected, planted_pair = _selected_windows(windows)
    return SyntheticPanel(
        plan=plan,
        market=market,
        windows=windows,
        planted_pair=planted_pair,
        selected_windows=selected,
    )


def _check(label: str, passed: bool, detail: str) -> ControlCheck:
    return ControlCheck(label=label, passed=bool(passed), detail=detail)


def _lookahead_check(
    windows: tuple[WindowData, ...],
    frames: dict[str, pd.DataFrame],
    *,
    engine: EngineParams,
    costs: CostModel,
    cut_ts: int,
    expected: tuple[tuple[int, float], ...],
) -> tuple[bool, str]:
    """Mutate all bars from the last fill onward and compare every entry.

    A causal entry can only use bars before its own fill. Changing the last
    fill and everything after it must therefore leave the timestamp and z of
    every existing entry unchanged.
    """
    mutated = {symbol: frame.copy() for symbol, frame in frames.items()}
    for frame in mutated.values():
        mask = frame["open_ts"] >= cut_ts
        if not mask.any():
            return False, "no future bars to mutate"
        frame.loc[mask, ["open", "close"]] *= 1.35
    result = run_walkforward(
        windows,
        MarketData(frames=mutated),
        engine=engine,
        costs=costs,
        funding=FundingTable({}),
        mode="strategy",
        seed=1,
    )
    actual = tuple((trade.entry_ts, trade.entry_z) for trade in result.trades)
    same_count = len(actual) == len(expected)
    same_entries = same_count and all(
        left[0] == right[0]
        and math.isclose(left[1], right[1], rel_tol=0.0, abs_tol=1e-12)
        for left, right in zip(actual, expected, strict=True)
    )
    return (
        same_entries,
        f"original entries={len(expected)}; mutated={len(actual)}; "
        f"same entries={same_entries}",
    )


def _fill_check(
    trades,
    frames: dict[str, pd.DataFrame],
) -> tuple[bool, str]:
    """Every raw entry price must be the open of its own entry bar."""
    if not trades:
        return False, "no trades to check"
    opens = {
        symbol: frame.set_index("open_ts")["open"]
        for symbol, frame in frames.items()
    }
    checked = 0
    for trade in trades:
        for symbol, price in (
            (trade.a, trade.entry_open_a),
            (trade.b, trade.entry_open_b),
        ):
            series = opens.get(symbol)
            if series is None or trade.entry_ts not in series.index:
                return False, f"missing entry bar {symbol}@{trade.entry_ts}"
            expected = float(series.loc[trade.entry_ts])
            if not math.isclose(price, expected, rel_tol=1e-12, abs_tol=1e-12):
                return (
                    False,
                    f"{symbol}@{trade.entry_ts}: open={expected:.6f}, "
                    f"fill declarado={price:.6f}",
                )
            checked += 1
    return True, f"{checked} legs checked against the open of their bar"


def run_positive_control(
    cfg: AppConfig,
    *,
    spec: SyntheticSpec | None = None,
) -> PositiveControlResult:
    """Run the full synthetic universe -> screen -> engine path and checks."""
    spec = spec or SyntheticSpec()
    checks: list[ControlCheck] = []
    try:
        panel = build_synthetic_panel(cfg, spec=spec, planted=True)
        negative = build_synthetic_panel(cfg, spec=spec, planted=False)
    except (ValueError, ArithmeticError) as exc:
        return PositiveControlResult(
            spec=spec,
            checks=(_check("Synthetic pipeline prepared", False, str(exc)),),
            windows=(),
            selected_windows=(),
            negative_selected_windows=(),
            planted_pair=None,
            base=None,
            stress=None,
            base_performance=None,
            stress_performance=None,
            kill=None,
            study=None,
            negative_trades=0,
            negative_net_usd=0.0,
            fills_ok=False,
            lookahead_ok=False,
            gross_usd=0.0,
            error=str(exc),
        )

    windows = panel.windows
    selected = panel.selected_windows
    negative_selected, _ = _selected_windows(negative.windows)
    expected_windows = spec.windows
    minimum_selected = max(1, spec.windows // 2)
    selected_sets = {
        frozenset((item.a, item.b))
        for window in windows
        for item in window.shortlist
    }
    extra_selected = selected_sets - {PAIR_SET}
    negative_engine = replace(
        EngineParams.from_config(cfg), kill_enabled=spec.kill_enabled
    )
    negative_costs = CostModel.from_config(cfg.costs)
    negative_result = run_walkforward(
        negative.windows,
        negative.market,
        engine=negative_engine,
        costs=negative_costs,
        funding=FundingTable({}),
        mode="strategy",
        seed=spec.seed,
    )
    checks.extend(
        (
            _check(
                "prepare_windows prepares the whole plan",
                len(windows) == expected_windows
                and all(window.error is None for window in windows),
                f"{len(windows)}/{expected_windows} windows; "
                f"{sum(1 for window in windows if window.error)} with errors",
            ),
            _check(
                "The planted pair passes the gate in most windows",
                len(selected) >= minimum_selected,
                f"{len(selected)}/{expected_windows} windows; "
                f"minimum={minimum_selected}",
            ),
            _check(
                "The selection does not add pairs outside the control",
                not extra_selected,
                f"extra pairs={sorted(tuple(sorted(pair)) for pair in extra_selected)}",
            ),
            _check(
                "The no-edge panel does not select A–B",
                not negative_selected,
                f"windows with A–B={list(negative_selected)}",
            ),
            _check(
                "The no-edge panel produces no trades",
                negative_result.trades_count == 0,
                f"trades={negative_result.trades_count}; "
                f"net={negative_result.net_usd:,.2f} USD",
            ),
        )
    )

    pair = panel.planted_pair
    checks.append(
        _check(
            "The planted pair has recoverable parameters",
            pair is not None
            and abs(pair.beta - spec.beta) <= 0.25
            and abs(pair.half_life_days - spec.half_life_days) <= 1.0,
            (
                f"β={pair.beta:.3f}; HL={pair.half_life_days:.2f} d"
                if pair is not None
                else "A–B was not selected"
            ),
        )
    )

    base = None
    stress = None
    base_perf = None
    stress_perf = None
    kill = None
    study = None
    fills_ok = False
    lookahead_ok = False
    gross_usd = 0.0
    if pair is not None and selected:
        engine = replace(
            EngineParams.from_config(cfg), kill_enabled=spec.kill_enabled
        )
        costs = CostModel.from_config(cfg.costs)
        market = panel.market
        study = run_study(
            windows,
            market,
            plan=panel.plan,
            engine=engine,
            costs=costs,
            funding=FundingTable({}),
            null_reps=0,
            bootstrap_reps=20,
            bootstrap_block_days=10,
            seed=spec.seed,
        )
        base = study.base
        stress = study.stress
        base_perf = study.base_performance
        stress_perf = study.stress_performance
        kill = study.kill
        gross_usd = float(
            sum(window.gross_micro for window in base.windows) / 1_000_000
        )
        fills_ok, fills_detail = _fill_check(base.trades, market.frames)
        if base.trades:
            last = base.trades[-1]
            expected_entries = tuple(
                (trade.entry_ts, trade.entry_z) for trade in base.trades
            )
            lookahead_ok, lookahead_detail = _lookahead_check(
                windows,
                panel.market.frames,
                engine=engine,
                costs=costs,
                cut_ts=last.entry_ts,
                expected=expected_entries,
            )
        else:
            lookahead_detail = "the engine produced no entry"
        checks.extend(
            (
                _check(
                    "The engine executes trades",
                    base.trades_count >= 10,
                    f"{base.trades_count} trades (minimum 10)",
                ),
                _check(
                    (
                        "The configured kill is met without firing"
                        if spec.kill_enabled
                        else "The control does not fire a disabled kill"
                    ),
                    (kill.passed if spec.kill_enabled else True)
                    and base.killed_ts is None,
                    (
                        f"kill={'active' if spec.kill_enabled else 'disabled'}; "
                        f"stopped={base.killed_ts}; "
                        + ("; ".join(kill.reasons) if kill.reasons else "all checks")
                    ),
                ),
                _check(
                    "The planted edge survives costs",
                    base.net_usd > 0 and gross_usd > base.costs_usd,
                    f"net={base.net_usd:,.2f} USD; gross={gross_usd:,.2f}; "
                    f"costs={base.costs_usd:,.2f}",
                ),
                _check(
                    "The edge survives slippage stress",
                    stress.net_usd > 0,
                    f"stress net={stress.net_usd:,.2f} USD",
                ),
                _check(
                    "Base Sharpe is positive",
                    math.isfinite(base_perf.sharpe) and base_perf.sharpe > 0,
                    f"Sharpe={base_perf.sharpe:.2f}",
                ),
                _check(
                    "Stress Sharpe is positive",
                    math.isfinite(stress_perf.sharpe) and stress_perf.sharpe > 0,
                    f"Sharpe={stress_perf.sharpe:.2f}",
                ),
                _check(
                    "Fills execute at their bar's open",
                    fills_ok,
                    fills_detail,
                ),
                _check(
                    "Future mutation changes no entry",
                    lookahead_ok,
                    lookahead_detail,
                ),
            )
        )

    return PositiveControlResult(
        spec=spec,
        checks=tuple(checks),
        windows=windows,
        selected_windows=selected,
        negative_selected_windows=negative_selected,
        planted_pair=pair,
        base=base,
        stress=stress,
        base_performance=base_perf,
        stress_performance=stress_perf,
        kill=kill,
        study=study,
        negative_trades=negative_result.trades_count,
        negative_net_usd=negative_result.net_usd,
        fills_ok=fills_ok,
        lookahead_ok=lookahead_ok,
        gross_usd=gross_usd,
    )


def _pair_payload(pair: PairResult | None) -> dict[str, Any] | None:
    if pair is None:
        return None
    return {
        "a": pair.a,
        "b": pair.b,
        "beta": pair.beta,
        "half_life_days": pair.half_life_days,
        "q": pair.q,
        "eg_p": pair.eg_p,
        "adf_p": pair.adf_p,
        "kpss_p": pair.kpss_p,
        "n": pair.n,
    }


def positive_control_payload(result: PositiveControlResult) -> dict[str, Any]:
    """JSON-ready evidence of the control. Never enters the trial inventory."""
    base = result.base
    stress = result.stress
    return {
        "version": 1,
        "kind": "positive_control",
        "passed": result.passed,
        "real_autopsy_interpretable": result.real_autopsy_interpretable,
        "synthetic": {
            "seed": result.spec.seed,
            "windows": result.spec.windows,
            "is_days": result.spec.is_days,
            "oos_days": result.spec.oos_days,
            "step_days": result.spec.step_days,
            "half_life_days": result.spec.half_life_days,
            "spread_sd": result.spec.spread_sd,
            "beta": result.spec.beta,
            "common_vol": result.spec.common_vol,
            "symbols": list(SYMBOLS),
            "market": result.spec.market,
            "planted_pair": list(PLANTED_PAIR),
        },
        "selection": {
            "windows": len(result.windows),
            "selected_windows": list(result.selected_windows),
            "negative_selected_windows": list(result.negative_selected_windows),
            "negative_trades": result.negative_trades,
            "negative_net_usd": result.negative_net_usd,
            "pair": _pair_payload(result.planted_pair),
        },
        "engine": {
            "net_usd": base.net_usd if base is not None else None,
            "gross_usd": result.gross_usd,
            "costs_usd": base.costs_usd if base is not None else None,
            "trades": base.trades_count if base is not None else None,
            "sharpe": result.base_sharpe,
            "max_drawdown_usd": base.max_drawdown_usd if base is not None else None,
            "stress_net_usd": stress.net_usd if stress is not None else None,
            "stress_sharpe": result.stress_sharpe,
            "killed": base.killed_ts is not None if base is not None else None,
            "kill_passed": result.kill.passed if result.kill is not None else None,
            "fills_ok": result.fills_ok,
            "lookahead_ok": result.lookahead_ok,
        },
        "study": (
            {
                "delay_net_usd": result.study.delay.net_usd,
                "delay_trades": result.study.delay.trades_count,
                "bootstrap_sharpe_low": result.study.bootstrap.sharpe_low,
                "bootstrap_sharpe_high": result.study.bootstrap.sharpe_high,
                "bootstrap_reps": result.study.bootstrap.reps,
                "verdict": result.study.verdict,
            }
            if result.study is not None
            else None
        ),
        "checks": [
            {"label": check.label, "passed": check.passed, "detail": check.detail}
            for check in result.checks
        ],
        "limits": [
            "Deterministic synthetic panel; not a market sample.",
            "Empty funding: the control uses the conservative model, not realized rates.",
            (
                f"Kill {'active' if result.spec.kill_enabled else 'disabled'} "
                f"with the same engine; synthetic plan {result.spec.windows}×"
                f"{result.spec.oos_days} (IS {result.spec.is_days} d)."
            ),
            "It does not read the lake, write the trial registry or send orders.",
        ],
        "error": result.error,
    }

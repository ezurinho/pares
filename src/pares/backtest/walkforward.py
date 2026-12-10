"""Walk-forward OOS engine for Pares (paper only).

The design contract is intentionally narrow and auditable:

* the screen runs only on the 180-day in-sample window;
* beta, mu and sigma are frozen there and applied unchanged to the OOS;
* a signal is evaluated at a bar close and filled at the next bar open;
* every operation has four taker fills, linear slippage and funding;
* the portfolio has a pair cap, a per-pair gross cap and an aggregate stop-risk
  budget, plus the configured drawdown kill;
* the null benchmark uses the same active horizon, costs and rules but random
  pairs and, in the integrated mode, random entry times and sides.

No execution path lives here. Money is integer micro-USD; prices and quantities
are floats because they are market data.
"""

from __future__ import annotations

import math
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Literal

import numpy as np
import pandas as pd

from pares.backtest.costs import CostModel, funding_events
from pares.config.loaders import AppConfig
from pares.config.models import SymbolSpec
from pares.domain.money import from_micro, to_micro
from pares.lake.reader import LakeReader
from pares.quality.checks import CheckResult, check_bars, check_funding, check_window_coverage
from pares.stats.screen import (
    DAY_MS,
    PairResult,
    ScreenParams,
    ScreenResult,
    daily_closes,
    screen_levels,
)
from pares.universe import InstrumentSnapshot, UniverseSelection, select_universe

HOUR_MS = 3_600_000
NULL_MODES = ("random_pairs", "random_all")


# ---------------------------------------------------------------------------
# Plans and preparation
# ---------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class WindowPlan:
    index: int
    is_start_ms: int
    is_end_ms: int
    oos_start_ms: int
    oos_end_ms: int

    @property
    def is_start(self) -> str:
        return _day(self.is_start_ms)

    @property
    def is_end(self) -> str:
        return _day(self.is_end_ms)

    @property
    def oos_start(self) -> str:
        return _day(self.oos_start_ms)

    @property
    def oos_end(self) -> str:
        return _day(self.oos_end_ms)


@dataclass(frozen=True, slots=True)
class WalkForwardPlan:
    start_ms: int
    windows: int
    is_days: int
    oos_days: int
    step_days: int

    def __post_init__(self) -> None:
        if self.windows < 1:
            raise ValueError("windows must be at least 1")
        if self.is_days < 30:
            raise ValueError("is_days must be at least 30")
        if self.oos_days < 1:
            raise ValueError("oos_days must be positive")
        if self.step_days < self.oos_days:
            raise ValueError("step_days must be >= oos_days; OOS windows cannot overlap")

    @property
    def oos_total_days(self) -> int:
        return self.windows * self.oos_days

    def window(self, index: int) -> WindowPlan:
        if not 0 <= index < self.windows:
            raise IndexError("window index out of range")
        is_start = self.start_ms + index * self.step_days * DAY_MS
        is_end = is_start + self.is_days * DAY_MS
        return WindowPlan(
            index=index,
            is_start_ms=is_start,
            is_end_ms=is_end,
            oos_start_ms=is_end,
            oos_end_ms=is_end + self.oos_days * DAY_MS,
        )

    def all(self) -> tuple[WindowPlan, ...]:
        return tuple(self.window(index) for index in range(self.windows))

    @property
    def data_start_ms(self) -> int:
        return self.window(0).is_start_ms

    @property
    def data_end_ms(self) -> int:
        return self.window(self.windows - 1).oos_end_ms


@dataclass(slots=True)
class WindowData:
    plan: WindowPlan
    universe: UniverseSelection | None
    screen: ScreenResult | None
    shortlist: tuple[PairResult, ...]
    candidates: tuple[PairResult, ...]
    adv: dict[str, float]
    error: str | None = None

    @property
    def symbols(self) -> tuple[str, ...]:
        if self.universe is None:
            return ()
        return self.universe.symbols

    @property
    def passed(self) -> int:
        return len(self.shortlist)


@dataclass(slots=True)
class MarketData:
    """Hourly perp closes loaded once and sliced per window."""

    frames: dict[str, pd.DataFrame]
    pair_cache: dict[tuple[str, str], pd.DataFrame] = field(default_factory=dict)
    quality: tuple[CheckResult, ...] = ()

    def pair_frame(self, a: str, b: str) -> pd.DataFrame:
        key = (a, b) if a <= b else (b, a)
        cached = self.pair_cache.get(key)
        if cached is not None:
            return _orient_pair_frame(cached, a=a, b=b)
        left = self.frames.get(key[0])
        right = self.frames.get(key[1])
        if left is None or right is None:
            empty = pd.DataFrame(
                columns=["open_ts", "open_a", "close_a", "open_b", "close_b"]
            )
            self.pair_cache[key] = empty
            return empty
        left_frame = left[["open_ts", "open", "close"]].rename(
            columns={"open": "open_a", "close": "close_a"}
        )
        right_frame = right[["open_ts", "open", "close"]].rename(
            columns={"open": "open_b", "close": "close_b"}
        )
        frame = left_frame.merge(right_frame, on="open_ts", how="inner").sort_values(
            "open_ts"
        )
        frame = frame.reset_index(drop=True)
        self.pair_cache[key] = frame
        return _orient_pair_frame(frame, a=a, b=b)


def _orient_pair_frame(frame: pd.DataFrame, *, a: str, b: str) -> pd.DataFrame:
    """Return columns labelled for the requested orientation, not the cache key."""
    if frame.empty or a <= b:
        return frame
    return frame.rename(
        columns={
            "open_a": "open_b",
            "close_a": "close_b",
            "open_b": "open_a",
            "close_b": "close_a",
        }
    )[["open_ts", "open_a", "close_a", "open_b", "close_b"]]


@dataclass(frozen=True, slots=True)
class SimPair:
    a: str
    b: str
    beta: float
    q: float
    half_life_is_days: float
    mu: float
    sigma: float
    frame: pd.DataFrame
    adv_a: float
    adv_b: float
    half_life_oos_days: float = float("nan")

    @property
    def key(self) -> tuple[str, str]:
        return (self.a, self.b)


@dataclass(frozen=True, slots=True)
class EngineParams:
    capital_usd: float
    entry_z: float
    exit_z: float
    stop_z: float
    time_stop_days: int
    max_pairs: int
    per_pair_gross_pct: float
    aggregate_stop_risk_usd: float
    stops_budget: int
    max_drawdown_usd: float
    min_net_cost_ratio: float
    min_closed_trades: int
    min_oos_days: int
    neutrality: str
    per_pair_drawdown_usd: float = 300.0
    kill_enabled: bool = True

    @classmethod
    def from_config(cls, cfg: AppConfig) -> "EngineParams":
        strategy = cfg.strategy
        if strategy.neutrality != "dollar":
            raise ValueError(
                "the first walk-forward implements dollar-neutral sizing; "
                "beta-neutral is a separate pre-registered run"
            )
        return cls(
            capital_usd=cfg.settings.capital_usd,
            entry_z=strategy.entry_z,
            exit_z=strategy.exit_z,
            stop_z=strategy.stop_z,
            time_stop_days=strategy.time_stop_days,
            max_pairs=strategy.risk.max_pairs,
            per_pair_gross_pct=strategy.risk.per_pair_gross_pct,
            aggregate_stop_risk_usd=strategy.risk.aggregate_stop_risk_usd,
            stops_budget=strategy.risk.stops_budget,
            max_drawdown_usd=strategy.kill.max_drawdown_usd,
            min_net_cost_ratio=strategy.kill.min_net_cost_ratio,
            min_closed_trades=strategy.kill.min_closed_trades,
            min_oos_days=strategy.kill.min_oos_days,
            neutrality=strategy.neutrality,
            per_pair_drawdown_usd=strategy.kill.per_pair_drawdown_usd,
        )

    @property
    def risk_per_trade_usd(self) -> float:
        return self.aggregate_stop_risk_usd / self.stops_budget

    @property
    def time_stop_ms(self) -> int:
        return self.time_stop_days * DAY_MS


@dataclass(slots=True)
class FundingTable:
    rates: dict[str, pd.DataFrame]
    quality: tuple[CheckResult, ...] = ()

    def frame(self, symbol: str) -> pd.DataFrame:
        return self.rates.get(symbol, pd.DataFrame())

    def covers(
        self, symbol: str, start_ms: int, end_ms: int, *, interval_h: int = 8
    ) -> bool:
        """True when every expected settlement in ``(start, end]`` is present.

        Checking only min/max timestamps would accept a frame with missing
        intermediate settlements and silently undercount realized funding. The
        grid is the same one used by the conservative fallback.
        """
        expected = funding_events(start_ms, end_ms, interval_h=interval_h)
        if not expected:
            return True
        frame = self.frame(symbol)
        if frame.empty:
            return False
        available = set(int(ts) for ts in frame["funding_ts"])
        return all(ts in available for ts in expected)


# ---------------------------------------------------------------------------
# Loading and freezing
# ---------------------------------------------------------------------------


def _day(ms: int) -> str:
    return datetime.fromtimestamp(ms / 1000, timezone.utc).strftime("%Y-%m-%d")


def load_market(
    reader: LakeReader,
    *,
    venue: str,
    market: str,
    symbols: Sequence[str],
    start_ms: int,
    end_ms: int,
) -> MarketData:
    """Load hourly bars once and run the admission gate before any screen."""
    frames: dict[str, pd.DataFrame] = {}
    quality: list[CheckResult] = []
    for symbol in symbols:
        name = f"{venue}/{market}/{symbol}/1h"
        raw = reader.read_bars(
            venue=venue,
            market=market,
            symbol=symbol,
            timeframe="1h",
            start_ms=start_ms,
            end_ms=end_ms,
        )
        if raw.empty:
            result = CheckResult(name=name, failures=["no bars in the requested window"])
            quality.append(result)
            continue
        missing_columns = [
            column for column in ("open_ts", "open", "high", "low", "close")
            if column not in raw.columns
        ]
        if missing_columns:
            quality.append(
                CheckResult(
                    name=name,
                    rows=len(raw),
                    failures=[f"missing columns: {', '.join(missing_columns)}"],
                )
            )
            continue
        bars = check_bars(raw, name=name, timeframe="1h")
        window = check_window_coverage(
            raw, name=name, start_ms=start_ms, end_ms=end_ms, timeframe="1h"
        )
        quality.extend((bars, window))
        frame = raw[["open_ts", "open", "close"]].copy()
        frame = frame[
            (frame["open_ts"] >= start_ms)
            & (frame["open_ts"] + HOUR_MS <= end_ms)
        ]
        frame = frame.sort_values("open_ts").drop_duplicates("open_ts")
        if len(frame) >= 2:
            frames[symbol] = frame.reset_index(drop=True)
    return MarketData(frames=frames, quality=tuple(quality))


def screen_params_from_config(
    cfg: AppConfig,
    *,
    is_days: int,
    min_obs: int | None = None,
    min_corr: float | None = None,
    fdr_q: float | None = None,
) -> ScreenParams:
    """Build the gate params from one source for screen, walk-forward and shadow."""
    selection = cfg.strategy.selection
    return ScreenParams(
        min_corr=selection.min_daily_corr if min_corr is None else min_corr,
        min_obs=min(150, is_days) if min_obs is None else min_obs,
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


def load_funding(
    reader: LakeReader, *, venue: str, symbols: Sequence[str]
) -> FundingTable:
    rates: dict[str, pd.DataFrame] = {}
    quality: list[CheckResult] = []
    for symbol in symbols:
        name = f"{venue}/{symbol}/funding"
        frame = reader.read_funding(venue=venue, symbol=symbol)
        if frame.empty:
            quality.append(
                CheckResult(name=name, failures=["no funding data"])
            )
            continue
        quality.append(check_funding(frame, name=name, interval_h=8))
        frame = frame[["funding_ts", "rate"]].copy()
        frame = frame.sort_values("funding_ts").drop_duplicates("funding_ts")
        rates[symbol] = frame.reset_index(drop=True)
    return FundingTable(rates=rates, quality=tuple(quality))


def regime_block_reason(levels: pd.DataFrame, selection) -> str | None:
    """Block a window when the BTC trend regime is outside the rule.

    The rule uses only daily closes from the in-sample window. It is a gate on
    new pairs, not a return forecast.
    """
    if not selection.regime_filter:
        return None
    symbol = selection.regime_symbol
    if symbol not in levels.columns:
        return f"regime: {symbol} is missing from the IS levels"
    closes = levels[symbol].dropna()
    need = selection.regime_trend_days + 1
    if len(closes) < need:
        return f"regime: {symbol} needs {need} daily closes, has {len(closes)}"
    latest = float(closes.iloc[-1])
    base = float(closes.iloc[-need])
    if latest <= 0 or base <= 0:
        return f"regime: {symbol} has a non-positive close"
    change = latest / base - 1.0
    limit = selection.regime_max_drawdown_pct
    if change < -limit:
        return (
            f"regime: {symbol} {selection.regime_trend_days}d return "
            f"{change:.2%} below -{limit:.2%}"
        )
    return None


def no_window_reached(windows) -> str | None:
    """Reason when every window stopped before the screen, else None.

    A run with no selection in any window has no trades and no marks. It must
    not write a report: a zero-trade page reads as "no edge" and claims a test
    that never ran.
    """
    if not windows:
        return None
    errors = [window for window in windows if getattr(window, "error", None)]
    if len(errors) != len(windows):
        return None
    return errors[0].error


def prepare_windows(
    reader: LakeReader,
    cfg: AppConfig,
    *,
    plan: WalkForwardPlan,
    params: ScreenParams,
    declared: Sequence[SymbolSpec],
    snapshot: InstrumentSnapshot,
    venue: str,
    market: str = "perp",
    progress: Callable[[int, int, WindowPlan], None] | None = None,
) -> list[WindowData]:
    """Run the unchanged screen once per IS window, with the per-window universe."""
    windows: list[WindowData] = []
    for index, window in enumerate(plan.all()):
        selection: UniverseSelection | None = None
        try:
            selection = select_universe(
                reader,
                declared,
                snapshot,
                as_of_ms=window.is_start_ms,
                filters=cfg.universe.universe_filters,
                venue=venue,
                market=market,
            )
        except ValueError as exc:
            windows.append(
                WindowData(
                    plan=window,
                    universe=None,
                    screen=None,
                    shortlist=(),
                    candidates=(),
                    adv={},
                    error=f"universe: {exc}",
                )
            )
            if progress is not None:
                progress(index + 1, plan.windows, window)
            continue

        symbols = list(selection.symbols)
        if len(symbols) < 2:
            windows.append(
                WindowData(
                    plan=window,
                    universe=selection,
                    screen=None,
                    shortlist=(),
                    candidates=(),
                    adv={},
                    error="universe leaves fewer than two symbols",
                )
            )
            if progress is not None:
                progress(index + 1, plan.windows, window)
            continue

        levels = daily_closes(
            reader,
            venue=venue,
            market=market,
            symbols=symbols,
            start_ms=window.is_start_ms,
            end_ms=window.is_end_ms,
        )
        if levels.empty:
            windows.append(
                WindowData(
                    plan=window,
                    universe=selection,
                    screen=None,
                    shortlist=(),
                    candidates=(),
                    adv={},
                    error="no daily closes in the IS window",
                )
            )
            if progress is not None:
                progress(index + 1, plan.windows, window)
            continue

        blocked = regime_block_reason(levels, cfg.strategy.selection)
        if blocked:
            windows.append(
                WindowData(
                    plan=window,
                    universe=selection,
                    screen=None,
                    shortlist=(),
                    candidates=(),
                    adv={},
                    error=blocked,
                )
            )
            if progress is not None:
                progress(index + 1, plan.windows, window)
            continue

        try:
            result = screen_levels(
                levels,
                params,
                universe=symbols,
                venue=venue,
                market=market,
                start_ms=window.is_start_ms,
                end_ms=window.is_end_ms,
                days=plan.is_days,
            )
        except ValueError as exc:
            windows.append(
                WindowData(
                    plan=window,
                    universe=selection,
                    screen=None,
                    shortlist=(),
                    candidates=(),
                    adv={},
                    error=f"screen: {exc}",
                )
            )
            if progress is not None:
                progress(index + 1, plan.windows, window)
            continue

        adv = {
            decision.symbol: decision.adv_usd
            for decision in selection.decisions
            if decision.adv_usd is not None
        }
        windows.append(
            WindowData(
                plan=window,
                universe=selection,
                screen=result,
                shortlist=result.shortlist,
                candidates=result.pairs,
                adv=adv,
            )
        )
        if progress is not None:
            progress(index + 1, plan.windows, window)
    return windows


def _ar1_half_life_days(values: np.ndarray) -> float:
    """Descriptive OOS half-life from an AR(1) on the hourly spread."""
    if len(values) < 24:
        return float("nan")
    x = values[:-1]
    y = values[1:]
    var = float(np.var(x))
    if not np.isfinite(var) or var <= 0:
        return float("nan")
    phi = float(np.cov(x, y, ddof=0)[0, 1] / var)
    if not np.isfinite(phi) or not 0.0 < phi < 1.0:
        return float("nan")
    return float(-math.log(2.0) / math.log(phi) * HOUR_MS / DAY_MS)


def build_sim_pair(
    pair: PairResult,
    *,
    window: WindowPlan,
    market: MarketData,
    adv: dict[str, float],
) -> SimPair | None:
    """Freeze beta/mu/sigma in the IS and return the OOS frame."""
    frame = market.pair_frame(pair.a, pair.b)
    if frame.empty:
        return None
    is_frame = frame[
        (frame["open_ts"] >= window.is_start_ms)
        & (frame["open_ts"] + HOUR_MS <= window.is_end_ms)
    ]
    oos_frame = frame[
        (frame["open_ts"] >= window.oos_start_ms)
        & (frame["open_ts"] + HOUR_MS <= window.oos_end_ms)
    ]
    if len(is_frame) < 24 or len(oos_frame) < 2:
        return None
    log_a = np.log(is_frame["close_a"].to_numpy(dtype=float))
    log_b = np.log(is_frame["close_b"].to_numpy(dtype=float))
    spread = log_a - pair.beta * log_b
    mu = float(np.mean(spread))
    sigma = float(np.std(spread, ddof=1))
    if not np.isfinite(mu) or not np.isfinite(sigma) or sigma <= 0:
        return None
    oos_spread = np.log(oos_frame["close_a"].to_numpy(dtype=float)) - pair.beta * np.log(
        oos_frame["close_b"].to_numpy(dtype=float)
    )
    return SimPair(
        a=pair.a,
        b=pair.b,
        beta=pair.beta,
        q=pair.q,
        half_life_is_days=pair.half_life_days,
        mu=mu,
        sigma=sigma,
        frame=oos_frame.reset_index(drop=True),
        adv_a=float(adv.get(pair.a, 0.0)),
        adv_b=float(adv.get(pair.b, 0.0)),
        half_life_oos_days=_ar1_half_life_days(oos_spread),
    )


def prepare_pairs(
    window: WindowData, market: MarketData, *, shortlist_only: bool = True
) -> tuple[SimPair, ...]:
    source = window.shortlist if shortlist_only else window.candidates
    pairs: list[SimPair] = []
    for pair in source:
        sim = build_sim_pair(pair, window=window.plan, market=market, adv=window.adv)
        if sim is not None:
            pairs.append(sim)
    return tuple(pairs)


# ---------------------------------------------------------------------------
# Simulation
# ---------------------------------------------------------------------------


@dataclass(slots=True)
class Leg:
    symbol: str
    side: int
    entry_price: float
    raw_entry_price: float
    qty: float
    notional_micro: int
    adv_usd: float


@dataclass(slots=True)
class Position:
    pair: SimPair
    legs: tuple[Leg, Leg]
    entry_ts: int
    entry_z: float
    notional_micro: int
    risk_usd: float
    entry_fees_micro: int
    entry_slippage_micro: int
    last_funding_ts: int
    funding_micro: int = 0
    funding_events: int = 0
    actual_funding_events: int = 0

    @property
    def key(self) -> tuple[str, str]:
        return self.pair.key

    def unrealized_micro(self, *, close_a: float, close_b: float) -> int:
        pnl = 0.0
        for leg, close in ((self.legs[0], close_a), (self.legs[1], close_b)):
            pnl += leg.side * (close - leg.entry_price) * leg.qty
        return to_micro(pnl)


@dataclass(frozen=True, slots=True)
class Trade:
    window: int
    a: str
    b: str
    spread_side: int
    entry_ts: int
    exit_ts: int
    entry_z: float
    exit_z: float
    reason: str
    notional_usd: float
    gross_micro: int
    fees_micro: int
    slippage_micro: int
    funding_micro: int
    net_micro: int
    holding_days: float
    half_life_is_days: float = float("nan")
    half_life_oos_days: float = float("nan")
    entry_open_a: float = float("nan")
    entry_open_b: float = float("nan")


@dataclass(frozen=True, slots=True)
class WindowResult:
    plan: WindowPlan
    symbols: int
    selected: int
    passed: int
    start_equity_micro: int
    end_equity_micro: int
    net_micro: int
    gross_micro: int
    fees_micro: int
    slippage_micro: int
    funding_micro: int
    funding_events: int
    actual_funding_events: int
    trades: int
    entries: int
    max_drawdown_micro: int
    error: str | None
    killed: bool
    trade_list: tuple[Trade, ...] = ()
    equity_curve: tuple[tuple[int, int], ...] = ()
    killed_ts: int | None = None
    entry_opportunities: int = 0

    @property
    def net_usd(self) -> float:
        return float(from_micro(self.net_micro))

    @property
    def costs_micro(self) -> int:
        # Funding is signed; a negative funding cash flow is a cost.
        return self.fees_micro + self.slippage_micro - self.funding_micro

    @property
    def costs_usd(self) -> float:
        return float(from_micro(self.costs_micro))

    @property
    def return_pct(self) -> float:
        if self.start_equity_micro <= 0:
            return 0.0
        return self.net_micro / self.start_equity_micro


@dataclass(frozen=True, slots=True)
class WalkForwardResult:
    windows: tuple[WindowResult, ...]
    trades: tuple[Trade, ...]
    equity_curve: tuple[tuple[int, int], ...]
    initial_micro: int
    final_micro: int
    peak_micro: int
    max_drawdown_micro: int
    killed_ts: int | None
    costs: CostModel
    mode: str

    @property
    def net_micro(self) -> int:
        return self.final_micro - self.initial_micro

    @property
    def net_usd(self) -> float:
        return float(from_micro(self.net_micro))

    @property
    def fees_micro(self) -> int:
        return sum(window.fees_micro for window in self.windows)

    @property
    def slippage_micro(self) -> int:
        return sum(window.slippage_micro for window in self.windows)

    @property
    def funding_micro(self) -> int:
        return sum(window.funding_micro for window in self.windows)

    @property
    def costs_micro(self) -> int:
        # Funding is signed; a negative funding cash flow is a cost.
        return self.fees_micro + self.slippage_micro - self.funding_micro

    @property
    def costs_usd(self) -> float:
        return float(from_micro(self.costs_micro))

    @property
    def trades_count(self) -> int:
        return len(self.trades)

    @property
    def max_drawdown_usd(self) -> float:
        return float(from_micro(self.max_drawdown_micro))

    @property
    def net_cost_ratio(self) -> float | None:
        if self.costs_micro == 0:
            return None
        return self.net_micro / self.costs_micro


@dataclass(slots=True)
class Pending:
    key: tuple[str, str]
    action: Literal["entry", "exit"]
    target_ts: int
    side: int
    z: float
    reason: str


def _entry_slippage_bps(
    costs: CostModel, *, notional_usd: float, adv_usd: float
) -> float:
    return costs.slippage_bps(notional_usd=notional_usd, adv_usd=adv_usd)


def _funding_for_interval(
    position: Position,
    *,
    start_ms: int,
    end_ms: int,
    costs: CostModel,
    funding: FundingTable,
    mode: str,
) -> tuple[int, int, int]:
    """Funding for one position over ``(start, end]``.

    Returns (cash_micro, events, actual_events). The conservative path charges
    both legs at the configured 8 h rate. The realized path uses the actual
    settlement rows only when the whole interval is covered; a partial history
    falls back to the conservative model instead of mixing assumptions.
    """
    total = 0
    events = 0
    actual = 0
    for leg in position.legs:
        frame = funding.frame(leg.symbol)
        if mode == "realized" and funding.covers(leg.symbol, start_ms, end_ms):
            if frame.empty:
                # No settlements in this interval; realized and conservative
                # both charge zero here.
                continue
            rows = frame[
                (frame["funding_ts"] > start_ms) & (frame["funding_ts"] <= end_ms)
            ]
            for rate in rows["rate"]:
                total += costs.funding_cost_micro(
                    notional_micro=leg.notional_micro,
                    side=leg.side,
                    rate=float(rate),
                    conservative=False,
                )
            events += len(rows)
            actual += len(rows)
        else:
            settlements = funding_events(start_ms, end_ms, interval_h=8)
            for _ in settlements:
                total += costs.funding_cost_micro(
                    notional_micro=leg.notional_micro,
                    side=leg.side,
                    rate=costs.funding_conservative_8h,
                    conservative=True,
                )
            events += len(settlements)
    return total, events, actual


def _close_position(
    position: Position,
    *,
    window_index: int,
    ts: int,
    reason: str,
    bar: pd.Series,
    costs: CostModel,
    realized_equity_micro: int,
    exit_z: float,
    at_open: bool,
) -> tuple[int, Trade]:
    """Close both legs at the bar close and return the new realized equity.

    Funding up to ``ts`` was already accrued by the caller. The trade reports
    gross PnL at raw closes, the slippage/fees/funding bill and the net result.
    """
    raw_pnl = 0.0
    fill_pnl = 0.0
    exit_fees = 0
    exit_slippage = 0
    price_a = float(bar["open_a"] if at_open else bar["close_a"])
    price_b = float(bar["open_b"] if at_open else bar["close_b"])
    for leg, close in ((position.legs[0], price_a), (position.legs[1], price_b)):
        bps = _entry_slippage_bps(
            costs,
            notional_usd=float(from_micro(leg.notional_micro)),
            adv_usd=leg.adv_usd,
        )
        fill = costs.fill_price(close, side=leg.side, bps=bps, closing=True)
        # Gross PnL is measured from the raw open; slippage is reported and
        # subtracted once below. Using the fill price here would double-count
        # entry slippage in the trade-level bill.
        raw_pnl += leg.side * (close - leg.raw_entry_price) * leg.qty
        fill_pnl += leg.side * (fill - leg.entry_price) * leg.qty
        exit_fees += costs.fee_micro(leg.notional_micro)
        exit_slippage += costs.slippage_micro(
            open_price=close, fill_price=fill, qty=leg.qty
        )
    realized_equity_micro += to_micro(fill_pnl) - exit_fees
    gross_micro = to_micro(raw_pnl)
    fees = position.entry_fees_micro + exit_fees
    slippage = position.entry_slippage_micro + exit_slippage
    # Funding is a signed cash flow: negative is a cost, positive a rebate.
    net = gross_micro - slippage - fees + position.funding_micro
    trade = Trade(
        window=window_index,
        a=position.pair.a,
        b=position.pair.b,
        spread_side=position.legs[0].side,
        entry_ts=position.entry_ts,
        exit_ts=ts,
        entry_z=position.entry_z,
        exit_z=exit_z,
        reason=reason,
        notional_usd=float(from_micro(position.notional_micro)),
        gross_micro=gross_micro,
        fees_micro=fees,
        slippage_micro=slippage,
        funding_micro=position.funding_micro,
        net_micro=net,
        holding_days=(ts - position.entry_ts) / DAY_MS,
        half_life_is_days=position.pair.half_life_is_days,
        half_life_oos_days=position.pair.half_life_oos_days,
        entry_open_a=position.legs[0].raw_entry_price,
        entry_open_b=position.legs[1].raw_entry_price,
    )
    return realized_equity_micro, trade


def _open_position(
    pair: SimPair,
    *,
    ts: int,
    side: int,
    z: float,
    bar: pd.Series,
    equity_micro: int,
    engine: EngineParams,
    costs: CostModel,
    open_risk_usd: float,
) -> tuple[Position, int] | None:
    equity_usd = float(from_micro(equity_micro))
    if equity_usd <= 0:
        return None
    stop_move = max(engine.stop_z - abs(z), 0.5) * pair.sigma
    if stop_move <= 0 or not np.isfinite(stop_move):
        return None
    risk_cap = engine.risk_per_trade_usd / stop_move
    size_usd = min(equity_usd * engine.per_pair_gross_pct, risk_cap)
    size_micro = to_micro(size_usd)
    if size_micro <= 0:
        return None
    risk_usd = size_usd * stop_move
    if open_risk_usd + risk_usd > engine.aggregate_stop_risk_usd:
        return None

    legs: list[Leg] = []
    entry_fees = 0
    entry_slippage = 0
    for symbol, leg_side, open_price, adv in (
        (pair.a, side, float(bar["open_a"]), pair.adv_a),
        (pair.b, -side, float(bar["open_b"]), pair.adv_b),
    ):
        bps = _entry_slippage_bps(costs, notional_usd=size_usd, adv_usd=adv)
        fill = costs.fill_price(open_price, side=leg_side, bps=bps, closing=False)
        if fill <= 0:
            return None
        qty = size_usd / fill
        legs.append(
            Leg(
                symbol=symbol,
                side=leg_side,
                entry_price=fill,
                raw_entry_price=open_price,
                qty=qty,
                notional_micro=size_micro,
                adv_usd=adv,
            )
        )
        entry_fees += costs.fee_micro(size_micro)
        entry_slippage += costs.slippage_micro(
            open_price=open_price, fill_price=fill, qty=qty
        )
    position = Position(
        pair=pair,
        legs=(legs[0], legs[1]),
        entry_ts=ts,
        entry_z=z,
        notional_micro=size_micro,
        risk_usd=risk_usd,
        entry_fees_micro=entry_fees,
        entry_slippage_micro=entry_slippage,
        last_funding_ts=ts,
    )
    return position, entry_fees


def simulate_window(
    window: WindowData,
    pairs: Sequence[SimPair],
    *,
    engine: EngineParams,
    costs: CostModel,
    funding: FundingTable,
    start_equity_micro: int,
    mode: str,
    rng: np.random.Generator,
    entry_prob: float = 0.0,
    funding_mode: str = "conservative",
    fill_delay: int = 1,
    high_water_micro: int | None = None,
    stop_ms: int | None = None,
) -> WindowResult:
    """Simulate one OOS window with next-open fills and portfolio controls."""
    def empty(error: str | None = None) -> WindowResult:
        return WindowResult(
            plan=window.plan,
            symbols=len(window.symbols),
            selected=len(window.symbols),
            passed=window.passed,
            start_equity_micro=start_equity_micro,
            end_equity_micro=start_equity_micro,
            net_micro=0,
            gross_micro=0,
            fees_micro=0,
            slippage_micro=0,
            funding_micro=0,
            funding_events=0,
            actual_funding_events=0,
            trades=0,
            entries=0,
            max_drawdown_micro=0,
            error=window.error if error is None else error,
            killed=False,
        )

    if not pairs:
        return empty()
    bars = {pair.key: pair.frame for pair in pairs}
    timeline = sorted({int(ts) for pair in pairs for ts in pair.frame["open_ts"]})
    if stop_ms is not None:
        timeline = [ts for ts in timeline if ts <= stop_ms]
    if len(timeline) < 2:
        return empty("fewer than two OOS bars")
    if fill_delay < 1:
        raise ValueError("fill_delay must be at least one bar")

    by_ts = {key: frame.set_index("open_ts", drop=False) for key, frame in bars.items()}
    pair_by_key = {pair.key: pair for pair in pairs}
    last_bar: dict[tuple[str, str], pd.Series] = {}
    positions: dict[tuple[str, str], Position] = {}
    pending: dict[tuple[str, str], Pending] = {}
    trades: list[Trade] = []
    curve: list[tuple[int, int]] = []
    realized = start_equity_micro
    last_equity = start_equity_micro
    # The kill is portfolio-level: a new window inherits the previous peak.
    peak = max(start_equity_micro, high_water_micro or start_equity_micro)
    max_dd = max(0, peak - start_equity_micro)
    entries = 0
    funding_events_total = 0
    actual_funding_events_total = 0
    fees_total = 0
    slippage_total = 0
    funding_total = 0
    entry_opportunities = 0
    killed = False
    killed_ts: int | None = None
    # Per-pair realized PnL and peak, in micro-USD. A pair that loses the
    # configured budget is blocked for the rest of the window; the portfolio
    # drawdown kill still runs above it.
    pair_realized: dict[tuple[str, str], int] = {}
    pair_peak: dict[tuple[str, str], int] = {}
    blocked_pairs: set[tuple[str, str]] = set()

    def bar_for(key: tuple[str, str], ts: int) -> pd.Series | None:
        """Exact bar, or the last known one when a pair has a gap."""
        frame = by_ts[key]
        if ts in frame.index:
            return frame.loc[ts]
        return last_bar.get(key)

    def mark(ts: int) -> int:
        unrealized = 0.0
        for key, position in positions.items():
            row = bar_for(key, ts)
            if row is None:
                continue
            unrealized += float(from_micro(
                position.unrealized_micro(
                    close_a=float(row["close_a"]),
                    close_b=float(row["close_b"]),
                )
            ))
        return realized + to_micro(unrealized)

    def accrue(ts: int) -> None:
        nonlocal realized, funding_total, funding_events_total, actual_funding_events_total
        for position in positions.values():
            cash, events, actual = _funding_for_interval(
                position,
                start_ms=position.last_funding_ts,
                end_ms=ts,
                costs=costs,
                funding=funding,
                mode=funding_mode,
            )
            position.funding_micro += cash
            position.funding_events += events
            position.actual_funding_events += actual
            position.last_funding_ts = ts
            realized += cash
            funding_total += cash
            funding_events_total += events
            actual_funding_events_total += actual

    def close(
        key: tuple[str, str],
        *,
        ts: int,
        reason: str,
        z: float,
        row: pd.Series,
        at_open: bool,
    ) -> None:
        nonlocal realized, fees_total, slippage_total
        position = positions.pop(key, None)
        if position is None:
            return
        entry_fees = position.entry_fees_micro
        entry_slippage = position.entry_slippage_micro
        realized, trade = _close_position(
            position,
            window_index=window.plan.index,
            ts=ts,
            reason=reason,
            bar=row,
            costs=costs,
            realized_equity_micro=realized,
            exit_z=z,
            at_open=at_open,
        )
        trades.append(trade)
        # Entry fees/slippage were counted when the position opened; only the
        # exit part is new here.
        fees_total += trade.fees_micro - entry_fees
        slippage_total += trade.slippage_micro - entry_slippage
        pair_realized[key] = pair_realized.get(key, 0) + trade.net_micro
        peak = max(pair_peak.get(key, 0), pair_realized[key])
        pair_peak[key] = peak
        if peak - pair_realized[key] >= to_micro(engine.per_pair_drawdown_usd):
            blocked_pairs.add(key)

    for index, ts in enumerate(timeline):
        for key, frame in by_ts.items():
            if ts in frame.index:
                last_bar[key] = frame.loc[ts]
        # Funding is accrued before any fill at this timestamp: the interval is
        # (last_accrual, ts], so a position opened now does not pay retroactively.
        accrue(ts)

        # 1. Execute orders queued at the previous close.
        due = sorted(
            (order for order in pending.values() if order.target_ts == ts),
            key=lambda order: (order.action != "exit", pair_by_key[order.key].q),
        )
        for order in due:
            pending.pop(order.key, None)
            if order.key not in by_ts or ts not in by_ts[order.key].index:
                continue
            row = by_ts[order.key].loc[ts]
            if order.action == "exit":
                close(
                    order.key,
                    ts=ts,
                    reason=order.reason,
                    z=order.z,
                    row=row,
                    at_open=True,
                )
            else:
                if (
                    order.key in blocked_pairs
                    or len(positions) >= engine.max_pairs
                    or order.key in positions
                ):
                    continue
                open_risk = sum(position.risk_usd for position in positions.values())
                opened = _open_position(
                    pair_by_key[order.key],
                    ts=ts,
                    side=order.side,
                    z=order.z,
                    bar=row,
                    equity_micro=last_equity,
                    engine=engine,
                    costs=costs,
                    open_risk_usd=open_risk,
                )
                if opened is None:
                    continue
                position, entry_fee = opened
                positions[order.key] = position
                realized -= entry_fee
                fees_total += entry_fee
                slippage_total += position.entry_slippage_micro
                entries += 1

        # 2. Mark at the close; the previous close is the only equity an entry
        # at the next open is allowed to see.
        equity = mark(ts)
        last_equity = equity
        peak = max(peak, equity)
        max_dd = max(max_dd, peak - equity)
        curve.append((ts, equity))

        if engine.kill_enabled and peak - equity >= to_micro(engine.max_drawdown_usd) and not killed:
            killed = True
            killed_ts = ts
            pending.clear()
            for key in list(positions):
                row = bar_for(key, ts)
                if row is None:
                    continue
                close(
                    key,
                    ts=ts,
                    reason="kill",
                    z=0.0,
                    row=row,
                    at_open=False,
                )
            equity = mark(ts)
            curve.append((ts, equity))
            break

        # 3. Last bar: a position cannot wait for a next open inside this OOS.
        if index == len(timeline) - 1:
            for key in list(positions):
                row = bar_for(key, ts)
                if row is None:
                    continue
                close(
                    key,
                    ts=ts,
                    reason="oos_end",
                    z=0.0,
                    row=row,
                    at_open=False,
                )
            equity = mark(ts)
            curve.append((ts, equity))
            break

        # 4. Signals are evaluated at the close and filled at the selected
        # future open (one bar by default).
        next_ts = timeline[min(index + fill_delay, len(timeline) - 1)]
        for key, pair in pair_by_key.items():
            if key in pending:
                continue
            frame = by_ts[key]
            if ts not in frame.index:
                continue
            row = frame.loc[ts]
            close_a = float(row["close_a"])
            close_b = float(row["close_b"])
            if close_a <= 0 or close_b <= 0:
                continue
            z = (math.log(close_a) - pair.beta * math.log(close_b) - pair.mu) / pair.sigma
            if not np.isfinite(z):
                continue
            if key in positions:
                position = positions[key]
                reason: str | None = None
                if abs(z) >= engine.stop_z:
                    reason = "stop"
                elif abs(z) <= engine.exit_z:
                    reason = "exit"
                elif ts - position.entry_ts >= engine.time_stop_ms:
                    reason = "time_stop"
                if reason is not None:
                    pending[key] = Pending(
                        key=key,
                        action="exit",
                        target_ts=next_ts,
                        side=0,
                        z=z,
                        reason=reason,
                    )
                continue
            entry_opportunities += 1
            if mode == "null_all":
                if rng.random() >= entry_prob:
                    continue
                side = 1 if rng.random() < 0.5 else -1
                pending[key] = Pending(
                    key=key,
                    action="entry",
                    target_ts=next_ts,
                    side=side,
                    z=z,
                    reason="null",
                )
            elif abs(z) >= engine.entry_z:
                # z > 0: spread rich, short A / long B; z < 0: the reverse.
                side = 1 if z < 0 else -1
                pending[key] = Pending(
                    key=key,
                    action="entry",
                    target_ts=next_ts,
                    side=side,
                    z=z,
                    reason="entry",
                )

    end_equity = mark(timeline[-1]) if not killed else realized
    net = end_equity - start_equity_micro
    gross = net + fees_total + slippage_total - funding_total
    return WindowResult(
        plan=window.plan,
        symbols=len(window.symbols),
        selected=len(window.symbols),
        passed=window.passed,
        start_equity_micro=start_equity_micro,
        end_equity_micro=end_equity,
        net_micro=net,
        gross_micro=gross,
        fees_micro=fees_total,
        slippage_micro=slippage_total,
        funding_micro=funding_total,
        funding_events=funding_events_total,
        actual_funding_events=actual_funding_events_total,
        trades=len(trades),
        entries=entries,
        max_drawdown_micro=max_dd,
        error=window.error,
        killed=killed,
        trade_list=tuple(trades),
        equity_curve=tuple(curve),
        killed_ts=killed_ts,
        entry_opportunities=entry_opportunities,
    )


# ---------------------------------------------------------------------------
# Walk-forward and null
# ---------------------------------------------------------------------------


def run_walkforward(
    windows: Sequence[WindowData],
    market: MarketData,
    *,
    engine: EngineParams,
    costs: CostModel,
    funding: FundingTable,
    mode: str = "strategy",
    seed: int = 7,
    entry_probs: dict[int, float] | None = None,
    funding_mode: str = "conservative",
    fill_delay: int = 1,
    stop_ms: int | None = None,
) -> WalkForwardResult:
    """Run all windows sequentially; the equity carries between OOS windows."""
    if mode not in ("strategy", *NULL_MODES):
        raise ValueError(f"unknown mode: {mode}")
    if mode == "null_all" and entry_probs is None:
        raise ValueError("null_all requires entry_probs computed from the real strategy")
    if funding_mode not in ("conservative", "realized"):
        raise ValueError(f"unknown funding mode: {funding_mode}")
    if fill_delay < 1:
        raise ValueError("fill_delay must be at least one bar")
    rng = np.random.default_rng(seed)
    initial = to_micro(engine.capital_usd)
    equity = initial
    peak = initial
    max_dd = 0
    killed_ts: int | None = None
    results: list[WindowResult] = []
    trades: list[Trade] = []
    curve: list[tuple[int, int]] = []
    for window in windows:
        if killed_ts is not None:
            results.append(
                WindowResult(
                    plan=window.plan,
                    symbols=len(window.symbols),
                    selected=len(window.symbols),
                    passed=window.passed,
                    start_equity_micro=equity,
                    end_equity_micro=equity,
                    net_micro=0,
                    gross_micro=0,
                    fees_micro=0,
                    slippage_micro=0,
                    funding_micro=0,
                    funding_events=0,
                    actual_funding_events=0,
                    trades=0,
                    entries=0,
                    max_drawdown_micro=0,
                    error=window.error,
                    killed=False,
                )
            )
            continue
        if mode == "strategy":
            pairs = prepare_pairs(window, market, shortlist_only=True)
        else:
            n = len(window.shortlist)
            candidates = window.candidates
            if n <= 0 or not candidates:
                pairs = ()
            else:
                indexes = rng.choice(len(candidates), size=min(n, len(candidates)), replace=False)
                chosen = tuple(candidates[int(i)] for i in indexes)
                pairs = tuple(
                    pair
                    for pair in (
                        build_sim_pair(
                            candidate,
                            window=window.plan,
                            market=market,
                            adv=window.adv,
                        )
                        for candidate in chosen
                    )
                    if pair is not None
                )
        entry_prob = 0.0 if entry_probs is None else entry_probs.get(window.plan.index, 0.0)
        result = simulate_window(
            window,
            pairs,
            engine=engine,
            costs=costs,
            funding=funding,
            start_equity_micro=equity,
            mode=mode,
            rng=rng,
            entry_prob=entry_prob,
            funding_mode=funding_mode,
            fill_delay=fill_delay,
            high_water_micro=peak,
            stop_ms=stop_ms,
        )
        results.append(result)
        equity = result.end_equity_micro
        if result.equity_curve:
            peak = max(peak, max(point_equity for _, point_equity in result.equity_curve))
        else:
            peak = max(peak, equity)
        max_dd = max(max_dd, result.max_drawdown_micro, peak - equity)
        if result.killed and killed_ts is None:
            killed_ts = result.killed_ts
        if (
            engine.kill_enabled
            and not result.killed
            and max_dd >= to_micro(engine.max_drawdown_usd)
            and killed_ts is None
        ):
            # No open position survives an OOS end, so stopping here is clean.
            killed_ts = result.plan.oos_end_ms
        trades.extend(result.trade_list)
        curve.extend(result.equity_curve)
    # Recompute the final drawdown from the mark-to-market path so the kill
    # check and the performance metric use exactly the same series.
    curve_peak = initial
    max_dd = 0
    for _, value in curve:
        curve_peak = max(curve_peak, value)
        max_dd = max(max_dd, curve_peak - value)
    peak = max(peak, curve_peak)
    return WalkForwardResult(
        windows=tuple(results),
        trades=tuple(trades),
        equity_curve=tuple(curve),
        initial_micro=initial,
        final_micro=equity,
        peak_micro=peak,
        max_drawdown_micro=max_dd,
        killed_ts=killed_ts,
        costs=costs,
        mode=mode,
    )

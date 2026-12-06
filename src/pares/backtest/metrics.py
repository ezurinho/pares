"""OOS performance metrics for the paper walk-forward.

All accounting inputs are the integer micro-USD results produced by the engine;
returns are floats because they are ratios. The bootstrap is a moving-block
bootstrap over daily equity returns: trades overlap in time and are not iid, so
resampling individual trades would understate the uncertainty.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime, timezone

import numpy as np
import pandas as pd

from pares.backtest.walkforward import Trade
from pares.domain.money import from_micro

TRADING_DAYS = 365


def _finite_median(values) -> float | None:
    finite = [float(value) for value in values if np.isfinite(value)]
    return float(np.median(finite)) if finite else None


def _utc(ts: int) -> pd.Timestamp:
    return pd.Timestamp(ts, unit="ms", tz="UTC")


def daily_equity(
    curve: Sequence[tuple[int, int]], *, initial_micro: int
) -> pd.Series:
    """Last equity mark of each UTC day, with a synthetic prior-day start.

    The first day of a window would otherwise be missing; seeding the series
    with the capital before the first mark makes the first daily return include
    that day's PnL instead of silently dropping it.
    """
    if not curve:
        return pd.Series(dtype=float)
    points = [(int(curve[0][0]) - 86_400_000, int(initial_micro)), *curve]
    frame = pd.DataFrame(points, columns=["ts", "equity"]).drop_duplicates(
        "ts", keep="last"
    )
    frame["day"] = pd.to_datetime(frame["ts"], unit="ms", utc=True).dt.floor("D")
    daily = frame.groupby("day", sort=True)["equity"].last()
    return daily.astype(float) / 1_000_000.0


def daily_returns(
    curve: Sequence[tuple[int, int]], *, initial_micro: int
) -> pd.Series:
    equity = daily_equity(curve, initial_micro=initial_micro)
    if len(equity) < 2:
        return pd.Series(dtype=float)
    returns = equity.pct_change().dropna()
    return returns[np.isfinite(returns)]


def annualized_sharpe(returns: pd.Series | np.ndarray) -> float:
    values = np.asarray(returns, dtype=float)
    if values.size < 2:
        return float("nan")
    std = float(np.std(values, ddof=1))
    if std <= 0 or not np.isfinite(std):
        return float("nan")
    return float(np.mean(values) / std * np.sqrt(TRADING_DAYS))


def annualized_sortino(returns: pd.Series | np.ndarray) -> float:
    values = np.asarray(returns, dtype=float)
    if values.size < 2:
        return float("nan")
    downside = np.minimum(values, 0.0)
    dd = float(np.sqrt(np.mean(downside**2)))
    if dd <= 0 or not np.isfinite(dd):
        return float("nan")
    return float(np.mean(values) / dd * np.sqrt(TRADING_DAYS))


def max_drawdown(curve: Sequence[tuple[int, int]], *, initial_micro: int) -> float:
    """Maximum mark-to-market drawdown as a positive fraction of peak equity."""
    if not curve:
        return 0.0
    peak = float(initial_micro)
    worst = 0.0
    for _, equity in curve:
        value = float(equity)
        peak = max(peak, value)
        if peak > 0:
            worst = max(worst, (peak - value) / peak)
    return float(worst)


@dataclass(frozen=True, slots=True)
class TradeStats:
    count: int
    hit_rate: float | None
    avg_holding_days: float | None
    avg_net_usd: float | None
    gross_usd: float
    fees_usd: float
    slippage_usd: float
    funding_usd: float
    net_usd: float
    turnover_x: float | None
    median_half_life_is_days: float | None
    median_half_life_oos_days: float | None


def trade_stats(trades: Sequence[Trade], *, initial_micro: int, years: float) -> TradeStats:
    count = len(trades)
    if count == 0:
        return TradeStats(
            count=0,
            hit_rate=None,
            avg_holding_days=None,
            avg_net_usd=None,
            gross_usd=0.0,
            fees_usd=0.0,
            slippage_usd=0.0,
            funding_usd=0.0,
            net_usd=0.0,
            turnover_x=None,
            median_half_life_is_days=None,
            median_half_life_oos_days=None,
        )
    nets = np.array([trade.net_micro for trade in trades], dtype=float)
    # ``Trade.notional_usd`` is the size of one leg. Turnover is defined on one
    # leg to match the sizing unit; both legs traded double this number.
    notional = sum(float(trade.notional_usd) for trade in trades)
    initial_usd = float(from_micro(initial_micro))
    turnover = notional / initial_usd / years if years > 0 and initial_usd > 0 else None
    return TradeStats(
        count=count,
        hit_rate=float(np.mean(nets > 0)),
        avg_holding_days=float(np.mean([trade.holding_days for trade in trades])),
        avg_net_usd=float(from_micro(int(round(float(np.mean(nets)))))),
        gross_usd=float(from_micro(sum(trade.gross_micro for trade in trades))),
        fees_usd=float(from_micro(sum(trade.fees_micro for trade in trades))),
        slippage_usd=float(from_micro(sum(trade.slippage_micro for trade in trades))),
        funding_usd=float(from_micro(sum(trade.funding_micro for trade in trades))),
        net_usd=float(from_micro(int(nets.sum()))),
        turnover_x=turnover,
        median_half_life_is_days=_finite_median(
            trade.half_life_is_days for trade in trades
        ),
        median_half_life_oos_days=_finite_median(
            trade.half_life_oos_days for trade in trades
        ),
    )


@dataclass(frozen=True, slots=True)
class BootstrapResult:
    reps: int
    block_days: int
    sharpe_low: float
    sharpe_median: float
    sharpe_high: float
    return_low: float
    return_median: float
    return_high: float


def block_bootstrap(
    returns: pd.Series,
    *,
    reps: int = 1_000,
    block_days: int = 10,
    seed: int = 7,
) -> BootstrapResult:
    """Moving-block bootstrap of daily returns; percentile CI at 5–95 %."""
    values = np.asarray(returns, dtype=float)
    values = values[np.isfinite(values)]
    if reps <= 0:
        raise ValueError("reps must be positive")
    if block_days <= 0:
        raise ValueError("block_days must be positive")
    if values.size < block_days:
        return BootstrapResult(
            reps=0,
            block_days=block_days,
            sharpe_low=float("nan"),
            sharpe_median=float("nan"),
            sharpe_high=float("nan"),
            return_low=float("nan"),
            return_median=float("nan"),
            return_high=float("nan"),
        )
    rng = np.random.default_rng(seed)
    n = values.size
    blocks = int(np.ceil(n / block_days))
    sharpe = np.empty(reps, dtype=float)
    total = np.empty(reps, dtype=float)
    for rep in range(reps):
        starts = rng.integers(0, n - block_days + 1, size=blocks)
        sample = np.concatenate(
            [values[start : start + block_days] for start in starts]
        )[:n]
        sharpe[rep] = annualized_sharpe(sample)
        total[rep] = float(np.prod(1.0 + sample) - 1.0)
    sharpe = sharpe[np.isfinite(sharpe)]
    if sharpe.size == 0:
        return BootstrapResult(
            reps=0,
            block_days=block_days,
            sharpe_low=float("nan"),
            sharpe_median=float("nan"),
            sharpe_high=float("nan"),
            return_low=float("nan"),
            return_median=float("nan"),
            return_high=float("nan"),
        )
    return BootstrapResult(
        reps=int(sharpe.size),
        block_days=block_days,
        sharpe_low=float(np.percentile(sharpe, 5)),
        sharpe_median=float(np.percentile(sharpe, 50)),
        sharpe_high=float(np.percentile(sharpe, 95)),
        return_low=float(np.percentile(total, 5)),
        return_median=float(np.percentile(total, 50)),
        return_high=float(np.percentile(total, 95)),
    )


@dataclass(frozen=True, slots=True)
class Performance:
    total_return: float
    annualized_return: float
    sharpe: float
    sortino: float
    max_drawdown: float
    calmar: float
    years: float
    trades: TradeStats
    net_cost_ratio: float | None


def performance(
    *,
    curve: Sequence[tuple[int, int]],
    trades: Sequence[Trade],
    initial_micro: int,
    final_micro: int,
) -> Performance:
    returns = daily_returns(curve, initial_micro=initial_micro)
    if curve:
        first = _utc(curve[0][0])
        last = _utc(curve[-1][0])
        years = max((last - first).total_seconds() / (365.0 * 86_400.0), 1.0 / 365.0)
    else:
        years = 0.0
    total_return = final_micro / initial_micro - 1.0 if initial_micro > 0 else 0.0
    annualized = (
        (1.0 + total_return) ** (1.0 / years) - 1.0 if years > 0 and total_return > -1 else float("nan")
    )
    drawdown = max_drawdown(curve, initial_micro=initial_micro)
    net = final_micro - initial_micro
    # Funding is a signed cash flow; a negative value is a cost.
    costs = sum(
        trade.fees_micro + trade.slippage_micro - trade.funding_micro for trade in trades
    )
    return Performance(
        total_return=float(total_return),
        annualized_return=float(annualized),
        sharpe=annualized_sharpe(returns),
        sortino=annualized_sortino(returns),
        max_drawdown=drawdown,
        calmar=float(annualized / drawdown) if drawdown > 0 and np.isfinite(annualized) else float("nan"),
        years=years,
        trades=trade_stats(trades, initial_micro=initial_micro, years=years),
        net_cost_ratio=float(net / costs) if costs > 0 else None,
    )


def funding_coverage(
    *,
    events: int,
    actual_events: int,
    funding_micro: int,
    net_micro: int,
    assumed_rate: float,
) -> tuple[float, float]:
    """Return (actual/assumed event coverage, conservative break-even 8h rate).

    The break-even rate is the per-leg adverse 8h rate that would take net PnL
    to zero if every settlement had been charged at it. A negative value means
    the strategy is already losing before funding and needs a rebate to break
    even. ``assumed_rate`` is the rate the conservative funding was charged at:
    dividing the charge by it recovers the notional, and a hard-coded 1 bp made
    the reported break-even wrong for every other configured rate.
    """
    coverage = actual_events / events if events > 0 else 0.0
    before_funding = net_micro - funding_micro
    if funding_micro < 0 and before_funding != 0 and assumed_rate > 0:
        per_unit = -funding_micro
        break_even = assumed_rate * before_funding / per_unit
    else:
        break_even = float("nan")
    return float(coverage), float(break_even)


def utc_day(ts: int) -> str:
    return datetime.fromtimestamp(ts / 1000, timezone.utc).strftime("%Y-%m-%d")

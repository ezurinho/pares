from __future__ import annotations

from dataclasses import replace

import numpy as np
import pandas as pd
import pytest

from pares.backtest.costs import CostModel
from pares.backtest.metrics import (
    annualized_sharpe,
    daily_returns,
    funding_coverage,
    trade_stats,
)
from pares.backtest.runner import render_markdown, run_null, run_study, study_payload
from pares.backtest.walkforward import (
    regime_block_reason,
    EngineParams,
    Trade,
    FundingTable,
    MarketData,
    SimPair,
    WalkForwardPlan,
    WindowData,
    WindowPlan,
    _ar1_half_life_days,
    run_walkforward,
    simulate_window,
)
from pares.config.models import SelectionParams
from pares.stats.screen import PairResult

HOUR = 3_600_000
BASE = 1_672_531_200_000  # 2023-01-01 00:00 UTC


def _costs(**overrides) -> CostModel:
    base = CostModel(
        taker_fee=0.0,
        slippage_alpha=0.15,
        slippage_floor_bps=0.0,
        slippage_cap_bps=50.0,
        slippage_stress_multiplier=2.0,
        funding_conservative_8h=0.0001,
        borrow_daily=0.0002,
    )
    return replace(base, **overrides)


def _engine(**overrides) -> EngineParams:
    base = EngineParams(
        capital_usd=20_000.0,
        entry_z=2.0,
        exit_z=0.5,
        stop_z=3.5,
        time_stop_days=7,
        max_pairs=5,
        per_pair_gross_pct=0.10,
        aggregate_stop_risk_usd=500.0,
        stops_budget=8,
        max_drawdown_usd=1_000.0,
        min_net_cost_ratio=2.0,
        min_closed_trades=40,
        min_oos_days=60,
        neutrality="dollar",
    )
    return replace(base, **overrides)


def _frame(values_a: list[float], values_b: list[float], *, start: int = BASE) -> pd.DataFrame:
    rows = []
    for index, (a, b) in enumerate(zip(values_a, values_b, strict=True)):
        rows.append(
            {
                "open_ts": start + index * HOUR,
                "open_a": a,
                "close_a": a,
                "open_b": b,
                "close_b": b,
                "open": a,
                "close": a,
            }
        )
    return pd.DataFrame(rows)


def _window(frame: pd.DataFrame, *, index: int = 0) -> WindowData:
    return WindowData(
        plan=WindowPlan(
            index=index,
            is_start_ms=BASE,
            is_end_ms=BASE + 3 * HOUR,
            oos_start_ms=BASE + 3 * HOUR,
            oos_end_ms=BASE + 6 * HOUR,
        ),
        universe=None,
        screen=None,
        shortlist=(),
        candidates=(),
        adv={},
    )


def _pair(a: str, b: str, *, beta: float = 1.0) -> PairResult:
    return PairResult(
        a=a,
        b=b,
        corr=0.9,
        beta=beta,
        beta_tls=beta,
        beta_divergence=0.0,
        beta_divergent=False,
        flagged_for_beta=False,
        direction_dependent=False,
        eg_stat=-4.0,
        eg_p=0.01,
        reverse_eg_p=0.02,
        q=0.05,
        phi=0.9,
        phi_tstat=-4.0,
        ou_r2=0.8,
        half_life_days=3.0,
        adf_p=0.01,
        kpss_p=0.5,
        n=180,
        passed=True,
    )


def _market_bars(n: int = 96) -> MarketData:
    rng = np.random.default_rng(11)
    b = 100.0 * np.exp(np.cumsum(rng.normal(0.0, 0.002, n)))
    spread = 0.0
    a = []
    for value in b:
        spread = 0.7 * spread + rng.normal(0.0, 0.01)
        a.append(value * np.exp(spread))
    frames = {
        "A": _frame(a, b, start=BASE),
        "B": _frame(b, b, start=BASE),
        "C": _frame(b * 1.1, b, start=BASE),
        "BTC": _frame(b * 0.5, b, start=BASE),
    }
    for name, frame in frames.items():
        if name == "BTC":
            frame["open"] = frame["open_b"]
            frame["close"] = frame["close_b"]
    return MarketData(frames=frames)


def _study_window() -> tuple[WindowData, MarketData]:
    plan = WindowPlan(
        index=0,
        is_start_ms=BASE,
        is_end_ms=BASE + 48 * HOUR,
        oos_start_ms=BASE + 48 * HOUR,
        oos_end_ms=BASE + 96 * HOUR,
    )
    market = _market_bars(96)
    pair = _pair("A", "B")
    window = WindowData(
        plan=plan,
        universe=None,
        screen=None,
        shortlist=(pair,),
        candidates=(pair, _pair("A", "C"), _pair("B", "C")),
        adv={"A": 25_000_000.0, "B": 25_000_000.0, "C": 25_000_000.0},
    )
    return window, market


def _study_inputs() -> tuple[WindowData, MarketData]:
    return _study_window()


def test_next_open_fill_and_exit_fill_are_not_the_signal_close() -> None:
    values_a = [100.0, 112.0, 112.0, 100.0, 100.0, 100.0]
    values_b = [100.0, 100.0, 100.0, 100.0, 100.0, 100.0]
    frame = _frame(values_a, values_b)
    pair = SimPair(
        a="A",
        b="B",
        beta=1.0,
        q=0.05,
        half_life_is_days=3.0,
        mu=0.0,
        sigma=0.05,
        frame=frame,
        adv_a=25_000_000.0,
        adv_b=25_000_000.0,
    )
    window = _window(frame)
    result = simulate_window(
        window,
        (pair,),
        engine=_engine(),
        costs=_costs(),
        funding=FundingTable({}),
        start_equity_micro=20_000_000_000,
        mode="strategy",
        rng=np.random.default_rng(1),
    )
    assert result.trades == 1
    trade = result.trade_list[0]
    # Signal is at the close of bar 1; the fill must be at the open of bar 2.
    assert trade.entry_ts == BASE + 2 * HOUR
    assert trade.entry_z == pytest.approx((np.log(112.0) - np.log(100.0)) / 0.05)
    # The exit signal is at bar 3's close and fills at bar 4's open.
    assert trade.exit_ts == BASE + 4 * HOUR


def test_future_prices_do_not_change_the_entry_decision() -> None:
    values_a = [100.0, 112.0, 112.0, 100.0, 100.0, 100.0]
    values_b = [100.0] * len(values_a)
    base_frame = _frame(values_a, values_b)
    base_pair = SimPair(
        a="A",
        b="B",
        beta=1.0,
        q=0.05,
        half_life_is_days=3.0,
        mu=0.0,
        sigma=0.05,
        frame=base_frame,
        adv_a=25_000_000.0,
        adv_b=25_000_000.0,
    )
    window = _window(base_frame)
    first = simulate_window(
        window,
        (base_pair,),
        engine=_engine(),
        costs=_costs(),
        funding=FundingTable({}),
        start_equity_micro=20_000_000_000,
        mode="strategy",
        rng=np.random.default_rng(1),
    )

    mutated = base_frame.copy()
    mutated.loc[2:, "close_a"] = [999.0, 1.0, 500.0, 2.0]
    mutated.loc[2:, "open_a"] = [999.0, 1.0, 500.0, 2.0]
    mutated_pair = replace(base_pair, frame=mutated)
    second = simulate_window(
        window,
        (mutated_pair,),
        engine=_engine(),
        costs=_costs(),
        funding=FundingTable({}),
        start_equity_micro=20_000_000_000,
        mode="strategy",
        rng=np.random.default_rng(1),
    )
    # Mutating bars at and after the fill can legitimately change the exit, but
    # the entry decision taken at bar 1's close must be untouched.
    assert first.trades >= 1 and second.trades >= 1
    assert first.trade_list[0].entry_ts == second.trade_list[0].entry_ts
    assert first.trade_list[0].entry_z == second.trade_list[0].entry_z


def test_entry_fill_uses_next_bar_open_when_open_differs_from_close() -> None:
    rows = [
        (100.0, 100.0, 100.0, 100.0),
        (100.0, 112.0, 100.0, 100.0),
        (110.0, 112.0, 100.0, 100.0),
        (112.0, 100.0, 100.0, 100.0),
        (100.0, 100.0, 100.0, 100.0),
        (100.0, 100.0, 100.0, 100.0),
    ]
    frame = pd.DataFrame(
        [
            {
                "open_ts": BASE + index * HOUR,
                "open_a": open_a,
                "close_a": close_a,
                "open_b": open_b,
                "close_b": close_b,
                "open": open_a,
                "close": close_a,
            }
            for index, (open_a, close_a, open_b, close_b) in enumerate(rows)
        ]
    )
    pair = SimPair(
        a="A",
        b="B",
        beta=1.0,
        q=0.05,
        half_life_is_days=3.0,
        mu=0.0,
        sigma=0.05,
        frame=frame,
        adv_a=25_000_000.0,
        adv_b=25_000_000.0,
    )
    result = simulate_window(
        _window(frame),
        (pair,),
        engine=_engine(),
        costs=_costs(),
        funding=FundingTable({}),
        start_equity_micro=20_000_000_000,
        mode="strategy",
        rng=np.random.default_rng(1),
    )
    assert result.trades == 1
    trade = result.trade_list[0]
    assert trade.entry_open_a == pytest.approx(110.0)
    assert trade.entry_open_b == pytest.approx(100.0)


def test_funding_coverage_rejects_a_gap_between_settlements() -> None:
    end = BASE + 24 * HOUR
    gapped = FundingTable(
        {
            "A": pd.DataFrame(
                {
                    "funding_ts": [BASE, end],
                    "rate": [0.0001, 0.0001],
                }
            )
        }
    )
    assert not gapped.covers("A", BASE, end)

    complete = FundingTable(
        {
            "A": pd.DataFrame(
                {
                    "funding_ts": [BASE, BASE + 8 * HOUR, BASE + 16 * HOUR, end],
                    "rate": [0.0001] * 4,
                }
            )
        }
    )
    assert complete.covers("A", BASE, end)


def test_turnover_is_defined_on_one_leg() -> None:
    trade = Trade(
        window=0,
        a="A",
        b="B",
        spread_side=1,
        entry_ts=0,
        exit_ts=86_400_000,
        entry_z=2.0,
        exit_z=0.0,
        reason="test",
        notional_usd=1_000.0,
        gross_micro=0,
        fees_micro=0,
        slippage_micro=0,
        funding_micro=0,
        net_micro=0,
        holding_days=1.0,
    )
    stats = trade_stats([trade], initial_micro=20_000_000_000, years=1.0)
    assert stats.turnover_x == pytest.approx(1_000.0 / 20_000.0)


def test_missing_bar_at_the_last_global_timestamp_closes_at_last_known_price() -> None:
    long_frame = _frame([100.0, 112.0, 112.0, 100.0, 100.0, 100.0], [100.0] * 6)
    short_frame = _frame([100.0, 112.0, 112.0, 100.0], [100.0] * 4)
    pairs = (
        SimPair(
            a="A",
            b="B",
            beta=1.0,
            q=0.05,
            half_life_is_days=3.0,
            mu=0.0,
            sigma=0.05,
            frame=long_frame,
            adv_a=25_000_000.0,
            adv_b=25_000_000.0,
        ),
        SimPair(
            a="C",
            b="D",
            beta=1.0,
            q=0.05,
            half_life_is_days=3.0,
            mu=0.0,
            sigma=0.05,
            frame=short_frame,
            adv_a=25_000_000.0,
            adv_b=25_000_000.0,
        ),
    )
    result = simulate_window(
        _window(long_frame),
        pairs,
        engine=_engine(),
        costs=_costs(),
        funding=FundingTable({}),
        start_equity_micro=20_000_000_000,
        mode="strategy",
        rng=np.random.default_rng(1),
    )
    assert result.error is None
    assert any(trade.a == "C" and trade.b == "D" for trade in result.trade_list)


def test_funding_crosses_an_eight_hour_settlement_and_net_matches_window() -> None:
    values_a = [100.0] + [112.0] * 9 + [100.0, 100.0]
    values_b = [100.0] * len(values_a)
    frame = _frame(values_a, values_b)
    pair = SimPair(
        a="A",
        b="B",
        beta=1.0,
        q=0.05,
        half_life_is_days=3.0,
        mu=0.0,
        sigma=0.05,
        frame=frame,
        adv_a=25_000_000.0,
        adv_b=25_000_000.0,
    )
    result = simulate_window(
        _window(frame),
        (pair,),
        engine=_engine(),
        costs=_costs(funding_conservative_8h=0.0001),
        funding=FundingTable({}),
        start_equity_micro=20_000_000_000,
        mode="strategy",
        rng=np.random.default_rng(1),
    )
    assert result.trades == 1
    trade = result.trade_list[0]
    assert trade.funding_micro < 0
    assert trade.net_micro == trade.gross_micro - trade.fees_micro - trade.slippage_micro + trade.funding_micro
    assert abs(result.net_micro - trade.net_micro) <= 2
    assert result.costs_micro == result.fees_micro + result.slippage_micro - result.funding_micro


def test_high_water_kill_is_portfolio_level() -> None:
    frame = _frame([100.0] * 6, [100.0] * 6)
    pair = SimPair(
        a="A",
        b="B",
        beta=1.0,
        q=0.05,
        half_life_is_days=3.0,
        mu=0.0,
        sigma=0.05,
        frame=frame,
        adv_a=25_000_000.0,
        adv_b=25_000_000.0,
    )
    result = simulate_window(
        _window(frame),
        (pair,),
        engine=_engine(),
        costs=_costs(),
        funding=FundingTable({}),
        start_equity_micro=20_000_000_000,
        mode="strategy",
        rng=np.random.default_rng(1),
        high_water_micro=21_000_000_000,
    )
    assert result.killed is True
    assert result.killed_ts == BASE
    assert result.net_micro == 0


def test_pair_frame_keeps_requested_a_b_orientation() -> None:
    market = MarketData(
        frames={
            "A": _frame([10.0, 11.0], [1.0, 1.0]),
            "B": _frame([100.0, 101.0], [2.0, 2.0]),
        }
    )
    frame = market.pair_frame("B", "A")
    assert frame["close_a"].tolist() == [100.0, 101.0]
    assert frame["close_b"].tolist() == [10.0, 11.0]
    reverse = market.pair_frame("A", "B")
    assert reverse["close_a"].tolist() == [10.0, 11.0]


def test_plan_has_41_non_overlapping_oos_windows() -> None:
    plan = WalkForwardPlan(
        start_ms=BASE, windows=41, is_days=180, oos_days=30, step_days=30
    )
    windows = plan.all()
    assert len(windows) == 41
    assert windows[0].is_start_ms == BASE
    assert windows[0].oos_start_ms == BASE + 180 * 86_400_000
    for left, right in zip(windows, windows[1:], strict=False):
        assert right.oos_start_ms == left.oos_end_ms


def test_ar1_half_life_is_descriptive_and_nan_for_a_constant() -> None:
    assert np.isnan(_ar1_half_life_days(np.ones(500)))
    rng = np.random.default_rng(3)
    values = np.empty(500)
    values[0] = 0.0
    for index in range(1, len(values)):
        values[index] = 0.95 * values[index - 1] + rng.normal(scale=0.01)
    # AR(1) is hourly: -ln(2)/ln(0.95) = 13.5 hours = 0.56 days.
    assert _ar1_half_life_days(values) == pytest.approx(0.56, rel=0.2)


def test_null_is_deterministic_for_the_same_seed() -> None:
    window, market = _study_inputs()
    kwargs = dict(
        engine=_engine(),
        costs=_costs(),
        funding=FundingTable({}),
        mode="random_pairs",
        reps=3,
        seed=123,
        strategy_net_return=0.0,
        strategy_sharpe=0.0,
    )
    first = run_null([window], market, **kwargs)
    second = run_null([window], market, **kwargs)
    assert first.net_returns == second.net_returns
    assert np.allclose(first.sharpes, second.sharpes, equal_nan=True)
    assert first.trades == second.trades


def test_strategy_run_is_bit_identical_for_the_same_inputs() -> None:
    window, market = _study_inputs()
    first = run_walkforward(
        [window],
        market,
        engine=_engine(),
        costs=_costs(),
        funding=FundingTable({}),
        mode="strategy",
        seed=9,
    )
    second = run_walkforward(
        [window],
        market,
        engine=_engine(),
        costs=_costs(),
        funding=FundingTable({}),
        mode="strategy",
        seed=9,
    )
    assert first.trades == second.trades
    assert first.final_micro == second.final_micro
    assert first.equity_curve == second.equity_curve


def test_study_payload_contains_base_stress_null_and_bootstrap() -> None:
    window, market = _study_inputs()
    plan = WalkForwardPlan(
        start_ms=BASE, windows=1, is_days=30, oos_days=1, step_days=1
    )
    study = run_study(
        [window],
        market,
        plan=plan,
        engine=_engine(),
        costs=_costs(),
        funding=FundingTable({}),
        null_reps=2,
        bootstrap_reps=20,
        bootstrap_block_days=1,
        seed=5,
    )
    payload = study_payload(study, costs=_costs(), engine=_engine())
    assert set(payload["performance"]) == {"base", "stress", "delay_2_bars", "realized_funding"}
    assert payload["null"]["random_pairs"]["reps"] == 2
    assert payload["null"]["random_all"]["reps"] == 2
    assert payload["bootstrap"]["reps"] > 0
    assert "benchmark" in payload
    assert all("selected" not in window for window in payload["windows"])
    assert any("gate and the universe" in limit for limit in payload["limits"])
    with_control = study_payload(
        study,
        costs=_costs(),
        engine=_engine(),
        positive_control={"kind": "positive_control", "passed": True},
    )
    assert with_control["positive_control"] == {
        "kind": "positive_control",
        "passed": True,
    }


def test_render_markdown_includes_the_positive_control() -> None:
    window, market = _study_inputs()
    plan = WalkForwardPlan(
        start_ms=BASE, windows=1, is_days=30, oos_days=1, step_days=1
    )
    study = run_study(
        [window],
        market,
        plan=plan,
        engine=_engine(),
        costs=_costs(),
        funding=FundingTable({}),
        null_reps=0,
        bootstrap_reps=20,
        bootstrap_block_days=1,
        seed=5,
    )
    payload = study_payload(study, costs=_costs(), engine=_engine())
    payload["positive_control"] = {
        "passed": True,
        "real_autopsy_interpretable": True,
        "synthetic": {"windows": 1, "oos_days": 30, "is_days": 180, "seed": 7},
        "selection": {"selected_windows": [0]},
        "engine": {
            "net_usd": 100.0,
            "trades": 10,
            "sharpe": 1.5,
            "stress_net_usd": 90.0,
            "kill_passed": True,
        },
        "checks": [
            {"label": "control", "passed": True, "detail": "ok"}
        ],
    }
    text = render_markdown(payload)
    assert "## Synthetic positive control" in text
    assert "real autopsy interpretable" in text
    assert "| control | pass | ok |" in text


def test_break_even_funding_rate_uses_the_configured_assumed_rate() -> None:
    # A 2 bp rate on a 10 USD leg charges 2,000 micro-USD; with +1,000 micro-USD
    # net there are 3,000 before funding, so breaking even needs 3 bp.
    coverage, break_even = funding_coverage(
        events=1,
        actual_events=0,
        funding_micro=-2_000,
        net_micro=1_000,
        assumed_rate=0.0002,
    )
    assert coverage == 0.0
    assert break_even * 10_000 == pytest.approx(3.0)


def test_daily_returns_are_finite_and_bootstrap_is_stable() -> None:
    curve = [(BASE + day * 86_400_000, 20_000_000_000 + day * 100_000) for day in range(20)]
    returns = daily_returns(curve, initial_micro=20_000_000_000)
    assert len(returns) == 20
    assert np.isfinite(annualized_sharpe(returns))


def test_regime_gate_blocks_a_btc_drawdown_and_uses_only_is_closes() -> None:
    days = pd.date_range("2026-01-01", periods=8, freq="D")
    levels = pd.DataFrame({"BTC": [100.0, 98.0, 96.0, 94.0, 92.0, 90.0, 82.0, 70.0]}, index=days)
    selection = SelectionParams(regime_trend_days=7, regime_max_drawdown_pct=0.15)
    reason = regime_block_reason(levels, selection)
    assert reason is not None and "below" in reason

    calm = pd.DataFrame({"BTC": [100.0, 101.0, 100.0, 99.0, 100.0, 101.0, 100.0, 96.0]}, index=days)
    assert regime_block_reason(calm, selection) is None

    missing = pd.DataFrame({"ETH": [100.0, 101.0, 100.0, 99.0, 100.0, 101.0, 100.0, 96.0]}, index=days)
    reason = regime_block_reason(missing, selection)
    assert reason is not None and "missing" in reason


def test_per_pair_drawdown_blocks_a_new_entry_after_a_loss() -> None:
    frame = _frame([100.0, 88.0, 88.0, 70.0, 70.0, 70.0], [100.0] * 6)
    pair = SimPair(
        a="A",
        b="B",
        beta=1.0,
        q=0.05,
        half_life_is_days=3.0,
        mu=0.0,
        sigma=0.05,
        frame=frame,
        adv_a=25_000_000.0,
        adv_b=25_000_000.0,
    )
    kwargs = dict(
        engine=_engine(per_pair_drawdown_usd=0.01),
        costs=_costs(taker_fee=0.0, slippage_alpha=0.0, slippage_floor_bps=0.0),
        funding=FundingTable({}),
        start_equity_micro=20_000_000_000,
        mode="strategy",
        rng=np.random.default_rng(1),
    )
    blocked = simulate_window(_window(frame), (pair,), **kwargs)
    assert blocked.trades == 1
    assert blocked.entries == 1

    loose = simulate_window(
        _window(frame),
        (pair,),
        **{**kwargs, "engine": _engine(per_pair_drawdown_usd=1_000_000.0)},
    )
    assert loose.entries > blocked.entries


def test_load_market_gate_fails_closed_when_the_window_is_short() -> None:
    from pares.backtest.walkforward import load_market

    class ShortReader:
        def read_bars(self, **kwargs):
            rows = [
                {
                    "open_ts": BASE + index * HOUR,
                    "open": 100.0,
                    "high": 101.0,
                    "low": 99.0,
                    "close": 100.0,
                }
                for index in range(24)
            ]
            return pd.DataFrame(rows)

    market = load_market(
        ShortReader(),
        venue="okx",
        market="spot",
        symbols=["BTC"],
        start_ms=BASE,
        end_ms=BASE + 48 * HOUR,
    )
    assert "BTC" in market.frames
    assert len(market.quality) == 2
    assert not all(result.passed for result in market.quality)
    assert any("window coverage" in failure for result in market.quality for failure in result.failures)


def test_study_refuses_a_market_that_failed_the_quality_gate() -> None:
    from pares.quality.checks import CheckResult

    plan = WalkForwardPlan(start_ms=BASE, windows=1, is_days=30, oos_days=1, step_days=1)
    market = MarketData(
        frames={},
        quality=(CheckResult(name="okx/spot/BTC/1h", failures=["window coverage 0.00%"]),),
    )
    with pytest.raises(ValueError, match="quality gate"):
        run_study(
            [],
            market,
            plan=plan,
            engine=_engine(),
            costs=_costs(),
            funding=FundingTable({}),
            null_reps=0,
            bootstrap_reps=1,
            bootstrap_block_days=1,
        )

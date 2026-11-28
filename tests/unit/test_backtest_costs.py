from __future__ import annotations

from dataclasses import replace

import pytest

from pares.backtest.costs import CostModel, funding_events
from pares.config.loaders import load_config


def _model(**overrides) -> CostModel:
    base = CostModel(
        taker_fee=0.0005,
        slippage_alpha=0.15,
        slippage_floor_bps=1.0,
        slippage_cap_bps=50.0,
        slippage_stress_multiplier=2.0,
        funding_conservative_8h=0.0001,
        borrow_daily=0.0002,
    )
    return replace(base, **overrides)


def test_fee_is_charged_on_the_fill_notional() -> None:
    model = _model()
    assert model.fee_micro(2_000_000_000) == 1_000_000


def test_slippage_has_a_floor_and_a_cap() -> None:
    model = _model()
    assert model.slippage_bps(notional_usd=2_000, adv_usd=25_000_000) == 1.0
    assert model.slippage_bps(notional_usd=2_000, adv_usd=0) == 50.0
    stressed = replace(model, stress=True)
    assert stressed.slippage_bps(notional_usd=2_000, adv_usd=25_000_000) == 2.0


def test_fill_price_hurts_both_sides() -> None:
    model = _model()
    assert model.fill_price(100.0, side=1, bps=10, closing=False) == pytest.approx(100.1)
    assert model.fill_price(100.0, side=-1, bps=10, closing=False) == pytest.approx(99.9)
    assert model.fill_price(100.0, side=1, bps=10, closing=True) == pytest.approx(99.9)
    assert model.fill_price(100.0, side=-1, bps=10, closing=True) == pytest.approx(100.1)


def test_conservative_funding_charges_both_sides() -> None:
    model = _model()
    long_cost = model.funding_cost_micro(
        notional_micro=2_000_000_000, side=1, rate=0.0001, conservative=True
    )
    short_cost = model.funding_cost_micro(
        notional_micro=2_000_000_000, side=-1, rate=0.0001, conservative=True
    )
    assert long_cost == -200_000
    assert short_cost == -200_000


def test_realized_funding_uses_the_side() -> None:
    model = _model()
    long_cost = model.funding_cost_micro(
        notional_micro=2_000_000_000, side=1, rate=0.0001, conservative=False
    )
    short_cost = model.funding_cost_micro(
        notional_micro=2_000_000_000, side=-1, rate=0.0001, conservative=False
    )
    assert long_cost == -200_000
    assert short_cost == 200_000


def test_funding_events_are_utc_settlements_after_the_start() -> None:
    start = 1_672_531_200_000  # 2023-01-01 00:00 UTC
    events = funding_events(start, start + 24 * 3_600_000)
    assert len(events) == 3
    assert events[0] == start + 8 * 3_600_000
    assert events[-1] == start + 24 * 3_600_000


def test_cost_config_is_the_source_of_truth() -> None:
    cfg = load_config("config")
    model = CostModel.from_config(cfg.costs)
    assert model.taker_fee == 0.0005
    assert model.slippage_floor_bps == 1.0
    assert model.funding_conservative_8h == 0.0001

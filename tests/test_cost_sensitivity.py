"""The cost sensitivity table scales fees and slippage only.

Funding and borrow are not fee assumptions. A run at 2x costs must not double
the funding charge, or the table would mix two different changes.
"""

from __future__ import annotations

import pytest

from pares.backtest.costs import CostModel

BASE = CostModel(
    taker_fee=0.0005,
    slippage_alpha=0.10,
    slippage_floor_bps=1.0,
    slippage_cap_bps=30.0,
    slippage_stress_multiplier=2.0,
    funding_conservative_8h=0.0001,
    borrow_daily=0.0002,
)


def test_double_scale_doubles_fee_and_slippage() -> None:
    scaled = BASE.scaled(2.0)
    assert scaled.taker_fee == pytest.approx(0.001)
    assert scaled.slippage_alpha == pytest.approx(0.20)
    assert scaled.slippage_floor_bps == pytest.approx(2.0)
    assert scaled.slippage_cap_bps == pytest.approx(60.0)


def test_half_scale_halves_them() -> None:
    scaled = BASE.scaled(0.5)
    assert scaled.taker_fee == pytest.approx(0.00025)
    assert scaled.slippage_cap_bps == pytest.approx(15.0)


def test_funding_borrow_and_stress_do_not_move() -> None:
    scaled = BASE.scaled(2.0)
    assert scaled.funding_conservative_8h == BASE.funding_conservative_8h
    assert scaled.borrow_daily == BASE.borrow_daily
    assert scaled.slippage_stress_multiplier == BASE.slippage_stress_multiplier


def test_a_scale_of_one_keeps_the_model() -> None:
    assert BASE.scaled(1.0) == BASE


def test_a_scale_of_zero_is_refused() -> None:
    with pytest.raises(ValueError, match="cost scale must be positive"):
        BASE.scaled(0.0)

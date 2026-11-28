import json
from dataclasses import replace

import numpy as np
import pandas as pd
import pytest

from pares.domain.types import timeframe_ms
from pares.stats.ou import fit_ou
from pares.stats.screen import (
    PairPool,
    ScreenParams,
    as_dict,
    build_pair_pool,
    daily_closes,
    evaluate_pool,
    pair_passes,
    passes_ou,
    screen_levels,
)
from pares.stats.stationarity import stationarity

HOUR_MS = timeframe_ms("1h")
DAY_MS = 86_400_000


def _levels(seed: int = 0, n: int = 240) -> pd.DataFrame:
    """Two cointegrated symbols (AAA, BBB) and an independent walk (CCC)."""
    rng = np.random.default_rng(seed)
    common = np.cumsum(rng.normal(0, 0.02, n))
    noise = np.zeros(n)
    shocks = rng.normal(0, 0.004, n)
    for index in range(1, n):
        # Fast reversion on purpose: KPSS over-rejects a persistent spread at
        # this sample size, and the fixture should be an unambiguous pass.
        noise[index] = 0.4 * noise[index - 1] + shocks[index]

    # AAA carries no independent walk: the spread is exactly the stationary
    # noise, which is what the screen is supposed to find.
    aaa = 100 * np.exp(common + noise)
    bbb = 50 * np.exp(1.5 * common)
    ccc = 20 * np.exp(np.cumsum(rng.normal(0, 0.03, n)))
    index = pd.date_range("2023-01-01", periods=n, freq="D", tz="UTC")
    return pd.DataFrame({"AAA": aaa, "BBB": bbb, "CCC": ccc}, index=index)


def _ar1(phi: float, n: int, seed: int) -> np.ndarray:
    rng = np.random.default_rng(seed)
    series = np.zeros(n)
    shocks = rng.normal(0, 1.0, n)
    for index in range(1, n):
        series[index] = phi * series[index - 1] + shocks[index]
    return series


@pytest.fixture()
def params() -> ScreenParams:
    return ScreenParams(
        min_corr=0.3,
        min_obs=150,
        fdr_q=0.10,
        min_half_life_days=0.5,
        max_half_life_days=90.0,
        adf_kpss_ceiling_days=90.0,
    )


def test_planted_pair_survives_the_four_stages(params: ScreenParams) -> None:
    result = screen_levels(_levels(), params, days=240)

    assert result.pairs_total == 3
    assert result.pairs_corr >= 1
    assert result.pairs_tested >= 1
    assert result.obs == 240
    assert result.dropped == ()

    passing = {(pair.a, pair.b): pair for pair in result.shortlist}
    assert ("AAA", "BBB") in passing
    pair = passing[("AAA", "BBB")]
    assert pair.beta == pytest.approx(1 / 1.5, abs=0.15)
    assert pair.q <= params.fdr_q
    assert pair.eg_p <= 0.10
    assert pair.phi_tstat < 0
    assert 0 < pair.phi < 1
    assert np.isfinite(pair.half_life_days)
    # The planted pair has no measurement error worth flagging, and it is the
    # only pair that may pass: a screen that ignored the OU/beta gates and let
    # all three through would fail here.
    assert pair.beta_divergence < params.max_beta_divergence
    assert not pair.flagged_for_beta
    assert result.passed == 1
    assert all("CCC" not in (other.a, other.b) for other in result.shortlist)


def test_the_beta_flag_blocks_an_otherwise_good_pair(params: ScreenParams) -> None:
    good = {
        "phi": 0.9,
        "tstat": -5.0,
        "half_life_days": 4.0,
        "adf_p": 0.001,
        "kpss_p": 0.10,
    }

    assert pair_passes(params, q=0.01, beta_divergence=0.05, **good)
    assert not pair_passes(params, q=0.01, beta_divergence=0.90, **good)
    assert not pair_passes(params, q=0.50, beta_divergence=0.05, **good)
    assert not pair_passes(
        params, q=0.01, beta_divergence=0.05, **{**good, "adf_p": 0.50}
    )
    assert not pair_passes(
        params, q=0.01, beta_divergence=0.05, **{**good, "kpss_p": 0.01}
    )
    assert not pair_passes(
        params, q=0.01, beta_divergence=0.05, **{**good, "half_life_days": 120.0}
    )


def test_stationarity_separates_reversion_from_a_random_walk() -> None:
    reverting = stationarity(_ar1(0.5, 400, seed=8))
    assert reverting.adf_p < 0.05
    assert reverting.kpss_p > 0.05

    rng = np.random.default_rng(9)
    walk = stationarity(np.cumsum(rng.normal(0, 1.0, 400)))
    assert walk.adf_p > 0.10
    assert walk.kpss_p < 0.05


def test_symbols_with_no_bars_are_reported_as_missing(params: ScreenParams) -> None:
    result = screen_levels(
        _levels(), params, universe=["AAA", "BBB", "CCC", "ZZZ"], days=240
    )

    assert result.no_data == ("ZZZ",)
    assert "ZZZ" not in result.symbols
    assert result.pairs_total == 3


def test_symbols_without_enough_closes_are_dropped(params: ScreenParams) -> None:
    levels = _levels()
    levels.loc[levels.index[50:150], "CCC"] = np.nan

    result = screen_levels(levels, params, days=240)

    assert result.dropped == ("CCC",)
    assert "CCC" not in result.symbols
    assert result.pairs_total == 1


def test_a_single_symbol_is_not_a_screen(params: ScreenParams) -> None:
    levels = _levels()[["AAA"]]
    with pytest.raises(ValueError):
        screen_levels(levels, params)


def test_passes_ou_rejects_a_slow_spread_that_eg_would_accept() -> None:
    params = ScreenParams()  # the default operational 5 d cap
    slow = fit_ou(_ar1(0.99, 600, seed=4))
    assert slow.half_life > params.max_half_life_days
    assert not passes_ou(
        params, phi=slow.phi, tstat=slow.t_stat, half_life_days=slow.half_life
    )

    fast = fit_ou(_ar1(0.85, 600, seed=4))
    assert passes_ou(
        params, phi=fast.phi, tstat=fast.t_stat, half_life_days=fast.half_life
    )


def test_as_dict_is_json_serializable(params: ScreenParams) -> None:
    result = screen_levels(_levels(), params, days=240)
    payload = as_dict(result, params)

    text = json.dumps(payload, allow_nan=False)  # Infinity would raise
    assert '"beta_tls"' in text
    assert payload["stages"]["passed"] == result.passed
    assert payload["stages"]["beta_flagged"] == result.beta_flagged
    assert len(payload["pairs"]) == result.pairs_tested
    assert payload["params"]["hurst_filter"] == "off"
    assert payload["params"]["beta_divergence_action"] == "exclude"
    assert "direction_dependent_passed" in payload["stages"]
    assert "direction_dependent" in payload["pairs"][0]
    assert "universe" not in payload


def _single_pair_pool(params: ScreenParams) -> PairPool:
    pool = build_pair_pool(_levels(), params)
    row = next(
        row for row in pool.rows if {row.a, row.b} == {"AAA", "BBB"}
    )
    return replace(pool, rows=(row,))


def test_reverse_direction_is_flagged_not_gated(params: ScreenParams) -> None:
    pool = _single_pair_pool(params)
    row = replace(pool.rows[0], reverse_eg_p=0.50)
    pool = replace(pool, rows=(row,))

    default = evaluate_pool(pool, params)
    assert default.pairs[0].direction_dependent is True
    assert default.pairs[0].passed is True
    assert default.direction_dependent_passed == 1

    strict = evaluate_pool(pool, replace(params, require_bidirectional=True))
    assert strict.pairs[0].direction_dependent is True
    assert strict.pairs[0].passed is False


def test_beta_divergence_is_excluded(params: ScreenParams) -> None:
    pool = _single_pair_pool(params)
    row = replace(pool.rows[0], beta_divergence=0.90)
    pool = replace(pool, rows=(row,))

    excluded = evaluate_pool(pool, params)
    assert excluded.pairs[0].flagged_for_beta is True
    assert excluded.pairs[0].passed is False
    assert excluded.beta_flagged == 1


def _hourly_frame(days: int = 4) -> pd.DataFrame:
    start = 1_672_531_200_000  # 2023-01-01 00:00 UTC
    rows = []
    for day in range(days):
        bars = 24 if day != 2 else 10  # day 2 is half-downloaded
        for hour in range(bars):
            open_ts = start + day * DAY_MS + hour * HOUR_MS
            rows.append(
                {
                    "open_ts": open_ts,
                    "open": 100.0 + day,
                    "high": 101.0 + day,
                    "low": 99.0 + day,
                    "close": 100.0 + day,
                    "volume_base": 1.0,
                    "volume_quote": 100.0 + day,
                    "trades": 10,
                    "source": "test",
                }
            )
    return pd.DataFrame(rows)


class _FakeReader:
    def __init__(self, frame: pd.DataFrame) -> None:
        self._frame = frame

    def read_bars(self, *, venue, market, symbol, timeframe, start_ms=None, end_ms=None):
        subset = self._frame
        if start_ms is not None:
            subset = subset[subset["open_ts"] >= start_ms]
        if end_ms is not None:
            subset = subset[subset["open_ts"] <= end_ms]
        return subset.reset_index(drop=True)


def test_daily_closes_keeps_only_complete_days_inside_the_window() -> None:
    start = 1_672_531_200_000
    levels = daily_closes(
        _FakeReader(_hourly_frame()),  # type: ignore[arg-type]
        venue="okx",
        market="perp",
        symbols=["AAA"],
        start_ms=start,
        end_ms=start + 4 * DAY_MS,
    )

    assert list(levels["AAA"]) == [100.0, 101.0, 103.0]
    assert len(levels) == 3


def test_a_bar_opening_exactly_at_the_end_is_excluded() -> None:
    start = 1_672_531_200_000
    levels = daily_closes(
        _FakeReader(_hourly_frame()),  # type: ignore[arg-type]
        venue="okx",
        market="perp",
        symbols=["AAA"],
        start_ms=start,
        end_ms=start + 2 * DAY_MS,
        min_bars_per_day=1,
    )

    # The bar that opens at end_ms closes after it: it must not become a day.
    assert list(levels["AAA"]) == [100.0, 101.0]

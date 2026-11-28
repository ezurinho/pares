import numpy as np
import pandas as pd
import pytest

from pares.domain.types import timeframe_ms
from pares.stats.screen import ScreenParams, daily_closes, screen_levels

HOUR_MS = timeframe_ms("1h")
DAY_MS = 86_400_000


def _levels(seed: int = 0, n: int = 240) -> pd.DataFrame:
    """Two cointegrated symbols (AAA, BBB) and an independent walk (CCC)."""
    rng = np.random.default_rng(seed)
    common = np.cumsum(rng.normal(0, 0.02, n))
    noise = np.zeros(n)
    shocks = rng.normal(0, 0.003, n)
    for index in range(1, n):
        noise[index] = 0.6 * noise[index - 1] + shocks[index]

    aaa = 100 * np.exp(common + np.cumsum(rng.normal(0, 0.002, n)))
    bbb = 50 * np.exp(1.5 * common + noise)
    ccc = 20 * np.exp(np.cumsum(rng.normal(0, 0.03, n)))
    index = pd.date_range("2023-01-01", periods=n, freq="D", tz="UTC")
    return pd.DataFrame({"AAA": aaa, "BBB": bbb, "CCC": ccc}, index=index)


@pytest.fixture()
def params() -> ScreenParams:
    return ScreenParams(
        min_corr=0.3,
        min_obs=150,
        fdr_q=0.10,
        min_half_life_days=0.5,
        max_half_life_days=90.0,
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
    assert result.passed == len(result.shortlist)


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


def test_infinite_half_life_is_filtered_out(params: ScreenParams) -> None:
    rng = np.random.default_rng(9)
    index = pd.date_range("2023-01-01", periods=240, freq="D", tz="UTC")
    base = np.exp(4.0 + np.cumsum(rng.normal(0, 0.02, 240)))
    levels = pd.DataFrame(
        {"AAA": base, "BBB": base * np.exp(np.linspace(0, 0.5, 240))},
        index=index,
    )

    result = screen_levels(levels, params, days=240)

    # A deterministic drift has phi >= 1: it can never pass the OU filter.
    assert all(not pair.passed for pair in result.pairs)


def test_daily_closes_keeps_only_complete_days_inside_the_window() -> None:
    start = 1_672_531_200_000  # 2023-01-01 00:00 UTC
    rows = []
    for day in range(4):
        bars = 24 if day != 2 else 10  # day 3 is half-downloaded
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
    frame = pd.DataFrame(rows)

    class FakeReader:
        def read_bars(self, *, venue, market, symbol, timeframe, start_ms=None, end_ms=None):
            subset = frame
            if start_ms is not None:
                subset = subset[subset["open_ts"] >= start_ms]
            if end_ms is not None:
                subset = subset[subset["open_ts"] <= end_ms]
            return subset.reset_index(drop=True)

    levels = daily_closes(
        FakeReader(),  # type: ignore[arg-type]
        venue="okx",
        market="perp",
        symbols=["AAA"],
        start_ms=start,
        end_ms=start + 4 * DAY_MS,
    )

    assert list(levels["AAA"]) == [100.0, 101.0, 103.0]
    assert len(levels) == 3

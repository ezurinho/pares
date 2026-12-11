import pandas as pd
import pytest

from pares.domain.types import timeframe_ms
from pares.quality.checks import (
    QualityThresholds,
    check_bars,
    check_funding,
    check_window_coverage,
    compare_venues,
)

TF = "1h"
STEP = timeframe_ms(TF)


def _frame(timestamps: list[int], price: float = 100.0) -> pd.DataFrame:
    return pd.DataFrame(
        {
            "open_ts": timestamps,
            "open": [price] * len(timestamps),
            "high": [price * 1.01] * len(timestamps),
            "low": [price * 0.99] * len(timestamps),
            "close": [price] * len(timestamps),
            "volume_base": [1.0] * len(timestamps),
            "volume_quote": [price] * len(timestamps),
        }
    )


def test_complete_series_passes() -> None:
    frame = _frame([i * STEP for i in range(48)])
    result = check_bars(frame, name="okx/spot/BTC/1h", timeframe=TF)
    assert result.passed, result.failures
    assert result.coverage == 1.0


def test_gap_is_measured_in_bars() -> None:
    stamps = [i * STEP for i in range(10)] + [(15 + i) * STEP for i in range(10)]
    result = check_bars(_frame(stamps), name="gap", timeframe=TF)
    assert result.max_gap_bars == 5
    assert not result.passed


def test_duplicates_fail() -> None:
    stamps = [i * STEP for i in range(5)] + [4 * STEP]
    result = check_bars(_frame(stamps), name="dupes", timeframe=TF)
    assert result.duplicates == 1
    assert not result.passed


def test_flat_bars_ratio_is_reported() -> None:
    frame = _frame([i * STEP for i in range(10)])
    frame.loc[:, "high"] = frame["open"]
    frame.loc[:, "low"] = frame["open"]
    result = check_bars(frame, name="flat", timeframe=TF)
    assert result.flat_ratio == 1.0
    assert not result.passed


def test_cross_venue_divergence_threshold_is_asset_aware() -> None:
    stamps = [i * STEP for i in range(20)]
    left = _frame(stamps, 100.0)
    right = _frame(stamps, 100.0)
    right.loc[0, "close"] = 100.6  # 0.6% on a major
    result = compare_venues(
        left, right, name="basis", symbol="BTC", thresholds=QualityThresholds()
    )
    assert result.divergence_p95 is not None
    assert not result.passed

    alt = compare_venues(
        left, right, name="basis", symbol="SUI", thresholds=QualityThresholds()
    )
    assert alt.passed


def test_funding_coverage_counts_distinct_settlements_when_a_row_is_duplicated() -> None:
    hour = 3_600_000
    stamps = [0, 8, 8, 16, 40]
    frame = pd.DataFrame(
        {
            "funding_ts": [stamp * hour for stamp in stamps],
            "rate": [0.0001] * len(stamps),
        }
    )
    result = check_funding(frame, name="funding", interval_h=8)
    assert result.expected_bars == 6
    assert result.duplicates == 1
    # 24 h and 32 h never arrived; the repeated 8 h row cannot stand in for them.
    assert result.funding_missing == 2
    assert result.coverage == pytest.approx(4 / 6)
    assert not result.passed


def test_duplicate_funding_settlement_fails_the_gate() -> None:
    hour = 3_600_000
    stamps = [0, 8, 8, 16]
    frame = pd.DataFrame(
        {
            "funding_ts": [stamp * hour for stamp in stamps],
            "rate": [0.0001] * len(stamps),
        }
    )
    result = check_funding(frame, name="funding", interval_h=8)
    assert result.funding_missing == 0
    assert result.duplicates == 1
    assert not result.passed


def test_cross_venue_comparison_treats_a_zero_close_as_not_comparable() -> None:
    stamps = [i * STEP for i in range(20)]
    left = _frame(stamps, 100.0)
    right = _frame(stamps, 100.0)
    right.loc[3, "close"] = 0.0
    result = compare_venues(left, right, name="basis", symbol="BTC")
    assert result.divergence_median is not None, "the other rows are still comparable"
    assert any("not comparable" in failure for failure in result.failures)
    assert not result.passed


def test_cross_venue_comparison_fails_when_a_close_is_not_finite() -> None:
    stamps = [i * STEP for i in range(20)]
    left = _frame(stamps, 100.0)
    right = _frame(stamps, 100.0)
    left.loc[3, "close"] = float("nan")
    result = compare_venues(left, right, name="basis", symbol="BTC")
    assert result.divergence_median is not None
    assert not result.passed

    blank = compare_venues(_frame(stamps, float("nan")), right, name="basis", symbol="BTC")
    assert blank.divergence_median is None
    assert not blank.passed


def test_coverage_counts_distinct_bars_when_a_row_is_duplicated() -> None:
    stamps = [0, STEP, 2 * STEP, 2 * STEP, 4 * STEP]
    result = check_bars(_frame(stamps), name="dupes-and-gap", timeframe=TF)
    assert result.rows == 5
    assert result.duplicates == 1
    assert result.coverage == 0.8
    assert not result.passed


def test_window_coverage_fails_when_the_series_is_short() -> None:
    frame = _frame([i * STEP for i in range(24)])
    result = check_window_coverage(
        frame, name="okx/spot/BTC/1h", start_ms=0, end_ms=48 * STEP, timeframe=TF
    )
    assert result.expected_bars == 48
    assert result.coverage == 0.5
    assert not result.passed
    assert any("window coverage" in failure for failure in result.failures)


def test_window_coverage_accepts_a_complete_window() -> None:
    frame = _frame([i * STEP for i in range(48)])
    result = check_window_coverage(
        frame, name="okx/spot/BTC/1h", start_ms=0, end_ms=48 * STEP, timeframe=TF
    )
    assert result.coverage == 1.0
    assert result.passed, result.failures


def test_a_duplicate_timestamp_cannot_inflate_the_venue_alignment() -> None:
    stamps = [i * STEP for i in range(100)]
    left = _frame(stamps, 100.0)
    right = _frame(stamps[:-1] + [stamps[-1], stamps[-1]], 100.0)
    result = compare_venues(left, right, name="basis", symbol="BTC")
    assert result.duplicates == 1
    assert result.aligned_ratio == 0.0
    assert any("duplicate timestamps" in failure for failure in result.failures)
    assert not result.passed


def test_a_venue_comparison_over_a_tiny_overlap_fails() -> None:
    # The basis is measured on the join, so two venues that share five bars in a
    # hundred agreed with each other and passed the gate.
    left = _frame([i * STEP for i in range(100)])
    right = _frame([(i + 95) * STEP for i in range(100)])
    result = compare_venues(left, right, name="okx/binance/BTC/1h", symbol="BTC")
    assert not result.passed
    assert any("align" in failure for failure in result.failures), result.failures
    assert abs(result.aligned_ratio - 0.05) < 1e-9


def test_a_full_overlap_keeps_its_aligned_ratio() -> None:
    stamps = [i * STEP for i in range(40)]
    result = compare_venues(_frame(stamps), _frame(stamps), name="okx/binance/BTC/1h", symbol="BTC")
    assert result.passed, result.failures
    assert result.aligned_ratio == 1.0

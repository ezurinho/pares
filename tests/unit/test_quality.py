import pandas as pd

from pares.domain.types import timeframe_ms
from pares.quality.checks import QualityThresholds, check_bars, compare_venues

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


def test_coverage_counts_distinct_bars_when_a_row_is_duplicated() -> None:
    stamps = [0, STEP, 2 * STEP, 2 * STEP, 4 * STEP]
    result = check_bars(_frame(stamps), name="dupes-and-gap", timeframe=TF)
    assert result.rows == 5
    assert result.duplicates == 1
    assert result.coverage == 0.8
    assert not result.passed

"""Data quality gates.

The lake is not trusted because it was downloaded; it is trusted because these
checks passed. Thresholds are the ones in the design document and are enforced
as an admission gate for Phase 2.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from pares.domain.types import timeframe_ms


@dataclass(frozen=True, slots=True)
class QualityThresholds:
    min_coverage: float = 0.995
    max_gap_bars: int = 3
    max_flat_ratio: float = 0.005
    outlier_sigma: float = 12.0
    divergence_major: float = 0.004
    divergence_alt: float = 0.010
    majors: tuple[str, ...] = ("BTC", "ETH")


@dataclass(slots=True)
class CheckResult:
    name: str
    rows: int = 0
    first_ts: int | None = None
    last_ts: int | None = None
    expected_bars: int = 0
    coverage: float = 0.0
    aligned_ratio: float = 0.0
    duplicates: int = 0
    nonpositive: int = 0
    flat_ratio: float = 0.0
    outlier_ratio: float = 0.0
    max_gap_bars: int = 0
    gaps: int = 0
    gap_samples: list[dict[str, int]] = field(default_factory=list)
    funding_expected: int = 0
    funding_missing: int = 0
    interval_h: int | None = None
    divergence_median: float | None = None
    divergence_p95: float | None = None
    passed: bool = False
    failures: list[str] = field(default_factory=list)

    def as_dict(self) -> dict[str, object]:
        payload: dict[str, object] = {
            "name": self.name,
            "rows": self.rows,
            "first_ts": self.first_ts,
            "last_ts": self.last_ts,
            "expected_bars": self.expected_bars,
            "coverage": round(self.coverage, 6),
            "aligned_ratio": round(self.aligned_ratio, 6),
            "duplicates": self.duplicates,
            "nonpositive": self.nonpositive,
            "flat_ratio": round(self.flat_ratio, 6),
            "outlier_ratio": round(self.outlier_ratio, 6),
            "max_gap_bars": self.max_gap_bars,
            "gaps": self.gaps,
            "gap_samples": self.gap_samples[:10],
            "passed": self.passed,
            "failures": self.failures,
        }
        if self.funding_expected:
            payload["funding_expected"] = self.funding_expected
            payload["funding_missing"] = self.funding_missing
        if self.interval_h:
            payload["interval_h"] = self.interval_h
        if self.divergence_median is not None:
            payload["divergence_median"] = round(self.divergence_median, 6)
            payload["divergence_p95"] = round(self.divergence_p95 or 0.0, 6)
        return payload


def check_bars(
    frame: pd.DataFrame,
    *,
    name: str,
    timeframe: str,
    thresholds: QualityThresholds | None = None,
) -> CheckResult:
    limits = thresholds or QualityThresholds()
    result = CheckResult(name=name)
    if frame.empty:
        result.failures.append("empty series")
        return result

    ordered = frame.sort_values("open_ts").reset_index(drop=True)
    result.rows = len(ordered)
    result.first_ts = int(ordered["open_ts"].iloc[0])
    result.last_ts = int(ordered["open_ts"].iloc[-1])
    step = timeframe_ms(timeframe)

    span = result.last_ts - result.first_ts
    result.expected_bars = int(span // step) + 1
    result.duplicates = int(ordered["open_ts"].duplicated().sum())
    # Coverage counts distinct bars, not rows: with a duplicate the rows exceed
    # the expected gaps and the series reported over 100%, hiding the gap the
    # duplicate does not fill.
    unique_bars = int(ordered["open_ts"].nunique())
    result.coverage = unique_bars / result.expected_bars if result.expected_bars else 0.0

    prices = ordered[["open", "high", "low", "close"]]
    result.nonpositive = int((prices <= 0).any(axis=1).sum())

    flat = (
        (ordered["open"] == ordered["high"])
        & (ordered["high"] == ordered["low"])
        & (ordered["low"] == ordered["close"])
    )
    result.flat_ratio = float(flat.sum()) / result.rows

    returns = ordered["close"].pct_change().replace([np.inf, -np.inf], np.nan).dropna()
    if len(returns) > 10:
        sigma = float(returns.std())
        if sigma > 0:
            result.outlier_ratio = float((returns.abs() > limits.outlier_sigma * sigma).sum()) / len(
                returns
            )

    deltas = ordered["open_ts"].diff().dropna().astype("int64")
    bad = deltas[deltas > step]
    result.gaps = int(len(bad))
    if result.gaps:
        result.max_gap_bars = int((bad.max() // step) - 1)
        for idx in bad.index[:10]:
            previous = int(ordered.loc[idx - 1, "open_ts"])
            current = int(ordered.loc[idx, "open_ts"])
            result.gap_samples.append(
                {"after_ts": previous, "before_ts": current, "missing": int((current - previous) // step - 1)}
            )

    misaligned = int((ordered["open_ts"] % step != 0).sum())
    if misaligned:
        result.failures.append(f"{misaligned} bars not aligned to the {timeframe} grid")

    if result.coverage < limits.min_coverage:
        result.failures.append(
            f"coverage {result.coverage:.4%} below {limits.min_coverage:.2%}"
        )
    if result.max_gap_bars > limits.max_gap_bars:
        result.failures.append(
            f"gap of {result.max_gap_bars} bars exceeds {limits.max_gap_bars}"
        )
    if result.duplicates:
        result.failures.append(f"{result.duplicates} duplicate timestamps")
    if result.nonpositive:
        result.failures.append(f"{result.nonpositive} non-positive prices")
    if result.flat_ratio >= limits.max_flat_ratio:
        result.failures.append(f"flat bars ratio {result.flat_ratio:.4%} too high")

    result.passed = not result.failures
    return result


def compare_venues(
    left: pd.DataFrame,
    right: pd.DataFrame,
    *,
    name: str,
    symbol: str,
    thresholds: QualityThresholds | None = None,
) -> CheckResult:
    limits = thresholds or QualityThresholds()
    result = CheckResult(name=name)
    if left.empty or right.empty:
        result.failures.append("one side has no data")
        return result

    # A duplicate timestamp makes the merge emit more rows than either side
    # holds. The alignment ratio then goes over 1 and a pair with a missing bar
    # can look fully covered. Reject the frame before the join.
    duplicates = int(left["open_ts"].duplicated().sum() + right["open_ts"].duplicated().sum())
    result.duplicates = duplicates
    if duplicates:
        result.failures.append(f"{duplicates} duplicate timestamps in the venue frames")
        result.passed = False
        return result

    merged = left[["open_ts", "close"]].merge(
        right[["open_ts", "close"]], on="open_ts", suffixes=("_a", "_b")
    )
    if merged.empty:
        result.failures.append("no aligned timestamps")
        return result

    basis = (merged["close_a"] - merged["close_b"]).abs() / merged["close_b"].abs()
    result.rows = len(merged)
    # The basis is measured on the join, so two venues that share five bars in a
    # hundred used to agree with themselves and pass the gate. A comparison that
    # covers almost nothing is not evidence of anything.
    smaller = min(len(left), len(right))
    result.aligned_ratio = result.rows / smaller if smaller else 0.0
    if result.aligned_ratio < limits.min_coverage:
        result.failures.append(
            f"only {result.rows} of {smaller} bars align ({result.aligned_ratio:.2%})"
        )
    # A zero or non-finite close makes its basis non-finite, and NaN compares
    # false against every threshold: a frame with no comparable close used to
    # pass the gate with a NaN median. The gate needs evidence, so those rows
    # are a failure, not a silent omission.
    finite = np.isfinite(basis.to_numpy(dtype=float))
    if not finite.all():
        result.failures.append(
            f"{int((~finite).sum())} of {len(basis)} closes are not comparable (zero or not finite)"
        )
    comparable = basis[finite]
    if comparable.empty:
        result.failures.append("no comparable closes")
        return result
    result.divergence_median = float(comparable.median())
    result.divergence_p95 = float(comparable.quantile(0.95))
    threshold = (
        limits.divergence_major if symbol in limits.majors else limits.divergence_alt
    )
    breaches = int((comparable > threshold).sum())
    if breaches:
        result.failures.append(
            f"{breaches} of {len(comparable)} closes diverge more than {threshold:.2%}"
        )
    result.passed = not result.failures
    return result


def infer_funding_interval_h(frame: pd.DataFrame, default: int = 8) -> int:
    """Settlement spacing from the data itself (4 h or 8 h per contract)."""
    if frame.empty or len(frame) < 2:
        return default
    deltas = frame.sort_values("funding_ts")["funding_ts"].diff().dropna()
    if deltas.empty:
        return default
    observed = int(round(float(deltas.median()) / 3_600_000))
    return observed if observed > 0 else default


def check_window_coverage(
    frame: pd.DataFrame,
    *,
    name: str,
    start_ms: int,
    end_ms: int,
    timeframe: str,
    thresholds: QualityThresholds | None = None,
) -> CheckResult:
    """Coverage against the requested analysis window, not the series span.

    A one-day series can have 100% internal coverage and still be unusable for
    a 180-day walk-forward. This check compares distinct bars in
    ``[start_ms, end_ms)`` with the bars the window requires.
    """
    limits = thresholds or QualityThresholds()
    result = CheckResult(name=name)
    step = timeframe_ms(timeframe)
    result.expected_bars = (end_ms - start_ms) // step
    if frame.empty:
        result.failures.append("no bars in the requested window")
        return result

    ordered = frame.sort_values("open_ts")
    in_window = ordered[
        (ordered["open_ts"] >= start_ms) & (ordered["open_ts"] < end_ms)
    ]
    result.rows = len(in_window)
    if result.rows:
        result.first_ts = int(in_window["open_ts"].iloc[0])
        result.last_ts = int(in_window["open_ts"].iloc[-1])
    result.coverage = (
        int(in_window["open_ts"].nunique()) / result.expected_bars
        if result.expected_bars
        else 0.0
    )
    if result.rows and result.first_ts is not None and result.first_ts > start_ms:
        result.failures.append(
            f"series starts {result.first_ts - start_ms} ms after the window"
        )
    if result.rows and result.last_ts is not None and result.last_ts < end_ms - step:
        result.failures.append(
            f"series ends {end_ms - step - result.last_ts} ms before the window"
        )
    if result.coverage < limits.min_coverage:
        result.failures.append(
            f"window coverage {result.coverage:.4%} below {limits.min_coverage:.2%}"
        )
    result.passed = not result.failures
    return result


def check_funding(
    frame: pd.DataFrame,
    *,
    name: str,
    interval_h: int,
) -> CheckResult:
    result = CheckResult(name=name)
    if frame.empty:
        result.failures.append("no funding data")
        return result
    ordered = frame.sort_values("funding_ts").reset_index(drop=True)
    result.rows = len(ordered)
    result.first_ts = int(ordered["funding_ts"].iloc[0])
    result.last_ts = int(ordered["funding_ts"].iloc[-1])

    # Hard-coding 8 h would overstate cost on 4 h contracts.
    interval_h = infer_funding_interval_h(ordered, default=interval_h)
    result.interval_h = interval_h
    step = interval_h * 3600 * 1000
    # Settlements are not always phase-aligned with the window edges, so round
    # instead of flooring: otherwise coverage can exceed 100%.
    result.expected_bars = int(round((result.last_ts - result.first_ts) / step)) + 1
    result.funding_expected = result.expected_bars
    # Distinct settlements, not rows: a repeated row used to stand in for a
    # settlement the venue never published, hiding the gap.
    settlements = int(ordered["funding_ts"].nunique())
    result.duplicates = int(ordered["funding_ts"].duplicated().sum())
    # Tolerate the venue skipping a settlement around a halt; count, do not fail.
    result.funding_missing = max(result.expected_bars - settlements, 0)
    result.coverage = settlements / result.expected_bars if result.expected_bars else 0.0
    if result.funding_missing > 1:
        result.failures.append(f"{result.funding_missing} missing settlements")
    if result.duplicates:
        result.failures.append(f"{result.duplicates} duplicate settlement timestamps")
    result.passed = not result.failures
    return result

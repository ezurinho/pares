"""Stability and calibration studies for the pair-selection funnel.

Two questions, both before spending on a walk-forward:

* **Stability.** Run the screening on every in-sample window, then measure how
  often each pair appears, how much neighbouring windows agree (Jaccard) and how
  sensitive the answer is to ``min_corr``/``q``/half-life. Four pairs in one
  window can be an artefact of that window; if neighbouring windows share
  nothing, the funnel is a random-pair generator.
* **Calibration.** Simulate panels with a common market factor but no
  cointegration and count how many pairs the full funnel lets through (the null),
  then plant a cointegrated pair with a known half-life and measure detection
  (the power). Independent random walks are not a valid null here: their
  correlation is ~0 and the pre-filter removes every pair before the tests run.

Everything is in-sample and daily, exactly like ``pares screen``; no parameter is
frozen and no OOS return is computed. The module is pure (no printing, no file
writes) so the CLI owns presentation and the tests can call it directly.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace
from datetime import datetime, timezone
from statistics import median

import numpy as np
import pandas as pd

from pares.stats.screen import (
    DAY_MS,
    PairPool,
    ScreenParams,
    ScreenResult,
    build_pair_pool,
    evaluate_pool,
)


def date_str(ts: int) -> str:
    return datetime.fromtimestamp(ts / 1000, timezone.utc).strftime("%Y-%m-%d")


def pair_key(a: str, b: str) -> tuple[str, str]:
    """Direction-free key, so a pair is the same pair in every window."""
    return (a, b) if a <= b else (b, a)


@dataclass(frozen=True, slots=True)
class WindowSpec:
    index: int
    start_ms: int
    end_ms: int

    @property
    def start(self) -> str:
        return date_str(self.start_ms)

    @property
    def end(self) -> str:
        return date_str(self.end_ms)


def window_specs(start_ms: int, *, windows: int, is_days: int, step_days: int) -> list[WindowSpec]:
    if windows < 1:
        raise ValueError("windows must be at least 1")
    if is_days < 30:
        raise ValueError("is_days must be at least 30")
    if step_days < 1:
        raise ValueError("step_days must be positive")
    return [
        WindowSpec(
            index=index,
            start_ms=start_ms + index * step_days * DAY_MS,
            end_ms=start_ms + index * step_days * DAY_MS + is_days * DAY_MS,
        )
        for index in range(windows)
    ]


def default_report_filename(
    venue: str,
    market: str,
    start: str,
    windows: int,
    *,
    universe_filter: bool,
) -> str:
    """Keep the filtered rerun away from the frozen pre-universe artifact."""
    suffix = "_universe" if universe_filter else ""
    return f"stability_{venue}_{market}_{start}_{windows}w{suffix}.json"


def slice_window(levels: pd.DataFrame, spec: WindowSpec) -> pd.DataFrame:
    # Un indice sin zona (CSV o parquet de otra fuente) no puede romper la
    # ventana: se compara en UTC, que es la zona de los cortes del spec.
    index = levels.index
    if isinstance(index, pd.DatetimeIndex) and index.tz is None:
        index = index.tz_localize("UTC")
    start = pd.Timestamp(spec.start_ms, unit="ms", tz="UTC")
    end = pd.Timestamp(spec.end_ms, unit="ms", tz="UTC")
    return levels[(index >= start) & (index < end)]


@dataclass(frozen=True, slots=True)
class WindowSelection:
    spec: WindowSpec
    result: ScreenResult
    passed: tuple[tuple[str, str], ...]
    tested: tuple[tuple[str, str], ...]
    universe: tuple[str, ...] = ()


def run_selections(
    levels: pd.DataFrame,
    params: ScreenParams,
    specs: Sequence[WindowSpec],
    *,
    universe: Sequence[str],
    universes: Sequence[Sequence[str]] | None = None,
    venue: str = "okx",
    market: str = "perp",
    corr_floor: float = 0.35,
    include_reverse: bool = False,
) -> tuple[list[WindowSelection], list[PairPool]]:
    """Fit and evaluate the funnel once per window; keep the pools for the grid."""
    if universes is not None and len(universes) != len(specs):
        raise ValueError("universes must have one entry per window")
    selections: list[WindowSelection] = []
    pools: list[PairPool] = []
    for index, spec in enumerate(specs):
        window_universe = tuple(universes[index]) if universes is not None else tuple(universe)
        if len(window_universe) < 2:
            raise ValueError(f"window {spec.index} ({spec.start}) has fewer than two symbols")
        missing = [symbol for symbol in window_universe if symbol not in levels.columns]
        if missing:
            raise ValueError(
                f"window {spec.index} ({spec.start}) has no levels for: {', '.join(missing)}"
            )
        window = slice_window(levels, spec)
        window = window.loc[:, list(window_universe)]
        if len(window) < params.min_obs:
            raise ValueError(
                f"window {spec.index} ({spec.start}) has {len(window)} rows, "
                f"fewer than min_obs={params.min_obs}"
            )
        pool = build_pair_pool(
            window,
            params,
            universe=window_universe,
            corr_floor=corr_floor,
            include_reverse=include_reverse or params.require_bidirectional,
        )
        result = evaluate_pool(
            pool,
            params,
            venue=venue,
            market=market,
            start_ms=spec.start_ms,
            end_ms=spec.end_ms,
            days=len(window),
            obs=len(window),
        )
        selections.append(
            WindowSelection(
                spec=spec,
                result=result,
                passed=tuple(pair_key(pair.a, pair.b) for pair in result.shortlist),
                tested=tuple(pair_key(pair.a, pair.b) for pair in result.pairs),
                universe=window_universe,
            )
        )
        pools.append(pool)
    return selections, pools


@dataclass(frozen=True, slots=True)
class PairPersistence:
    a: str
    b: str
    windows_passed: int
    windows_tested: int
    windows_total: int
    first_window: int
    last_window: int
    first_date: str
    last_date: str
    median_half_life_days: float
    median_q: float
    median_beta: float

    @property
    def fraction(self) -> float:
        return self.windows_passed / self.windows_total if self.windows_total else 0.0

    @property
    def fraction_tested(self) -> float:
        return self.windows_passed / self.windows_tested if self.windows_tested else 0.0


def persistence(
    selections: Sequence[WindowSelection], *, windows_total: int | None = None
) -> list[PairPersistence]:
    """How often each pair passes, among the pairs that pass at least once."""
    total = windows_total if windows_total is not None else len(selections)
    passes: dict[tuple[str, str], list[tuple[int, object]]] = {}
    tested: Counter[tuple[str, str]] = Counter()
    for selection in selections:
        tested.update(selection.tested)
        for pair in selection.result.shortlist:
            passes.setdefault(pair_key(pair.a, pair.b), []).append((selection.spec.index, pair))

    rows: list[PairPersistence] = []
    for key, hits in passes.items():
        windows_seen = [index for index, _ in hits]
        first_pair = hits[0][1]
        a, b = first_pair.a, first_pair.b
        half_lives = [pair.half_life_days for _, pair in hits if np.isfinite(pair.half_life_days)]
        rows.append(
            PairPersistence(
                a=a,
                b=b,
                windows_passed=len(hits),
                windows_tested=int(tested[key]),
                windows_total=total,
                first_window=min(windows_seen),
                last_window=max(windows_seen),
                first_date=next(s.spec.start for s in selections if s.spec.index == min(windows_seen)),
                last_date=next(s.spec.start for s in selections if s.spec.index == max(windows_seen)),
                median_half_life_days=float(np.median(half_lives)) if half_lives else float("nan"),
                median_q=float(np.median([pair.q for _, pair in hits])),
                median_beta=float(np.median([pair.beta for _, pair in hits])),
            )
        )
    rows.sort(key=lambda row: (-row.windows_passed, row.median_q, row.a, row.b))
    return rows


def jaccard(a: set[tuple[str, str]], b: set[tuple[str, str]]) -> float:
    """1.0 for two empty sets: identical (empty) selections agree perfectly."""
    union = a | b
    if not union:
        return 1.0
    return len(a & b) / len(union)


@dataclass(frozen=True, slots=True)
class AdjacentJaccard:
    left_window: int
    right_window: int
    left_date: str
    right_date: str
    left_size: int
    right_size: int
    intersection: int
    value: float


def adjacent_jaccard(selections: Sequence[WindowSelection]) -> list[AdjacentJaccard]:
    rows: list[AdjacentJaccard] = []
    for left, right in zip(selections, selections[1:], strict=False):
        a, b = set(left.passed), set(right.passed)
        rows.append(
            AdjacentJaccard(
                left_window=left.spec.index,
                right_window=right.spec.index,
                left_date=left.spec.start,
                right_date=right.spec.start,
                left_size=len(a),
                right_size=len(b),
                intersection=len(a & b),
                value=jaccard(a, b),
            )
        )
    return rows


def jaccard_summary(values: Sequence[float]) -> str:
    """Linea de la CLI con media y mediana real, no la de arriba."""
    return (
        f"media {sum(values) / len(values):.2f} · mediana {median(values):.2f} · "
        f"mín {min(values):.2f} · máx {max(values):.2f}"
    )


def jaccard_by_lag(
    selections: Sequence[WindowSelection], *, max_lag: int = 10, skip_empty: bool = False
) -> dict[int, float]:
    """Mean Jaccard between windows separated by ``lag`` steps.

    ``skip_empty`` drops pairs where either window has an empty selection.
    Counting empty–empty as 1.0 is defensible as agreement, but it dominates a
    study where most windows are empty; both views belong in the report.
    """
    result: dict[int, float] = {}
    sets = [set(selection.passed) for selection in selections]
    for lag in range(1, max_lag + 1):
        values = [
            jaccard(sets[index], sets[index + lag])
            for index in range(len(sets) - lag)
            if not skip_empty or (sets[index] and sets[index + lag])
        ]
        if values:
            result[lag] = float(np.mean(values))
    return result


@dataclass(frozen=True, slots=True)
class GridPoint:
    min_corr: float
    fdr_q: float
    max_half_life_days: float

    @property
    def label(self) -> str:
        return f"ρ≥{self.min_corr:.1f} · q≤{self.fdr_q:.2f} · HL≤{self.max_half_life_days:.0f}d"


@dataclass(frozen=True, slots=True)
class SensitivityRun:
    point: GridPoint
    passed_per_window: tuple[int, ...]
    distinct_pairs: int
    target_windows: dict[str, int]

    @property
    def mean_passed(self) -> float:
        return float(np.mean(self.passed_per_window)) if self.passed_per_window else 0.0


def sensitivity_grid(
    pools: Sequence[PairPool],
    specs: Sequence[WindowSpec],
    base: ScreenParams,
    *,
    min_corrs: Sequence[float] = (0.4, 0.5, 0.6),
    qs: Sequence[float] = (0.05, 0.10, 0.20),
    max_half_lives: Sequence[float] = (3.0, 5.0, 8.0),
    targets: Sequence[tuple[str, str]] = (),
) -> list[SensitivityRun]:
    """Re-evaluate the same fits under every threshold combination."""
    target_keys = {pair_key(a, b): f"{a}–{b}" for a, b in targets}
    runs: list[SensitivityRun] = []
    for min_corr in min_corrs:
        for q in qs:
            for max_hl in max_half_lives:
                point = GridPoint(min_corr=min_corr, fdr_q=q, max_half_life_days=max_hl)
                params = replace(
                    base,
                    min_corr=min_corr,
                    fdr_q=q,
                    max_half_life_days=max_hl,
                    # The grid is an explicit sensitivity study, not the
                    # operational gate: it may explore above the configured
                    # ceiling. The CLI gate still validates max <= ceiling.
                    adf_kpss_ceiling_days=max(max_hl, base.adf_kpss_ceiling_days),
                )
                counts: Counter[tuple[str, str]] = Counter()
                per_window: list[int] = []
                for pool, spec in zip(pools, specs, strict=True):
                    result = evaluate_pool(
                        pool,
                        params,
                        start_ms=spec.start_ms,
                        end_ms=spec.end_ms,
                        days=spec.end_ms // DAY_MS - spec.start_ms // DAY_MS,
                        lazy_stationarity=True,
                    )
                    keys = {pair_key(pair.a, pair.b) for pair in result.shortlist}
                    counts.update(keys)
                    per_window.append(len(keys))
                runs.append(
                    SensitivityRun(
                        point=point,
                        passed_per_window=tuple(per_window),
                        distinct_pairs=len(counts),
                        target_windows={
                            label: counts.get(key, 0) for key, label in target_keys.items()
                        },
                    )
                )
    return runs


@dataclass(frozen=True, slots=True)
class FactorModel:
    symbols: tuple[str, ...]
    alpha: np.ndarray
    loadings: np.ndarray
    factor: np.ndarray
    residuals: np.ndarray


def fit_factor_model(levels: pd.DataFrame) -> FactorModel:
    """One-factor model of daily log returns, fitted to the real panel.

    The factor is the equal-weighted cross-section (a market proxy), the
    loadings are per-symbol OLS slopes and the residuals keep the cross-sectional
    dependence that a diagonal model would throw away.
    """
    frame = levels.replace([np.inf, -np.inf], np.nan).dropna(how="any")
    if len(frame) < 60:
        raise ValueError("factor model needs at least 60 complete daily closes")
    symbols = tuple(str(column) for column in frame.columns)
    returns = np.log(frame.to_numpy(dtype=float))
    returns = np.diff(returns, axis=0)
    if not np.all(np.isfinite(returns)):
        raise ValueError("factor model received non-finite returns")
    factor = returns.mean(axis=1)
    design = np.column_stack([np.ones(len(factor)), factor])
    coefficients, *_ = np.linalg.lstsq(design, returns, rcond=None)
    fitted = design @ coefficients
    return FactorModel(
        symbols=symbols,
        alpha=coefficients[0],
        loadings=coefficients[1],
        factor=factor,
        residuals=returns - fitted,
    )


def _block_indices(rng: np.random.Generator, n: int, days: int, block: int) -> np.ndarray:
    if n < block:
        raise ValueError("factor history is shorter than the bootstrap block")
    starts = rng.integers(0, n - block + 1, size=int(np.ceil(days / block)))
    indices = np.concatenate([np.arange(start, start + block) for start in starts])
    return indices[:days]


def simulate_factor_panel(
    model: FactorModel,
    rng: np.random.Generator,
    *,
    days: int = 180,
    block: int = 10,
    start_price: float = 100.0,
) -> pd.DataFrame:
    """A random-walk panel with the real cross-section's factor structure.

    Returns are bootstrapped in blocks with the *same* time indices for the
    factor and every residual, so contemporaneous correlation survives. Prices
    are cumulative sums: every series is I(1) and no linear combination is
    stationary by construction.
    """
    indices = _block_indices(rng, len(model.factor), days, block)
    factor = model.factor[indices]
    residuals = model.residuals[indices]
    returns = model.alpha + factor[:, None] * model.loadings + residuals
    log_prices = np.log(start_price) + np.cumsum(returns, axis=0)
    index = pd.date_range("2000-01-01", periods=days, freq="D", tz="UTC")
    return pd.DataFrame(np.exp(log_prices), index=index, columns=list(model.symbols))


def _screen_panel(panel: pd.DataFrame, params: ScreenParams) -> ScreenResult:
    pool = build_pair_pool(
        panel,
        params,
        universe=list(panel.columns),
        corr_floor=params.min_corr,
        include_reverse=params.require_bidirectional,
    )
    return evaluate_pool(
        pool,
        params,
        days=len(panel),
        obs=len(panel),
        lazy_stationarity=True,
    )


@dataclass(frozen=True, slots=True)
class NullResult:
    reps: int
    panels_with_pass: int
    passed_total: int
    mean_pairs_corr: float
    mean_pairs_tested: float
    mean_eg_pass: float
    mean_fdr_pass: float
    mean_ou_pass: float
    mean_passed: float
    pair_counts: dict[str, int]
    panel_passed: tuple[int, ...]
    pass_q: tuple[float, ...] = ()
    panel_q06: tuple[int, ...] = ()


def null_calibration(
    model: FactorModel,
    params: ScreenParams,
    *,
    reps: int = 200,
    days: int = 180,
    seed: int = 7,
    block: int = 10,
    on_rep: Callable[[int, int], None] | None = None,
) -> NullResult:
    """Run the full funnel on panels with a common factor and no cointegration."""
    rng = np.random.default_rng(seed)
    pair_counts: Counter[str] = Counter()
    panel_passed: list[int] = []
    pass_q: list[float] = []
    panel_q06: list[int] = []
    totals = Counter()
    panels_with_pass = 0
    for rep in range(reps):
        panel = simulate_factor_panel(model, rng, days=days, block=block)
        result = _screen_panel(panel, params)
        passed = result.shortlist
        if passed:
            panels_with_pass += 1
        panel_passed.append(result.passed)
        for pair in passed:
            pair_counts[f"{pair.a}–{pair.b}"] += 1
            pass_q.append(pair.q)
        panel_q06.append(sum(1 for pair in passed if pair.q <= 0.06))
        totals["pairs_corr"] += result.pairs_corr
        totals["pairs_tested"] += result.pairs_tested
        totals["eg_pass"] += result.eg_pass
        totals["fdr_pass"] += result.fdr_pass
        totals["ou_pass"] += result.ou_pass
        totals["passed"] += result.passed
        if on_rep is not None:
            on_rep(rep + 1, reps)
    divisor = max(reps, 1)
    return NullResult(
        reps=reps,
        panels_with_pass=panels_with_pass,
        passed_total=int(totals["passed"]),
        mean_pairs_corr=totals["pairs_corr"] / divisor,
        mean_pairs_tested=totals["pairs_tested"] / divisor,
        mean_eg_pass=totals["eg_pass"] / divisor,
        mean_fdr_pass=totals["fdr_pass"] / divisor,
        mean_ou_pass=totals["ou_pass"] / divisor,
        mean_passed=totals["passed"] / divisor,
        pair_counts=dict(pair_counts),
        panel_passed=tuple(panel_passed),
        pass_q=tuple(pass_q),
        panel_q06=tuple(panel_q06),
    )


def independent_walk_placebo(
    symbols: Sequence[str],
    params: ScreenParams,
    *,
    reps: int = 20,
    days: int = 180,
    seed: int = 11,
) -> NullResult:
    """The invalid null, kept as a check: independent walks must die at the filter."""
    rng = np.random.default_rng(seed)
    totals = Counter()
    panels_with_pass = 0
    panel_passed: list[int] = []
    for _ in range(reps):
        returns = rng.normal(0.0, 0.03, size=(days, len(symbols)))
        panel = pd.DataFrame(
            np.exp(np.log(100.0) + np.cumsum(returns, axis=0)),
            index=pd.date_range("2000-01-01", periods=days, freq="D", tz="UTC"),
            columns=list(symbols),
        )
        result = _screen_panel(panel, params)
        panels_with_pass += int(result.passed > 0)
        panel_passed.append(result.passed)
        totals["pairs_corr"] += result.pairs_corr
        totals["pairs_tested"] += result.pairs_tested
        totals["passed"] += result.passed
    divisor = max(reps, 1)
    return NullResult(
        reps=reps,
        panels_with_pass=panels_with_pass,
        passed_total=int(totals["passed"]),
        mean_pairs_corr=totals["pairs_corr"] / divisor,
        mean_pairs_tested=totals["pairs_tested"] / divisor,
        mean_eg_pass=0.0,
        mean_fdr_pass=0.0,
        mean_ou_pass=0.0,
        mean_passed=totals["passed"] / divisor,
        pair_counts={},
        panel_passed=tuple(panel_passed),
    )


def simulate_cointegrated_panel(
    model: FactorModel,
    rng: np.random.Generator,
    *,
    pair: tuple[str, str],
    half_life_days: float,
    spread_sd: float = 0.03,
    beta: float = 1.0,
    days: int = 180,
    block: int = 10,
) -> pd.DataFrame:
    """A factor panel with one planted pair whose spread is AR(1).

    ``y = beta * x + s`` exactly, so the traded spread is the stationary AR(1)
    and the only question is whether the funnel can see it at this sample size.
    """
    if half_life_days <= 0:
        raise ValueError("half_life_days must be positive")
    if not 0.0 < spread_sd:
        raise ValueError("spread_sd must be positive")
    left, right = pair
    if left not in model.symbols or right not in model.symbols:
        raise ValueError(f"pair {left}/{right} is not in the factor model")
    panel = simulate_factor_panel(model, rng, days=days, block=block)
    phi = 0.5 ** (1.0 / half_life_days)
    shocks = rng.normal(0.0, spread_sd * np.sqrt(1.0 - phi * phi), size=days)
    spread = np.empty(days)
    spread[0] = rng.normal(0.0, spread_sd)
    for index in range(1, days):
        spread[index] = phi * spread[index - 1] + shocks[index]
    x = np.log(panel[left].to_numpy())
    panel[right] = np.exp(beta * x + spread)
    return panel


@dataclass(frozen=True, slots=True)
class PowerPoint:
    half_life_days: float
    reps: int
    corr_pass: int
    eg_pass: int
    q_pass: int
    ou_pass: int
    stat_pass: int
    detected: int
    median_half_life_estimate: float
    median_q: float

    @property
    def rate(self) -> float:
        return self.detected / self.reps if self.reps else 0.0

    @property
    def ci_low(self) -> float:
        return wilson_interval(self.detected, self.reps)[0]

    @property
    def ci_high(self) -> float:
        return wilson_interval(self.detected, self.reps)[1]


def wilson_interval(successes: int, total: int, z: float = 1.959963984540054) -> tuple[float, float]:
    if total <= 0:
        return (0.0, 1.0)
    p = successes / total
    denominator = 1.0 + z * z / total
    centre = (p + z * z / (2 * total)) / denominator
    margin = z * np.sqrt(p * (1 - p) / total + z * z / (4 * total * total)) / denominator
    return (float(max(0.0, centre - margin)), float(min(1.0, centre + margin)))


def power_curve(
    model: FactorModel,
    params: ScreenParams,
    *,
    pair: tuple[str, str],
    half_lives: Sequence[float] = (1.0, 2.0, 4.0, 8.0, 15.0, 30.0),
    reps: int = 40,
    days: int = 180,
    spread_sd: float = 0.03,
    seed: int = 23,
    on_rep: Callable[[int, int], None] | None = None,
) -> list[PowerPoint]:
    """Detection rate of a planted pair as its half-life lengthens."""
    rng = np.random.default_rng(seed)
    points: list[PowerPoint] = []
    key = pair_key(*pair)
    total_reps = max(1, len(half_lives) * reps)
    done = 0
    for half_life in half_lives:
        counts = Counter()
        estimates: list[float] = []
        qs: list[float] = []
        for _ in range(reps):
            panel = simulate_cointegrated_panel(
                model,
                rng,
                pair=pair,
                half_life_days=half_life,
                spread_sd=spread_sd,
                days=days,
            )
            result = _screen_panel(panel, params)
            candidate = next(
                (row for row in result.pairs if pair_key(row.a, row.b) == key),
                None,
            )
            if candidate is None:
                counts["no_corr"] += 1
            else:
                counts["corr"] += 1
                counts["eg"] += int(candidate.eg_p <= params.eg_alpha)
                q_ok = candidate.q <= params.fdr_q
                ou_ok = (
                    q_ok
                    and candidate.phi_tstat <= params.min_phi_tstat
                    and params.min_half_life_days
                    <= candidate.half_life_days
                    <= params.max_half_life_days
                )
                counts["q"] += int(q_ok)
                counts["ou"] += int(ou_ok)
                counts["stat"] += int(
                    ou_ok
                    and candidate.adf_p < params.adf_alpha
                    and candidate.kpss_p > params.kpss_alpha
                )
                counts["detected"] += int(candidate.passed)
                if np.isfinite(candidate.half_life_days):
                    estimates.append(candidate.half_life_days)
                qs.append(candidate.q)
            done += 1
            if on_rep is not None:
                on_rep(done, total_reps)
        points.append(
            PowerPoint(
                half_life_days=half_life,
                reps=reps,
                corr_pass=counts["corr"],
                eg_pass=counts["eg"],
                q_pass=counts["q"],
                ou_pass=counts["ou"],
                stat_pass=counts["stat"],
                detected=counts["detected"],
                median_half_life_estimate=float(np.median(estimates)) if estimates else float("nan"),
                median_q=float(np.median(qs)) if qs else float("nan"),
            )
        )
    return points


@dataclass(frozen=True, slots=True)
class WalkForwardPower:
    windows: int
    oos_days: int
    years: float
    ci_half_width: float
    points: tuple[tuple[float, float], ...]
    min_sharpe_80: float | None
    windows_for_sharpe: dict[str, int]


def walkforward_power(
    *,
    windows: int = 41,
    oos_days: int = 30,
    sharpes: Sequence[float] = (
        0.0,
        0.25,
        0.5,
        0.75,
        1.0,
        1.25,
        1.5,
        2.0,
        2.5,
        3.0,
        3.5,
        4.0,
    ),
    reps: int = 4000,
    seed: int = 31,
) -> WalkForwardPower:
    """Power of a one-sample test on the 41 non-overlapping OOS windows.

    The unit is the window return; the true annualized Sharpe fixes the window
    mean relative to its volatility. This assumes iid windows, so it is an upper
    bound on power: correlated windows or fewer effective bets only widen the
    interval.
    """
    from scipy import stats

    if windows < 2:
        raise ValueError("walkforward_power needs at least 2 windows")
    rng = np.random.default_rng(seed)
    years = windows * oos_days / 365.0
    mu = np.asarray(sharpes) * np.sqrt(oos_days / 365.0)
    points: list[tuple[float, float]] = []
    threshold = stats.t.ppf(0.975, df=windows - 1)
    for sharpe, mean in zip(sharpes, mu, strict=True):
        sample = rng.normal(mean, 1.0, size=(reps, windows))
        tstat = sample.mean(axis=1) / (sample.std(axis=1, ddof=1) / np.sqrt(windows))
        power = float(np.mean(np.abs(tstat) > threshold))
        points.append((float(sharpe), power))

    min_sharpe: float | None = None
    for (left_sr, left_power), (right_sr, right_power) in zip(
        points, points[1:], strict=False
    ):
        if left_power < 0.8 <= right_power:
            span = right_power - left_power
            min_sharpe = left_sr + (0.8 - left_power) / span * (right_sr - left_sr)
            break

    windows_for = {}
    for target in (0.5, 1.0, 1.5):
        ncp = stats.t.ppf(0.975, df=10_000) + stats.t.ppf(0.80, df=10_000)
        needed = int(np.ceil((ncp / target) ** 2 * 365.0 / oos_days))
        windows_for[f"{target:.1f}"] = needed
    return WalkForwardPower(
        windows=windows,
        oos_days=oos_days,
        years=years,
        ci_half_width=float(stats.t.ppf(0.975, df=windows - 1) / np.sqrt(years)),
        points=tuple(points),
        min_sharpe_80=min_sharpe,
        windows_for_sharpe=windows_for,
    )


# One owner for the sentence the report and the CLI both show: two copies would
# drift, and the copy that drifts is the one that lies.
STABILITY_SCOPE = (
    "Screening in-sample repetido en cada ventana. No hay OOS ni costes: los "
    "umbrales son los mismos en cada ventana IS, pero no se congelan IS→OOS "
    "(esa ventana independiente sigue planificada). Mide si la selección es "
    "estable, no si hay edge."
)


def render_markdown(payload: dict) -> str:
    """Human-readable report from the payload the CLI writes as JSON."""
    meta = payload["meta"]
    params = payload["params"]
    lines: list[str] = []
    add = lines.append

    add(f"# Estabilidad de la selección — {meta['start']} + {meta['windows']} ventanas")
    add("")
    evidence = meta.get("evidence") or {}
    git = evidence.get("git") or {}
    provenance = f"commit `{meta['commit']}`"
    if git.get("dirty"):
        provenance += " + cambios locales"
    if evidence.get("run_id"):
        provenance += f" · run `{evidence['run_id']}`"
    add(
        f"*Generado {meta['generated']} · {provenance} · "
        f"{meta['venue']}/{meta['market']} · IS {meta['is_days']} d, paso {meta['step_days']} d*"
    )
    add("")
    add(STABILITY_SCOPE)
    add("")
    add("## Parámetros")
    add("")
    add("| Parámetro | Valor |")
    add("|---|---:|")
    for key in (
        "min_corr",
        "min_obs",
        "eg_alpha",
        "fdr_q",
        "min_half_life_days",
        "max_half_life_days",
        "min_phi_tstat",
        "max_beta_divergence",
        "adf_alpha",
        "kpss_alpha",
    ):
        value = params[key]
        add(f"| `{key}` | {value:.4g} |" if isinstance(value, float) else f"| `{key}` | {value} |")
    add("")
    universe_filter = bool(meta.get("universe_filter", False))
    if universe_filter:
        union = meta.get("universe_union", meta["symbols"])
        add(
            f"Universo declarado: {len(meta['symbols'])} símbolos "
            f"({', '.join(meta['symbols'])}); filtro de listado/ADV por ventana: sí. "
            f"Unión efectiva: {len(union)} símbolos ({', '.join(union)})."
            + (f"; excluidos: {', '.join(meta['excluded'])}" if meta["excluded"] else "")
        )
    else:
        add(
            f"Universo: {len(meta['symbols'])} símbolos "
            f"({', '.join(meta['symbols'])})"
            + (f"; excluidos: {', '.join(meta['excluded'])}" if meta["excluded"] else "")
            + "."
        )
    add("")
    if meta.get("command"):
        add("## Reproducción")
        add("")
        add("```bash")
        add(meta["command"])
        add("```")
        add("")
        add(
            f"Semilla {meta.get('seed')} · placebo {meta.get('placebo_seed', '—')} · "
            f"potencia {meta.get('power_seed', '—')} · nulo {meta.get('null_reps')} reps · "
            f"potencia {meta.get('power_reps')} reps · placebo {meta.get('placebo_reps')} · "
            f"bloque del bootstrap {meta.get('block')} · grilla {meta.get('grid')}."
        )
        add("")

    add("## Por ventana")
    add("")
    counts = [row["passed"] for row in payload["windows"]]
    empty = sum(1 for value in counts if value == 0)
    add(
        f"{len(counts)} ventanas · media {sum(counts) / len(counts):.2f} pares · "
        f"mediana {sorted(counts)[len(counts) // 2]:.0f} · máx {max(counts)} · "
        f"{empty} vacías."
    )
    add("")
    add("| # | Inicio | Símbolos | ρ | EG | BH | OU | ADF/KPSS | Pasan |")
    add("|---:|---|---:|---:|---:|---:|---:|---:|---:|")
    for row in payload["windows"]:
        add(
            f"| {row['index']} | {row['start']} | {row['symbols']} | {row['pairs_corr']} | "
            f"{row['eg_pass']} | {row['fdr_pass']} | {row['ou_pass']} | "
            f"{row['stationarity_pass']} | **{row['passed']}** |"
        )
    add("")

    add("## Persistencia")
    add("")
    add(
        "Un par cuenta como presente si pasa el embudo completo en esa ventana. "
        "`tested` es en cuántas ventanas llegó a la familia de tests (ρ ≥ min_corr)."
    )
    add("")
    add("| Par | Ventanas | % 41 | Tested | % tested | HL mediana | q mediana | β mediana | Primera | Última |")
    add("|---|---:|---:|---:|---:|---:|---:|---:|---|---|")
    if not payload["persistence"]:
        add("| — | 0 | 0 % | — | — | — | — | — | — | — |")
    for row in payload["persistence"]:
        tested_fraction = row.get("fraction_tested", 0.0)
        add(
            f"| {row['pair']} | {row['windows']} | {row['fraction']:.0%} | {row['tested']} | "
            f"{tested_fraction:.0%} | "
            f"{row['median_hl']:.1f} d | {row['median_q']:.3f} | {row['median_beta']:.2f} | "
            f"{row['first']} | {row['last']} |"
        )
    add("")
    summary = payload.get("persistence_summary")
    if summary:
        add(
            f"Pasaron **{summary['passed']} de {summary['possible']}** pares testeados; "
            f"{summary['never']} no pasaron. La unión de símbolos da "
            f"{summary.get('union_pairs', summary['possible'])} combinaciones y "
            f"{summary.get('untested', 0)} nunca entraron a la familia de tests "
            f"(lista completa al final)."
        )
        add("")

    add("## Jaccard entre ventanas")
    add("")
    jac = payload["jaccard"]
    add(
        "Incluyendo ventanas vacías (vacío–vacío cuenta como 1): "
        f"media {jac['mean']:.2f}, mediana {jac['median']:.2f}, "
        f"mín {jac['min']:.2f}, máx {jac['max']:.2f}."
    )
    add("")
    nonempty = jac.get("nonempty", {})
    if nonempty:
        add(
            f"Solo pares de ventanas ambas no vacías ({nonempty['n']}): "
            f"media {nonempty['mean']:.2f}, mediana {nonempty['median']:.2f}, "
            f"mín {nonempty['min']:.2f}, máx {nonempty['max']:.2f}."
        )
        add("")
    add("| Lag (ventanas) | Jaccard medio (con vacíos) | Jaccard medio (sin vacíos) |")
    add("|---:|---:|---:|")
    for lag, value in jac["by_lag"].items():
        other = jac.get("by_lag_nonempty", {}).get(str(lag), jac.get("by_lag_nonempty", {}).get(lag))
        add(f"| {lag} | {value:.2f} | {other:.2f} |" if other is not None else f"| {lag} | {value:.2f} | — |")
    add("")

    add("## Sensibilidad a los umbrales")
    add("")
    if payload["sensitivity"]:
        add("| Grilla | Pares/ventana | Distintos | " + " | ".join(payload["targets"]) + " |")
        add("|---|---:|---:|" + "---:|" * len(payload["targets"]))
        for row in payload["sensitivity"]:
            targets = " | ".join(str(row["targets"].get(name, 0)) for name in payload["targets"])
            add(
                f"| {row['label']} | {row['mean_passed']:.2f} | {row['distinct_pairs']} | {targets} |"
            )
        add("")
        add("Cada celda de la derecha es en cuántas de las ventanas aparece ese par con esa grilla.")
        add("")
    else:
        add("No se corrió la grilla.")
        add("")

    add("## Nulo con factor común")
    add("")
    null = payload.get("null")
    if null:
        add(
            f"{null['reps']} paneles sintéticos con factor de mercado y sin cointegración. "
            f"Paneles con al menos un pase: **{null['panels_with_pass']}** "
            f"({null['panels_with_pass'] / null['reps']:.1%}). "
            f"Pases totales: **{null['passed_total']}**."
        )
        add("")
        add("| Etapa | Media por panel |")
        add("|---|---:|")
        add(f"| Pares con ρ ≥ umbral | {null['mean_pairs_corr']:.1f} |")
        add(f"| EG p ≤ 0,05 | {null['mean_eg_pass']:.2f} |")
        add(f"| q(BH) ≤ 0,10 | {null['mean_fdr_pass']:.2f} |")
        add(f"| Pasan OU | {null['mean_ou_pass']:.2f} |")
        add(f"| Pasan todo | {null['mean_passed']:.3f} |")
        add("")
        pass_q = null.get("pass_q") or []
        if pass_q:
            add(
                f"De los {len(pass_q)} pases, {sum(1 for q in pass_q if q <= 0.02)} "
                f"tienen q ≤ 0,02 y {sum(1 for q in pass_q if q <= 0.06)} q ≤ 0,06: "
                "el nulo también produce pases con q chico, no solo al borde del 0,10."
            )
            add("")
        panel_counts = Counter(null.get("panel_passed", []))
        if panel_counts:
            add("| Pares que pasan en un panel | Paneles |")
            add("|---:|---:|")
            for passed, panels in sorted(panel_counts.items()):
                add(f"| {passed} | {panels} |")
            add("")
            at_least_four = sum(
                panels for passed, panels in panel_counts.items() if passed >= 4
            )
            add(
                f"Paneles con 4 o más pares: **{at_least_four}/{null['reps']}** "
                f"({at_least_four / null['reps']:.0%})."
            )
            add("")
        panel_q06 = null.get("panel_q06") or []
        if panel_q06:
            strict = sum(1 for count in panel_q06 if count >= 4)
            add(
                f"Paneles con 4 o más pases y todos con q ≤ 0,06: **{strict}/{null['reps']}**."
            )
            add("")
        if null["pair_counts"]:
            ranked = sorted(null["pair_counts"].items(), key=lambda item: (-item[1], item[0]))
            add("Pares que aparecieron (top 10): " + ", ".join(
                f"{name} ×{count}" for name, count in ranked[:10]
            ) + f". En total, {len(ranked)} pares distintos.")
            add("")
        placebo = payload.get("placebo")
        if placebo:
            add(
                f"Placebo con caminatas independientes: {placebo['mean_pairs_corr']:.1f} pares "
                f"pasan el filtro de correlación y {placebo['passed_total']} el embudo. "
                "Confirma que ese nulo sería vacuo: el pre-filtro lo elimina antes de testear."
            )
            add("")
    else:
        add("No se corrió (usar `--null-reps`).")
        add("")

    add("## Potencia")
    add("")
    if payload["power"]:
        add(
            "Par plantado como `y = β·x + s`, con `s` AR(1) de half-life conocido. "
            "Cada fila es la tasa de detección sobre las repeticiones indicadas."
        )
        add("")
        add(
            "La curva es una cota inferior genérica (β=1, σ del spread 3 %), no la "
            "potencia exacta de cada par del baseline."
        )
        add("")
        add("| HL plantado | Reps | ρ | EG | BH | OU | ADF/KPSS | Detectado | IC 95 % | HL estimada |")
        add("|---:|---:|---:|---:|---:|---:|---:|---:|---|---:|")
        for row in payload["power"]:
            add(
                f"| {row['half_life']:.0f} d | {row['reps']} | {row['corr_pass']} | "
                f"{row['eg_pass']} | {row['q_pass']} | {row['ou_pass']} | {row['stat_pass']} | "
                f"**{row['detected']} ({row['rate']:.0%})** | "
                f"{row['ci_low']:.0%}–{row['ci_high']:.0%} | {row['median_half_life']:.1f} d |"
            )
        add("")
    else:
        add("No se corrió (usar `--power-reps`).")
        add("")

    add("## Potencia del walk-forward")
    add("")
    wf = payload["wf_power"]
    planned = wf.get("planned")
    effective = wf.get("effective", True)
    if effective:
        add(
            f"**{wf['windows']} ventanas activas** (con al menos un par; es un techo, no "
            f"ventanas que necesariamente operan) de {wf['planned_windows']} planificadas, "
            f"{wf['oos_days']} d cada una = "
            f"{wf['years']:.2f} años. El IC 95 % del Sharpe anualizado, bajo ventanas iid, "
            f"es ±{wf['ci_half_width']:.2f}."
        )
        add("")
    else:
        add(
            f"Solo **{wf['windows']} ventana(s) con selección**: insuficientes para "
            f"estimar potencia efectiva. Se muestra el escenario con "
            f"{wf['planned_windows']} planificadas: {wf['years']:.2f} años, IC 95 % "
            f"±{wf['ci_half_width']:.2f}."
        )
        add("")
    if planned and effective:
        add(
            f"Con las {planned['windows']} planificadas el IC sería "
            f"±{planned['ci_half_width']:.2f}; ese número es un mejor caso, no el que "
            "va a tener el walk-forward con las ventanas vacías."
        )
        add("")
    elif not effective:
        add("Tabla: escenario planificado, no potencia efectiva.")
        add("")
    add("| Sharpe anualizado verdadero | Potencia al 5 % |")
    add("|---:|---:|")
    for sharpe, power in wf["points"]:
        add(f"| {sharpe:.2f} | {power:.0%} |")
    add("")
    if wf["min_sharpe_80"] is not None:
        add(f"Sharpe mínimo detectable al 80 %: **{wf['min_sharpe_80']:.2f}**.")
        add("")
    add("Ventanas activas necesarias al 80 % de potencia: " + ", ".join(
        f"SR {sr} → {count}" for sr, count in wf["windows_for_sharpe"].items()
    ) + ".")
    add("")

    add("## Veredicto")
    add("")
    add(payload["verdict"])
    add("")
    never_pairs = payload.get("never_pairs") or []
    if never_pairs:
        add("## Apéndice: pares que nunca pasaron")
        add("")
        add(", ".join(never_pairs) + ".")
        add("")
    untested_pairs = payload.get("untested_pairs") or []
    if untested_pairs:
        add("## Apéndice: combinaciones sin test")
        add("")
        add(
            "Combinaciones de la unión que nunca coincidieron en una ventana con "
            "correlación suficiente y por eso no entraron a la familia de tests: "
            + ", ".join(untested_pairs) + "."
        )
        add("")

    add("## Límites")
    add("")
    universe_limit = (
        "- El filtro de universo se aplica al inicio de cada ventana IS (listado, ADV "
        "y spot+perp); la unión de símbolos puede variar entre ventanas.\n"
        if universe_filter
        else (
            "- El universo está fijo a los símbolos indicados; no aplica la regla de "
            "listado/ADV por ventana.\n"
        )
    )
    add(
        "- Es in-sample y diario: no dice si hay edge, dice si la selección es estable.\n"
        + universe_limit
        + "- El nulo y la potencia usan un modelo de factores ajustado a toda la historia; "
        "es calibración del embudo, no una señal operable.\n"
        "- La curva de potencia usa un par plantado con β=1 y σ del spread de 3 %; no es "
        "la potencia exacta de cada par del baseline, es una curva de detección.\n"
        "- El Jaccard con vacíos cuenta vacío–vacío como 1: esa media no es acuerdo de "
        "selección; la media entre vecinas no vacías se reporta arriba.\n"
        "- `fraction` usa las ventanas planificadas (incluye las vacías); `fraction_tested` "
        "usa solo las ventanas en que el par llegó a la familia de tests.\n"
        "- Esta corrida es una repetición explícita fuera del pre-registro de autopsia: "
        "no reemplaza sus inputs congelados ni alimenta D1–D5.\n"
        f"- La potencia del walk-forward usa las ventanas con selección ({wf['windows']}), "
        "no las 41 planificadas. Son un techo: cuenta ventanas con al menos un par, no "
        "ventanas que necesariamente operan; si un par no alcanza z=2 en su OOS, hay menos "
        "y el mínimo detectable es aún más alto. Asume ventanas iid."
    )
    add("")
    return "\n".join(lines)

"""In-sample pair screening for one window (Phase 2, first step).

Follows the design (§7.1): daily-return correlation pre-filter, Engle-Granger on
log prices, the Dickey-Fuller form of the OU fit on the spread (so the t-stat is
negative for a reverting spread) and Benjamini-Hochberg across every pair that
was actually tested. The window is read once and nothing after its end is used;
the walk-forward is a later step, so no parameter is frozen here yet.

The funnel is split in two on purpose. ``build_pair_pool`` pays for the
statistics (two Engle-Granger fits, OU, hedge ratios) once per window;
``evaluate_pool`` only applies thresholds and the FDR correction. A sensitivity
grid over ``min_corr``/``q``/half-life therefore reuses the same fits instead of
recomputing them for every combination.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Any, Literal

import numpy as np
import pandas as pd

from pares.domain.types import timeframe_ms
from pares.lake.reader import LakeReader
from pares.stats.beta import beta_divergence, ols_beta, tls_beta
from pares.stats.coint import engle_granger
from pares.stats.fdr import benjamini_hochberg
from pares.stats.ou import fit_ou
from pares.stats.stationarity import stationarity

DAY_MS = 86_400_000


@dataclass(frozen=True, slots=True)
class ScreenParams:
    min_corr: float = 0.5
    min_obs: int = 150
    eg_alpha: float = 0.05
    fdr_q: float = 0.10
    min_half_life_days: float = 2.0 / 24.0
    max_half_life_days: float = 5.0
    adf_kpss_ceiling_days: float = 8.0
    min_phi_tstat: float = -3.0
    max_beta_divergence: float = 0.20
    adf_alpha: float = 0.05
    kpss_alpha: float = 0.05
    hurst_filter: Literal["off"] = "off"
    eg_direction: Literal["fixed"] = "fixed"
    require_bidirectional: bool = False
    reverse_eg_alpha: float = 0.10
    beta_divergence_action: Literal["exclude"] = "exclude"

    def __post_init__(self) -> None:
        if not -1.0 <= self.min_corr <= 1.0:
            raise ValueError("min_corr must be between -1 and 1")
        if self.min_obs < 20:
            raise ValueError("min_obs must be at least 20 observations")
        if not 0.0 < self.fdr_q < 1.0:
            raise ValueError("fdr_q must be between 0 and 1")
        if self.min_half_life_days <= 0 or self.max_half_life_days <= self.min_half_life_days:
            raise ValueError("half-life bounds must be positive and ordered")
        if self.adf_kpss_ceiling_days <= 0:
            raise ValueError("adf_kpss_ceiling_days must be positive")
        if self.max_half_life_days > self.adf_kpss_ceiling_days:
            raise ValueError(
                "max_half_life_days exceeds adf_kpss_ceiling_days; "
                "lift the ceiling only with a longer IS"
            )
        if self.max_beta_divergence <= 0:
            raise ValueError("max_beta_divergence must be positive")
        if not 0.0 < self.adf_alpha < 1.0 or not 0.0 < self.kpss_alpha < 1.0:
            raise ValueError("stationarity levels must be between 0 and 1")
        if not 0.0 < self.reverse_eg_alpha < 1.0:
            raise ValueError("reverse_eg_alpha must be between 0 and 1")


@dataclass(frozen=True, slots=True)
class PairStat:
    """Everything about one candidate pair that does not depend on the gate.

    ``spread`` is kept so the ADF/KPSS confirmation can be deferred until the
    pair survives the FDR and OU filters: those tests cost more than the rest of
    the funnel and are irrelevant for a pair that already failed q or half-life.
    """

    a: str
    b: str
    corr: float
    beta: float
    beta_tls: float
    beta_divergence: float
    eg_stat: float
    eg_p: float
    reverse_eg_p: float
    phi: float
    phi_tstat: float
    ou_r2: float
    half_life_days: float
    n: int
    spread: np.ndarray = field(repr=False, compare=False)


@dataclass(frozen=True, slots=True)
class PairPool:
    """The statistics of every pair worth testing in one window."""

    symbols: tuple[str, ...]
    dropped: tuple[str, ...]
    no_data: tuple[str, ...]
    pairs_total: int
    rows: tuple[PairStat, ...]


@dataclass(frozen=True, slots=True)
class PairResult:
    a: str
    b: str
    corr: float
    beta: float
    beta_tls: float
    beta_divergence: float
    beta_divergent: bool
    flagged_for_beta: bool
    direction_dependent: bool
    eg_stat: float
    eg_p: float
    reverse_eg_p: float
    q: float
    phi: float
    phi_tstat: float
    ou_r2: float
    half_life_days: float
    adf_p: float
    kpss_p: float
    n: int
    passed: bool


@dataclass(frozen=True, slots=True)
class ScreenResult:
    venue: str
    market: str
    start_ms: int
    end_ms: int
    days: int
    obs: int
    symbols: tuple[str, ...]
    dropped: tuple[str, ...]
    no_data: tuple[str, ...]
    pairs_total: int
    pairs_corr: int
    pairs_tested: int
    eg_pass: int
    fdr_pass: int
    ou_pass: int
    stationarity_pass: int
    beta_flagged: int
    direction_dependent_passed: int
    passed: int
    pairs: tuple[PairResult, ...]

    @property
    def shortlist(self) -> tuple[PairResult, ...]:
        return tuple(pair for pair in self.pairs if pair.passed)


def daily_closes(
    reader: LakeReader,
    *,
    venue: str,
    market: str,
    symbols: list[str],
    start_ms: int,
    end_ms: int,
    timeframe: str = "1h",
    min_bars_per_day: int = 20,
) -> pd.DataFrame:
    """UTC daily closes from the hourly lake.

    Only bars that closed inside the window are used (``open_ts + tf <= end``),
    and a day needs ``min_bars_per_day`` bars to count: a half-downloaded day
    would otherwise look like a real close.
    """
    step = timeframe_ms(timeframe)
    if end_ms <= start_ms:
        raise ValueError("end_ms must be after start_ms")
    if not symbols:
        raise ValueError("no symbols to read")

    columns: dict[str, pd.Series] = {}
    for symbol in symbols:
        bars = reader.read_bars(
            venue=venue,
            market=market,
            symbol=symbol,
            timeframe=timeframe,
            start_ms=start_ms,
            end_ms=end_ms,
        )
        if bars.empty:
            continue
        closed = bars[bars["open_ts"] + step <= end_ms]
        if closed.empty:
            continue
        day = pd.to_datetime(closed["open_ts"], unit="ms", utc=True).dt.floor("D")
        frame = pd.DataFrame({"day": day.to_numpy(), "close": closed["close"].to_numpy()})
        counts = frame.groupby("day")["close"].size()
        closes = frame.groupby("day")["close"].last()
        closes = closes[counts >= min_bars_per_day]
        if not closes.empty:
            columns[symbol] = closes

    if not columns:
        return pd.DataFrame()
    return pd.DataFrame(columns).sort_index()


def build_pair_pool(
    levels: pd.DataFrame,
    params: ScreenParams,
    *,
    universe: Sequence[str] | None = None,
    corr_floor: float | None = None,
    include_reverse: bool = True,
) -> PairPool:
    """Fit every pair with correlation at or above ``corr_floor``.

    ``corr_floor`` defaults to ``params.min_corr``. A sensitivity grid lowers it
    to its smallest ``min_corr`` so one pool serves every combination; the
    evaluation filters by the combination's own threshold.
    """
    if levels.empty or levels.shape[1] < 2:
        raise ValueError("screening needs at least two symbols with data")

    floor = params.min_corr if corr_floor is None else corr_floor
    if not -1.0 <= floor <= 1.0:
        raise ValueError("corr_floor must be between -1 and 1")
    if params.eg_direction != "fixed":
        raise ValueError("only the fixed A->B EG direction is implemented")

    counts = {column: int(levels[column].notna().sum()) for column in levels.columns}
    symbols = [column for column, count in counts.items() if count >= params.min_obs]
    dropped = tuple(column for column in levels.columns if column not in symbols)
    # A symbol with no bars at all never becomes a column: without the universe
    # it would vanish from the report instead of being counted as missing.
    no_data = tuple(symbol for symbol in (universe or ()) if symbol not in levels.columns)
    if len(symbols) < 2:
        raise ValueError(
            f"only {len(symbols)} symbols have {params.min_obs}+ daily closes in the window"
        )

    frame = levels[symbols]
    logp = np.log(frame.where(frame > 0))
    corr = logp.diff().corr()

    pairs_total = len(symbols) * (len(symbols) - 1) // 2
    rows: list[PairStat] = []
    for index, left in enumerate(symbols):
        for right in symbols[index + 1 :]:
            rho = corr.at[left, right]
            if not np.isfinite(rho) or rho < floor:
                continue
            pair = logp[[left, right]].dropna()
            if len(pair) < params.min_obs:
                continue
            y = pair[left].to_numpy()
            x = pair[right].to_numpy()
            try:
                beta = ols_beta(y, x)
                tls = tls_beta(y, x)
                eg = engle_granger(y, x)
                reverse_p = engle_granger(x, y).pvalue if include_reverse else float("nan")
                spread = y - beta.beta * x
                ou = fit_ou(spread)
            except ValueError:
                continue
            rows.append(
                PairStat(
                    a=left,
                    b=right,
                    corr=float(rho),
                    beta=beta.beta,
                    beta_tls=tls,
                    beta_divergence=beta_divergence(beta.beta, tls),
                    eg_stat=eg.stat,
                    eg_p=eg.pvalue,
                    reverse_eg_p=reverse_p,
                    phi=ou.phi,
                    phi_tstat=ou.t_stat,
                    ou_r2=ou.r2,
                    half_life_days=ou.half_life,
                    n=eg.n,
                    spread=spread,
                )
            )

    return PairPool(
        symbols=tuple(symbols),
        dropped=dropped,
        no_data=no_data,
        pairs_total=pairs_total,
        rows=tuple(rows),
    )


def evaluate_pool(
    pool: PairPool,
    params: ScreenParams,
    *,
    venue: str = "",
    market: str = "",
    start_ms: int = 0,
    end_ms: int = 0,
    days: int = 0,
    obs: int = 0,
    lazy_stationarity: bool = False,
) -> ScreenResult:
    """Apply BH, OU, ADF/KPSS and the β rule to an already fitted pool.

    With ``lazy_stationarity`` the ADF/KPSS pair is only run for pairs that
    survive FDR and OU. The counts are identical either way; only the
    ``adf_p``/``kpss_p`` fields of pairs that already failed are left as NaN.
    """
    if params.hurst_filter != "off":
        raise ValueError("Hurst is not implemented; keep hurst_filter off")
    if params.beta_divergence_action != "exclude":
        raise ValueError("beta_divergence_action is fixed to exclude")
    candidates = [row for row in pool.rows if row.corr >= params.min_corr]
    qvalues = benjamini_hochberg([row.eg_p for row in candidates]) if candidates else np.empty(0)

    pairs: list[PairResult] = []
    fdr_pass = ou_pass = stationarity_pass = passed = 0
    for row, q in zip(candidates, qvalues, strict=True):
        q = float(q)
        fdr_ok = q <= params.fdr_q
        ou_ok = fdr_ok and passes_ou(
            params,
            phi=row.phi,
            tstat=row.phi_tstat,
            half_life_days=row.half_life_days,
        )
        adf_p = kpss_p = float("nan")
        stat_ok = False
        if (fdr_ok and ou_ok) or not lazy_stationarity:
            tests = stationarity(row.spread)
            adf_p, kpss_p = tests.adf_p, tests.kpss_p
            stat_ok = fdr_ok and ou_ok and passes_stationarity(
                params, adf_p=adf_p, kpss_p=kpss_p
            )
        divergent = row.beta_divergence > params.max_beta_divergence
        direction_flag = bool(
            np.isfinite(row.reverse_eg_p)
            and row.reverse_eg_p > params.reverse_eg_alpha
        )
        direction_ok = not (params.require_bidirectional and direction_flag)
        ok = stat_ok and not divergent and direction_ok
        flagged_for_beta = stat_ok and divergent
        fdr_pass += int(fdr_ok)
        ou_pass += int(ou_ok)
        stationarity_pass += int(stat_ok)
        passed += int(ok)
        pairs.append(
            PairResult(
                a=row.a,
                b=row.b,
                corr=row.corr,
                beta=row.beta,
                beta_tls=row.beta_tls,
                beta_divergence=row.beta_divergence,
                beta_divergent=divergent,
                flagged_for_beta=flagged_for_beta,
                direction_dependent=direction_flag,
                eg_stat=row.eg_stat,
                eg_p=row.eg_p,
                reverse_eg_p=row.reverse_eg_p,
                q=q,
                phi=row.phi,
                phi_tstat=row.phi_tstat,
                ou_r2=row.ou_r2,
                half_life_days=row.half_life_days,
                adf_p=adf_p,
                kpss_p=kpss_p,
                n=row.n,
                passed=ok,
            )
        )

    pairs.sort(key=lambda pair: (not pair.passed, pair.q, pair.half_life_days))
    return ScreenResult(
        venue=venue,
        market=market,
        start_ms=start_ms,
        end_ms=end_ms,
        days=days,
        obs=obs,
        symbols=pool.symbols,
        dropped=pool.dropped,
        no_data=pool.no_data,
        pairs_total=pool.pairs_total,
        pairs_corr=len(candidates),
        pairs_tested=len(candidates),
        eg_pass=sum(1 for row in candidates if row.eg_p <= params.eg_alpha),
        fdr_pass=fdr_pass,
        ou_pass=ou_pass,
        stationarity_pass=stationarity_pass,
        beta_flagged=sum(1 for pair in pairs if pair.flagged_for_beta),
        direction_dependent_passed=sum(
            1 for pair in pairs if pair.passed and pair.direction_dependent
        ),
        passed=passed,
        pairs=tuple(pairs),
    )


def screen_levels(
    levels: pd.DataFrame,
    params: ScreenParams,
    *,
    universe: Sequence[str] | None = None,
    venue: str = "",
    market: str = "",
    start_ms: int = 0,
    end_ms: int = 0,
    days: int = 0,
) -> ScreenResult:
    """Run the selection funnel over a frame of daily closes (columns = symbols)."""
    pool = build_pair_pool(levels, params, universe=universe)
    return evaluate_pool(
        pool,
        params,
        venue=venue,
        market=market,
        start_ms=start_ms,
        end_ms=end_ms,
        days=days,
        obs=int(len(levels)),
    )


def pair_passes(
    params: ScreenParams,
    *,
    q: float,
    phi: float,
    tstat: float,
    half_life_days: float,
    beta_divergence: float,
    adf_p: float,
    kpss_p: float,
) -> bool:
    """The full gate: BH, OU, ADF/KPSS confirmation and hedge-ratio stability."""
    return (
        q <= params.fdr_q
        and beta_divergence <= params.max_beta_divergence
        and passes_ou(params, phi=phi, tstat=tstat, half_life_days=half_life_days)
        and passes_stationarity(params, adf_p=adf_p, kpss_p=kpss_p)
    )


def passes_stationarity(params: ScreenParams, *, adf_p: float, kpss_p: float) -> bool:
    """ADF must reject the unit root and KPSS must not reject stationarity."""
    return adf_p < params.adf_alpha and kpss_p > params.kpss_alpha


def passes_ou(
    params: ScreenParams,
    *,
    phi: float,
    tstat: float,
    half_life_days: float,
) -> bool:
    """OU gate: reverting phi, strong t-stat and a half-life in range."""
    if not (0.0 < phi < 1.0) or not np.isfinite(half_life_days):
        return False
    return (
        params.min_half_life_days <= half_life_days <= params.max_half_life_days
        and tstat <= params.min_phi_tstat
    )


def as_dict(
    result: ScreenResult,
    params: ScreenParams,
) -> dict[str, Any]:
    """JSON-ready report. An infinite half-life becomes null, never NaN."""

    def number(value: float) -> float | None:
        return float(value) if np.isfinite(value) else None

    payload: dict[str, Any] = {
        "window": {
            "venue": result.venue,
            "market": result.market,
            "start_ms": result.start_ms,
            "end_ms": result.end_ms,
            "days": result.days,
            "daily_closes": result.obs,
        },
        "params": {
            "min_corr": params.min_corr,
            "min_obs": params.min_obs,
            "eg_alpha": params.eg_alpha,
            "fdr_q": params.fdr_q,
            "min_half_life_days": params.min_half_life_days,
            "max_half_life_days": params.max_half_life_days,
            "adf_kpss_ceiling_days": params.adf_kpss_ceiling_days,
            "min_phi_tstat": params.min_phi_tstat,
            "max_beta_divergence": params.max_beta_divergence,
            "beta_divergence_action": params.beta_divergence_action,
            "adf_alpha": params.adf_alpha,
            "kpss_alpha": params.kpss_alpha,
            "hurst_filter": params.hurst_filter,
            "eg_direction": params.eg_direction,
            "require_bidirectional": params.require_bidirectional,
            "reverse_eg_alpha": params.reverse_eg_alpha,
        },
        "stages": {
            "symbols": len(result.symbols),
            "dropped": list(result.dropped),
            "no_data": list(result.no_data),
            "pairs_total": result.pairs_total,
            "pairs_corr": result.pairs_corr,
            "pairs_tested": result.pairs_tested,
            "eg_pass": result.eg_pass,
            "fdr_pass": result.fdr_pass,
            "ou_pass": result.ou_pass,
            "stationarity_pass": result.stationarity_pass,
            "beta_flagged": result.beta_flagged,
            "direction_dependent_passed": result.direction_dependent_passed,
            "passed": result.passed,
        },
        "pairs": [
            {
                "a": pair.a,
                "b": pair.b,
                "corr": pair.corr,
                "beta": pair.beta,
                "beta_tls": pair.beta_tls,
                "beta_divergence": number(pair.beta_divergence),
                "beta_divergent": pair.beta_divergent,
                "flagged_for_beta": pair.flagged_for_beta,
                "direction_dependent": pair.direction_dependent,
                "eg_stat": pair.eg_stat,
                "eg_p": pair.eg_p,
                "reverse_eg_p": pair.reverse_eg_p,
                "q": pair.q,
                "phi": pair.phi,
                "phi_tstat": pair.phi_tstat,
                "ou_r2": pair.ou_r2,
                "half_life_days": number(pair.half_life_days),
                "adf_p": pair.adf_p,
                "kpss_p": pair.kpss_p,
                "n": pair.n,
                "passed": pair.passed,
            }
            for pair in result.pairs
        ],
    }
    return payload

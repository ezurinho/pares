"""In-sample pair screening for one window (Phase 2, first step).

Follows the design (§7.1): daily-return correlation pre-filter, Engle-Granger on
log prices, the Dickey-Fuller form of the OU fit on the spread (so the t-stat is
negative for a reverting spread) and Benjamini-Hochberg across every pair that
was actually tested. The window is read once and nothing after its end is used;
the walk-forward is a later step, so no parameter is frozen here yet.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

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
    max_half_life_days: float = 30.0
    min_phi_tstat: float = -3.0
    max_beta_divergence: float = 0.20
    adf_alpha: float = 0.05
    kpss_alpha: float = 0.05

    def __post_init__(self) -> None:
        if not -1.0 <= self.min_corr <= 1.0:
            raise ValueError("min_corr must be between -1 and 1")
        if self.min_obs < 20:
            raise ValueError("min_obs must be at least 20 observations")
        if not 0.0 < self.fdr_q < 1.0:
            raise ValueError("fdr_q must be between 0 and 1")
        if self.min_half_life_days <= 0 or self.max_half_life_days <= self.min_half_life_days:
            raise ValueError("half-life bounds must be positive and ordered")
        if self.max_beta_divergence <= 0:
            raise ValueError("max_beta_divergence must be positive")
        if not 0.0 < self.adf_alpha < 1.0 or not 0.0 < self.kpss_alpha < 1.0:
            raise ValueError("stationarity levels must be between 0 and 1")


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
    """Run the four-stage screen over a frame of daily closes (columns = symbols)."""
    if levels.empty or levels.shape[1] < 2:
        raise ValueError("screening needs at least two symbols with data")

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
    candidates: list[tuple[str, str, float]] = []
    for index, left in enumerate(symbols):
        for right in symbols[index + 1 :]:
            rho = corr.at[left, right]
            if np.isfinite(rho) and rho >= params.min_corr:
                candidates.append((left, right, float(rho)))

    raw: list[dict[str, Any]] = []
    for left, right, rho in candidates:
        pair = logp[[left, right]].dropna()
        if len(pair) < params.min_obs:
            continue
        y = pair[left].to_numpy()
        x = pair[right].to_numpy()
        try:
            beta = ols_beta(y, x)
            tls = tls_beta(y, x)
            eg = engle_granger(y, x)
            reverse = engle_granger(x, y)
            spread = y - beta.beta * x
            ou = fit_ou(spread)
            tests = stationarity(spread)
        except ValueError:
            continue
        raw.append(
            {
                "a": left,
                "b": right,
                "corr": rho,
                "beta": beta.beta,
                "beta_tls": tls,
                "beta_divergence": beta_divergence(beta.beta, tls),
                "eg_stat": eg.stat,
                "eg_p": eg.pvalue,
                "reverse_eg_p": reverse.pvalue,
                "phi": ou.phi,
                "phi_tstat": ou.t_stat,
                "ou_r2": ou.r2,
                "half_life_days": ou.half_life,
                "adf_p": tests.adf_p,
                "kpss_p": tests.kpss_p,
                "n": eg.n,
            }
        )

    qvalues = benjamini_hochberg([row["eg_p"] for row in raw]) if raw else np.empty(0)
    pairs: list[PairResult] = []
    fdr_pass = ou_pass = stationarity_pass = passed = 0
    for row, q in zip(raw, qvalues, strict=True):
        q = float(q)
        fdr_ok = q <= params.fdr_q
        ou_ok = fdr_ok and passes_ou(
            params,
            phi=row["phi"],
            tstat=row["phi_tstat"],
            half_life_days=row["half_life_days"],
        )
        divergent = row["beta_divergence"] > params.max_beta_divergence
        stat_ok = fdr_ok and ou_ok and passes_stationarity(
            params, adf_p=row["adf_p"], kpss_p=row["kpss_p"]
        )
        ok = pair_passes(
            params,
            q=q,
            phi=row["phi"],
            tstat=row["phi_tstat"],
            half_life_days=row["half_life_days"],
            beta_divergence=row["beta_divergence"],
            adf_p=row["adf_p"],
            kpss_p=row["kpss_p"],
        )
        flagged_for_beta = stat_ok and divergent
        fdr_pass += int(fdr_ok)
        ou_pass += int(ou_ok)
        stationarity_pass += int(stat_ok)
        passed += int(ok)
        pairs.append(
            PairResult(
                q=q,
                beta_divergent=divergent,
                flagged_for_beta=flagged_for_beta,
                passed=ok,
                **row,
            )
        )

    pairs.sort(key=lambda pair: (not pair.passed, pair.q, pair.half_life_days))
    return ScreenResult(
        venue=venue,
        market=market,
        start_ms=start_ms,
        end_ms=end_ms,
        days=days,
        obs=int(len(levels)),
        symbols=tuple(symbols),
        dropped=dropped,
        no_data=no_data,
        pairs_total=pairs_total,
        pairs_corr=len(candidates),
        pairs_tested=len(raw),
        eg_pass=sum(1 for pair in pairs if pair.eg_p <= params.eg_alpha),
        fdr_pass=fdr_pass,
        ou_pass=ou_pass,
        stationarity_pass=stationarity_pass,
        beta_flagged=stationarity_pass - passed,
        passed=passed,
        pairs=tuple(pairs),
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


def as_dict(result: ScreenResult, params: ScreenParams) -> dict[str, Any]:
    """JSON-ready report. An infinite half-life becomes null, never NaN."""

    def number(value: float) -> float | None:
        return float(value) if np.isfinite(value) else None

    return {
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
            "min_phi_tstat": params.min_phi_tstat,
            "max_beta_divergence": params.max_beta_divergence,
            "adf_alpha": params.adf_alpha,
            "kpss_alpha": params.kpss_alpha,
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

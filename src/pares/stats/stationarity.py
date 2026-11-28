"""Confirmation tests on the spread: ADF (unit root) and KPSS (stationarity).

ADF and KPSS have opposite nulls, so requiring "ADF rejects" *and* "KPSS does
not reject" is much harder to satisfy than ADF alone, which is notoriously easy
on a residual. The design asks for both, plus Hurst; Hurst is not applied yet
because the R/S estimator is badly biased at 180 observations (see the plan).
"""

from __future__ import annotations

import warnings
from dataclasses import dataclass

import numpy as np
from statsmodels.tools.sm_exceptions import InterpolationWarning
from statsmodels.tsa.stattools import adfuller, kpss

MIN_OBS = 20


@dataclass(frozen=True, slots=True)
class StationarityResult:
    adf_stat: float
    adf_p: float
    kpss_stat: float
    kpss_p: float


def stationarity(spread: np.ndarray) -> StationarityResult:
    """ADF with a constant and KPSS around a level, both on the same spread."""
    series = np.asarray(spread, dtype=float)
    if series.ndim != 1:
        raise ValueError("stationarity expects a one-dimensional spread")
    if series.size < MIN_OBS:
        raise ValueError(f"stationarity needs at least {MIN_OBS} observations")
    if not np.all(np.isfinite(series)):
        raise ValueError("stationarity received non-finite values")

    adf_stat, adf_p, *_ = adfuller(series, autolag="AIC", result_object=False)
    with warnings.catch_warnings():
        # KPSS clips its p-value to the table's bounds and warns when it does;
        # a clipped 0.10 is "cannot reject", which is what the gate needs.
        warnings.simplefilter("ignore", InterpolationWarning)
        kpss_stat, kpss_p, *_ = kpss(
            series, regression="c", nlags="auto", result_object=False
        )

    return StationarityResult(
        adf_stat=float(adf_stat),
        adf_p=float(adf_p),
        kpss_stat=float(kpss_stat),
        kpss_p=float(kpss_p),
    )

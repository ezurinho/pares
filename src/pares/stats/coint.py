"""Engle-Granger cointegration test on log prices.

The p-value comes from ``statsmodels.tsa.stattools.coint``, which uses the
MacKinnon critical values tabulated for the *estimated* residual. That is the
whole point of not writing the ADF by hand: the naive ADF critical values are
wrong on a residual from a first-stage regression.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from statsmodels.tsa.stattools import coint


@dataclass(frozen=True, slots=True)
class CointResult:
    stat: float
    pvalue: float
    n: int


def engle_granger(y: np.ndarray, x: np.ndarray, *, trend: str = "c") -> CointResult:
    """Test whether ``y`` and ``x`` (logs) are cointegrated.

    ``y`` is the dependent leg: the test regresses ``y`` on ``x`` and runs ADF on
    the residual. Swap the arguments and the statistic changes, so the direction
    is part of the result, not an afterthought.
    """
    y = np.asarray(y, dtype=float)
    x = np.asarray(x, dtype=float)
    if x.size != y.size:
        raise ValueError("engle_granger needs two arrays of the same length")
    if x.size < 20:
        raise ValueError("engle_granger needs at least 20 observations")
    stat, pvalue, _crit = coint(y, x, trend=trend)
    return CointResult(stat=float(stat), pvalue=float(pvalue), n=int(x.size))

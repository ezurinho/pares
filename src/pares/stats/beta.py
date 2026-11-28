"""Hedge ratio between two log-price series."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import statsmodels.api as sm


@dataclass(frozen=True, slots=True)
class BetaFit:
    alpha: float
    beta: float
    r2: float
    n: int


def ols_beta(y: np.ndarray, x: np.ndarray) -> BetaFit:
    """OLS of ``y`` on ``x`` with an intercept, both already in logs.

    ``y`` is the left leg and ``x`` the right one, so the spread to trade is
    ``y - beta * x`` — the same residual Engle-Granger tests.
    """
    x = np.asarray(x, dtype=float)
    y = np.asarray(y, dtype=float)
    if x.size != y.size:
        raise ValueError("ols_beta needs two arrays of the same length")
    if x.size < 3:
        raise ValueError("ols_beta needs at least 3 observations")
    design = sm.add_constant(x, has_constant="add")
    fit = sm.OLS(y, design).fit()
    return BetaFit(
        alpha=float(fit.params[0]),
        beta=float(fit.params[1]),
        r2=float(fit.rsquared),
        n=int(x.size),
    )

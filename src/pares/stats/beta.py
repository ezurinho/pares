"""Hedge ratios between two log-price series.

``beta_ols`` is the ratio the spread is traded with, so the traded spread is
exactly the one Engle-Granger tested. ``beta_tls`` is the errors-in-variables
alternative: OLS attenuates toward zero when the regressor is noisy, and a large
gap between the two means the hedge ratio is not stable enough to trade blindly.
"""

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


def tls_beta(y: np.ndarray, x: np.ndarray) -> float:
    """Total-least-squares slope of ``y`` on ``x``.

    The first right singular vector of the centered ``[x, y]`` matrix is the
    direction of maximum variance; its ``y/x`` ratio is the TLS slope. Unlike
    OLS it does not assume ``x`` is measured without error.
    """
    x = np.asarray(x, dtype=float)
    y = np.asarray(y, dtype=float)
    if x.size != y.size:
        raise ValueError("tls_beta needs two arrays of the same length")
    if x.size < 3:
        raise ValueError("tls_beta needs at least 3 observations")
    centered = np.column_stack([x - x.mean(), y - y.mean()])
    _u, _s, vt = np.linalg.svd(centered, full_matrices=False)
    vx, vy = float(vt[0, 0]), float(vt[0, 1])
    if abs(vx) < 1e-12:
        raise ValueError("tls_beta cannot fit a vertical first direction")
    return vy / vx


def beta_divergence(beta_ols: float, beta_tls: float) -> float:
    """Relative gap used by the design's 20 % rule; infinite if OLS is ~0."""
    if not np.isfinite(beta_ols) or abs(beta_ols) < 1e-12:
        return float("inf")
    if not np.isfinite(beta_tls):
        return float("inf")
    return abs(beta_tls / beta_ols - 1.0)

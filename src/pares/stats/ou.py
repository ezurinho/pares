"""OU fit of the spread, reported as half-life.

The model is ``s_t = a + phi * s_{t-1} + e``, but it is estimated in the
Dickey-Fuller form ``Δs_t = a + rho * s_{t-1} + e`` with ``phi = 1 + rho``. Two
reasons: the t-statistic of ``rho`` is the one that is negative for a reverting
spread (the design filters ``t(phi) < -3``), and it is the same regression ADF
runs, so the numbers agree with the cointegration test instead of telling a
different story.

Half-life is ``ln(0.5) / ln(phi)`` in steps of the input series: a daily series
yields days.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import statsmodels.api as sm

MIN_OBS = 20


@dataclass(frozen=True, slots=True)
class OuFit:
    phi: float
    half_life: float
    t_stat: float
    r2: float
    sigma: float
    n: int

    @property
    def mean_reverting(self) -> bool:
        return 0.0 < self.phi < 1.0 and np.isfinite(self.half_life)


def fit_ou(spread: np.ndarray) -> OuFit:
    s = np.asarray(spread, dtype=float)
    if s.ndim != 1:
        raise ValueError("fit_ou expects a one-dimensional spread")
    if s.size < MIN_OBS:
        raise ValueError(f"fit_ou needs at least {MIN_OBS} observations")
    if not np.all(np.isfinite(s)):
        raise ValueError("fit_ou received non-finite values")

    delta = np.diff(s)
    design = sm.add_constant(s[:-1], has_constant="add")
    fit = sm.OLS(delta, design).fit()
    rho = float(fit.params[1])
    phi = 1.0 + rho
    half_life = float(np.log(0.5) / np.log(phi)) if 0.0 < phi < 1.0 else float("inf")
    return OuFit(
        phi=phi,
        half_life=half_life,
        t_stat=float(fit.tvalues[1]),
        r2=float(fit.rsquared),
        sigma=float(np.sqrt(fit.mse_resid)),
        n=int(s.size),
    )

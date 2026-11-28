import math

import numpy as np
import pytest

from pares.stats.ou import fit_ou


def _ar1(phi: float, n: int, seed: int, sigma: float = 1.0) -> np.ndarray:
    rng = np.random.default_rng(seed)
    series = np.zeros(n)
    shocks = rng.normal(0, sigma, n)
    for index in range(1, n):
        series[index] = phi * series[index - 1] + shocks[index]
    return series


def test_recovers_half_life_of_a_stationary_spread() -> None:
    phi = 0.9
    fit = fit_ou(_ar1(phi, 3000, seed=11))

    assert fit.phi == pytest.approx(phi, abs=0.02)
    assert fit.half_life == pytest.approx(math.log(0.5) / math.log(phi), rel=0.15)
    # Negative by construction: the regression is Δs on s(t-1). With phi=0.9
    # and n=3000 the t-stat lands around -12.5, not -100.
    assert fit.t_stat < -10
    assert 0.01 < fit.r2 < 0.2
    assert fit.mean_reverting


def test_explosive_series_is_not_mean_reverting() -> None:
    explosive = 1.02 ** np.arange(200, dtype=float)
    fit = fit_ou(explosive)

    assert fit.phi > 1.0
    assert not fit.mean_reverting
    assert not math.isfinite(fit.half_life)


def test_rejects_short_or_non_finite_input() -> None:
    with pytest.raises(ValueError):
        fit_ou(np.arange(10, dtype=float))
    with pytest.raises(ValueError):
        fit_ou(np.array([1.0, 2.0, np.nan] + [0.0] * 30))

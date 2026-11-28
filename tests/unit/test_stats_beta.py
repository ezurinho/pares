import numpy as np
import pytest

from pares.stats.beta import ols_beta


def test_recovers_planted_beta() -> None:
    rng = np.random.default_rng(3)
    x = np.log(100.0) + np.cumsum(rng.normal(0, 0.02, 400))
    y = 0.4 + 2.5 * x + rng.normal(0, 0.01, 400)

    fit = ols_beta(y, x)

    assert fit.beta == pytest.approx(2.5, abs=0.05)
    assert fit.alpha == pytest.approx(0.4, abs=0.15)
    assert fit.r2 > 0.99
    assert fit.n == 400


def test_rejects_short_or_mismatched_input() -> None:
    with pytest.raises(ValueError):
        ols_beta(np.array([1.0, 2.0]), np.array([1.0, 2.0, 3.0]))
    with pytest.raises(ValueError):
        ols_beta(np.array([1.0, 2.0]), np.array([1.0, 2.0]))

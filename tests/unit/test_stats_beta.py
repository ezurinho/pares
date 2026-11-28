import numpy as np
import pytest

from pares.stats.beta import beta_divergence, ols_beta, tls_beta


def test_recovers_planted_beta() -> None:
    rng = np.random.default_rng(3)
    x = np.log(100.0) + np.cumsum(rng.normal(0, 0.02, 400))
    y = 0.4 + 2.5 * x + rng.normal(0, 0.01, 400)

    fit = ols_beta(y, x)

    assert fit.beta == pytest.approx(2.5, abs=0.05)
    assert fit.alpha == pytest.approx(0.4, abs=0.15)
    assert fit.r2 > 0.99
    assert fit.n == 400


def test_tls_recovers_an_exact_line() -> None:
    x = np.linspace(-2, 2, 100)

    assert tls_beta(3.0 * x - 1.0, x) == pytest.approx(3.0)


def test_tls_corrects_the_attenuation_of_a_noisy_regressor() -> None:
    rng = np.random.default_rng(7)
    signal = rng.normal(0, 1, 2000)
    x = signal + rng.normal(0, 1.0, 2000)
    y = signal + rng.normal(0, 0.05, 2000)

    ols = ols_beta(y, x).beta
    tls = tls_beta(y, x)

    # TLS corrects part of the attenuation but not all of it: it splits the
    # error between both axes, while here all the noise is in x.
    assert ols < 0.7
    assert 0.5 < tls < 1.0
    assert tls > ols + 0.05


def test_divergence_is_relative_and_infinite_when_ols_vanishes() -> None:
    assert beta_divergence(1.0, 1.1) == pytest.approx(0.1)
    assert beta_divergence(-2.0, -1.5) == pytest.approx(0.25)
    assert beta_divergence(0.0, 3.0) == float("inf")


def test_rejects_short_or_mismatched_input() -> None:
    with pytest.raises(ValueError):
        ols_beta(np.array([1.0, 2.0]), np.array([1.0, 2.0, 3.0]))
    with pytest.raises(ValueError):
        ols_beta(np.array([1.0, 2.0]), np.array([1.0, 2.0]))
    with pytest.raises(ValueError):
        tls_beta(np.array([1.0, 2.0, 3.0]), np.array([1.0, 2.0]))

import numpy as np
import pytest

from pares.stats.coint import engle_granger


def _walk(rng: np.random.Generator, n: int) -> np.ndarray:
    return 5.0 + np.cumsum(rng.normal(0, 1.0, n))


def _stationary_noise(rng: np.random.Generator, n: int, phi: float = 0.6) -> np.ndarray:
    noise = np.zeros(n)
    shocks = rng.normal(0, 0.3, n)
    for index in range(1, n):
        noise[index] = phi * noise[index - 1] + shocks[index]
    return noise


def test_cointegrated_pair_is_detected() -> None:
    rng = np.random.default_rng(5)
    x = _walk(rng, 400)
    y = 1.2 + 2.0 * x + _stationary_noise(rng, 400)

    result = engle_granger(y, x)

    assert result.pvalue < 0.05
    assert result.n == 400
    assert result.stat < 0


def test_two_independent_walks_are_not_cointegrated() -> None:
    rng = np.random.default_rng(13)
    x = _walk(rng, 400)
    y = _walk(rng, 400)

    result = engle_granger(y, x)

    assert result.pvalue > 0.10


def test_rejects_short_or_mismatched_input() -> None:
    with pytest.raises(ValueError):
        engle_granger(np.arange(10.0), np.arange(10.0))
    with pytest.raises(ValueError):
        engle_granger(np.arange(30.0), np.arange(29.0))

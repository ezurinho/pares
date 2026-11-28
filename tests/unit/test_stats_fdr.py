import numpy as np
import pytest

from pares.stats.fdr import benjamini_hochberg


def test_matches_the_hand_computed_example() -> None:
    # n = 5, largest p = 0.05 -> 0.05 * 5 / 5 = 0.05, then step-up keeps 0.05.
    assert np.allclose(benjamini_hochberg([0.01, 0.02, 0.03, 0.04, 0.05]), 0.05)


def test_qvalues_are_monotone_in_p_and_bounded() -> None:
    rng = np.random.default_rng(1)
    p = rng.uniform(size=300)

    q = benjamini_hochberg(p)
    order = np.argsort(p)

    assert np.all(np.diff(q[order]) >= -1e-12)
    assert q.min() >= 0.0
    assert q.max() <= 1.0
    assert np.all(q >= p - 1e-12)


def test_never_more_conservative_than_bonferroni() -> None:
    rng = np.random.default_rng(2)
    p = rng.uniform(size=50)

    q = benjamini_hochberg(p)

    assert np.all(q <= np.minimum(1.0, p * len(p)) + 1e-12)


def test_rejects_invalid_input() -> None:
    assert benjamini_hochberg([]).size == 0
    with pytest.raises(ValueError):
        benjamini_hochberg([0.1, float("nan")])
    with pytest.raises(ValueError):
        benjamini_hochberg([1.2])

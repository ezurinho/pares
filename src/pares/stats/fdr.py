"""Benjamini-Hochberg false discovery rate.

With a hundred-odd candidate pairs and a 5 % level, several false positives are
expected by pure chance; reporting the raw p-values would turn noise into a
portfolio. The q-value is the minimal FDR at which that pair is still accepted.
"""

from __future__ import annotations

from collections.abc import Sequence

import numpy as np


def benjamini_hochberg(pvalues: Sequence[float]) -> np.ndarray:
    """q-values for a family of p-values, monotone and clipped to [0, 1]."""
    p = np.asarray(list(pvalues), dtype=float)
    if p.size == 0:
        return np.empty(0, dtype=float)
    if not np.all(np.isfinite(p)):
        raise ValueError("benjamini_hochberg needs finite p-values")
    if np.any((p < 0) | (p > 1)):
        raise ValueError("p-values must be between 0 and 1")

    n = p.size
    order = np.argsort(p)
    ranked = p[order] * n / np.arange(1, n + 1)
    # Step-up: q_i is the running minimum from the largest p-value downwards.
    monotone = np.minimum.accumulate(ranked[::-1])[::-1]
    q = np.empty(n, dtype=float)
    q[order] = np.clip(monotone, 0.0, 1.0)
    return q

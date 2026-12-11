"""A non-finite close must not break the series JSON response."""
from __future__ import annotations

import pandas as pd

from pares.api.data import DashboardData
from pares.config.loaders import load_config


class _Reader:
    def read_bars(self, **_kwargs):
        return pd.DataFrame(
            {
                "open_ts": [1_700_000_000_000, 1_700_003_600_000, 1_700_007_200_000],
                "close": [100.0, float("nan"), float("inf")],
            }
        )


def test_non_finite_close_is_null_and_keeps_the_time_axis() -> None:
    data = DashboardData(load_config("config"))
    data.reader = _Reader()
    payload = data.series("BTC", "spot", 90)
    assert payload["t"] == [1_700_000_000, 1_700_003_600, 1_700_007_200]
    assert payload["c"] == [100.0, None, None]

from __future__ import annotations

import importlib.util
from pathlib import Path

import pandas as pd
import pytest


def _load_probe():
    path = Path(__file__).parents[2] / "tools" / "basis_carry_probe.py"
    spec = importlib.util.spec_from_file_location("basis_carry_probe", path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_coverage_counts_match_the_frozen_windows() -> None:
    probe = _load_probe()
    start = pd.Timestamp("2023-01-01", tz="UTC")
    fstart = pd.Timestamp("2026-08-31 04:00", tz="UTC")
    fend = pd.Timestamp("2026-11-28 16:00", tz="UTC")

    assert probe._coverage_counts(start, 180, fstart, fend) == {
        "full": 0,
        "partial": 2,
        "none": 39,
    }
    assert probe._coverage_counts(
        pd.Timestamp("2023-07-01", tz="UTC"), 30, fstart, fend
    ) == {"full": 2, "partial": 1, "none": 38}


def test_costs_come_from_config(tmp_path: Path) -> None:
    probe = _load_probe()
    config = tmp_path / "costs.yaml"
    config.write_text(
        "fees:\n"
        "  okx:\n"
        "    spot: {taker: 0.0010, maker: 0.0008}\n"
        "    perp: {taker: 0.0005, maker: 0.0002}\n"
        "slippage:\n"
        "  alpha: 0.15\n"
        "  floor_bps: 1.0\n"
        "  cap_bps: 50.0\n"
        "  stress_multiplier: 2.0\n",
        encoding="utf-8",
    )

    assert probe._costs(config) == {
        "fees_bp": 30.0,
        "slippage_floor_bp": 1.0,
        "cost_base_bp": 34.0,
        "cost_stress_bp": 38.0,
    }


def test_carry_excludes_funding_at_or_before_entry() -> None:
    probe = _load_probe()

    def ms(value: str) -> int:
        return int(pd.Timestamp(value).timestamp() * 1000)

    spot = pd.DataFrame(
        {
            "open_ts": [ms("2026-08-31T08:00:00Z"), ms("2026-08-31T12:00:00Z"), ms("2026-08-31T16:00:00Z")],
            "spot": [100.0, 101.0, 102.0],
        }
    )
    perp = pd.DataFrame(
        {
            "open_ts": [ms("2026-08-31T08:00:00Z"), ms("2026-08-31T12:00:00Z"), ms("2026-08-31T16:00:00Z")],
            "perp": [100.1, 101.2, 102.2],
        }
    )
    funding = pd.DataFrame(
        {
            "funding_ts": [
                ms("2026-08-31T04:00:00Z"),
                ms("2026-08-31T08:00:00Z"),
                ms("2026-08-31T12:00:00Z"),
                ms("2026-08-31T16:00:00Z"),
            ],
            "rate": [0.01, 0.02, 0.03, 0.04],
        }
    )
    costs = {"cost_base_bp": 34.0, "cost_stress_bp": 38.0}

    row = probe._carry_row(
        "TEST",
        spot,
        perp,
        funding,
        pd.Timestamp("2026-08-31T08:00:00Z"),
        pd.Timestamp("2026-08-31T16:00:00Z"),
        costs,
    )

    assert row is not None
    assert row["funding_payments"] == 1
    assert row["funding_pct"] == pytest.approx(3.0)
    # The 16:00 bar is outside [start, end); the last close is 12:00.
    assert row["basis_pct"] == pytest.approx(-0.098019801980198)
    assert row["net_base_pct"] == pytest.approx(2.561980198019802)
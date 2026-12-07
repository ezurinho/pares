from __future__ import annotations

import importlib.util
from pathlib import Path

import numpy as np
import pandas as pd
import pytest


def _load_probe():
    path = Path(__file__).parents[2] / "tools" / "basis_tail_probe.py"
    spec = importlib.util.spec_from_file_location("basis_tail_probe", path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _daily_items(basis: list[float]) -> list[dict[str, object]]:
    stamps = pd.date_range("2024-01-01", periods=len(basis), freq="D", tz="UTC")
    frame = pd.DataFrame(
        {
            "ts": stamps,
            "basis_close_bp": basis,
            "basis_open_bp": basis,
        }
    )
    return [{"symbol": "BTC", "frame": frame}]


def test_costs_are_the_34_and_38_bp_hurdles(tmp_path: Path) -> None:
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

    assert probe.costs(config) == {
        "fees_bp": 30.0,
        "slippage_floor_bp": 1.0,
        "cost_base_bp": 34.0,
        "cost_stress_bp": 38.0,
    }


def test_daily_rolling_statistics_exclude_the_signal_day() -> None:
    probe = _load_probe()
    prior = [0.0 if i % 2 == 0 else 2.0 for i in range(44)]
    quiet = probe.daily_panel(_daily_items(prior + [10.0]))
    stressed = probe.daily_panel(_daily_items(prior + [1000.0]))

    assert quiet.center_bp.iloc[-1] == pytest.approx(stressed.center_bp.iloc[-1])
    assert quiet.scale_bp.iloc[-1] == pytest.approx(stressed.scale_bp.iloc[-1])
    assert quiet.z.iloc[-1] != pytest.approx(stressed.z.iloc[-1])


def test_daily_tail_enters_next_close_and_charges_round_trip() -> None:
    probe = _load_probe()
    basis = [0.0] * 40
    basis[11] = 100.0
    basis[21] = 0.0
    panel = pd.DataFrame(
        {
            "ts": pd.date_range("2024-01-01", periods=40, freq="D", tz="UTC"),
            "symbol": "BTC",
            "basis_close_bp": basis,
            "z": [np.nan] * 10 + [3.0] + [np.nan] * 29,
        }
    )

    events = probe.daily_events(panel, threshold=2.5, hold=10, side="high")
    summary = probe.summarize(events, 34.0)

    assert len(events) == 1
    assert events.iloc[0]["direction"] == "short_basis"
    assert events.iloc[0]["entry_basis_bp"] == pytest.approx(100.0)
    assert events.iloc[0]["exit_basis_bp"] == pytest.approx(0.0)
    assert summary["gross_mean_bp"] == pytest.approx(100.0)
    assert summary["net_mean_bp"] == pytest.approx(66.0)


def test_daily_tail_does_not_overlap_positions() -> None:
    probe = _load_probe()
    panel = pd.DataFrame(
        {
            "ts": pd.date_range("2024-01-01", periods=40, freq="D", tz="UTC"),
            "symbol": "BTC",
            "basis_close_bp": [0.0] * 40,
            "z": [np.nan] * 10 + [3.0, np.nan, -3.0] + [np.nan] * 27,
        }
    )

    events = probe.daily_events(panel, threshold=2.5, hold=10, side="both")

    assert len(events) == 1


def test_hourly_dislocation_uses_next_open_and_blocks_overlap() -> None:
    probe = _load_probe()
    close = [0.0] * 30
    open_basis = [0.0] * 30
    close[1] = 60.0
    open_basis[2] = 50.0
    close[4] = 70.0
    open_basis[5] = 70.0
    close[12] = -60.0
    open_basis[13] = -50.0
    frame = pd.DataFrame(
        {
            "ts": pd.date_range("2024-01-01", periods=30, freq="h", tz="UTC"),
            "basis_close_bp": close,
            "basis_open_bp": open_basis,
        }
    )
    items = [{"symbol": "BTC", "frame": frame}]

    high = probe.hourly_events(items, threshold=50.0, hold=8, side="high")
    low = probe.hourly_events(items, threshold=50.0, hold=8, side="low")

    assert len(high) == 1
    assert high.iloc[0]["direction"] == "short_basis"
    assert high.iloc[0]["entry_basis_bp"] == pytest.approx(50.0)
    assert probe.summarize(high, 34.0)["net_mean_bp"] == pytest.approx(16.0)
    assert len(low) == 1
    assert low.iloc[0]["direction"] == "long_basis"
    assert low.iloc[0]["entry_basis_bp"] == pytest.approx(-50.0)
    assert probe.summarize(low, 34.0)["net_mean_bp"] == pytest.approx(16.0)


def _band_items(close: list[float], open_basis: list[float]) -> list[dict[str, object]]:
    frame = pd.DataFrame(
        {
            "ts": pd.date_range("2024-01-01", periods=len(close), freq="h", tz="UTC"),
            "basis_close_bp": close,
            "basis_open_bp": open_basis,
        }
    )
    return [{"symbol": "BTC", "frame": frame}]


def test_band_exit_uses_first_close_inside_band_and_blocks_overlap() -> None:
    probe = _load_probe()
    close = [0.0] * 20
    open_basis = [0.0] * 20
    close[1] = 60.0
    open_basis[2] = 50.0
    close[2] = 70.0
    close[3] = 8.0
    open_basis[3] = 99.0
    open_basis[4] = 5.0
    items = _band_items(close, open_basis)

    events = probe.hourly_band_events(items, band_bp=10.0, max_hours=6, side="high")

    assert len(events) == 1
    assert events.iloc[0]["entry_basis_bp"] == pytest.approx(50.0)
    assert events.iloc[0]["exit_basis_bp"] == pytest.approx(5.0)
    assert events.iloc[0]["gross_bp"] == pytest.approx(45.0)
    assert events.iloc[0]["exit"] == pd.Timestamp("2024-01-01T04:00:00Z")
    stats = probe._hold_stats(events, 6)
    assert stats["median"] == pytest.approx(2.0)
    assert stats["at_cap_share"] == 0.0
    with pytest.raises(ValueError, match="banda"):
        probe.hourly_band_events(items, band_bp=60.0)
    with pytest.raises(ValueError, match="max hours"):
        probe.hourly_band_events(items, max_hours=0)


def test_band_exit_falls_back_to_max_hours() -> None:
    probe = _load_probe()
    close = [0.0] * 20
    open_basis = [0.0] * 20
    close[1] = 60.0
    open_basis[2] = 50.0
    for i in range(2, 8):
        close[i] = 60.0
    open_basis[8] = 30.0
    items = _band_items(close, open_basis)

    events = probe.hourly_band_events(items, band_bp=10.0, max_hours=6, side="high")

    assert len(events) == 1
    assert events.iloc[0]["exit_basis_bp"] == pytest.approx(30.0)
    assert events.iloc[0]["gross_bp"] == pytest.approx(20.0)
    assert events.iloc[0]["exit"] == pd.Timestamp("2024-01-01T08:00:00Z")


def test_band_exit_works_on_the_low_side() -> None:
    probe = _load_probe()
    close = [0.0] * 20
    open_basis = [0.0] * 20
    close[1] = -60.0
    open_basis[2] = -50.0
    close[2] = -70.0
    close[3] = -5.0
    open_basis[3] = -5.0
    open_basis[4] = -4.0
    items = _band_items(close, open_basis)

    events = probe.hourly_band_events(items, band_bp=10.0, max_hours=6, side="low")

    assert len(events) == 1
    assert events.iloc[0]["direction"] == "long_basis"
    assert events.iloc[0]["entry_basis_bp"] == pytest.approx(-50.0)
    assert events.iloc[0]["exit_basis_bp"] == pytest.approx(-4.0)
    assert events.iloc[0]["gross_bp"] == pytest.approx(46.0)


def test_band_exit_at_one_hour_cap() -> None:
    probe = _load_probe()
    close = [0.0] * 20
    open_basis = [0.0] * 20
    close[1] = 60.0
    open_basis[2] = 50.0
    close[2] = 70.0
    open_basis[3] = 40.0
    items = _band_items(close, open_basis)

    events = probe.hourly_band_events(items, band_bp=10.0, max_hours=1, side="high")

    assert len(events) == 1
    assert events.iloc[0]["exit_basis_bp"] == pytest.approx(40.0)
    assert events.iloc[0]["gross_bp"] == pytest.approx(10.0)
    assert events.iloc[0]["exit"] == pd.Timestamp("2024-01-01T03:00:00Z")


def test_band_selection_flags_a_better_holdout_cell() -> None:
    probe = _load_probe()
    sensitivity = {
        "band10_max24": {"oos": {"net_median_bp": 5.0}},
        "band5_max8": {"oos": {"net_median_bp": 9.0}},
    }

    out = probe._band_selection(sensitivity)

    assert out["chosen"] == "band10_max24"
    assert out["best_holdout_cell"] == "band5_max8"
    assert out["chosen_is_best"] is False
    assert out["positive_cells"] == 2
    assert out["cells"] == 2


def test_diff_block_counts_ties_as_non_positive() -> None:
    probe = _load_probe()
    out = probe._diff_block(
        [
            {"band_bp": 10.0, "fixed_bp": 10.0},
            {"band_bp": 12.0, "fixed_bp": 10.0},
        ]
    )

    assert out["n"] == 2
    assert out["diff_ties"] == 1
    assert out["diff_positive_share"] == pytest.approx(0.5)
    assert out["diff_sign_p"] == pytest.approx(1.0)
    assert out["diff_sum_bp"] == pytest.approx(2.0)
    assert out["diff_top5_sum_bp"] == pytest.approx(2.0)
    assert out["diff_top5_share_of_sum"] == pytest.approx(1.0)


def test_paired_band_fixed_uses_the_same_entry() -> None:
    probe = _load_probe()
    close = [0.0] * 40
    open_basis = [0.0] * 40
    close[1] = 60.0
    open_basis[2] = 50.0
    close[2] = 70.0
    close[3] = 5.0
    open_basis[3] = 5.0
    open_basis[4] = 5.0
    open_basis[26] = 30.0
    items = _band_items(close, open_basis)

    band = probe.hourly_band_events(items, band_bp=10.0, max_hours=24, side="high")
    fixed = probe.hourly_events(items, threshold=50.0, hold=24, side="high")
    paired_band = probe._paired_outcomes(items, band)
    paired_fixed = probe._paired_outcomes(items, fixed)

    assert paired_band["full"]["n"] == 1
    assert paired_band["full"]["band_median_bp"] == pytest.approx(45.0)
    assert paired_band["full"]["fixed_median_bp"] == pytest.approx(20.0)
    assert paired_band["full"]["diff_median_bp"] == pytest.approx(25.0)
    assert paired_fixed["full"]["n"] == 1
    assert paired_fixed["full"]["diff_median_bp"] == pytest.approx(25.0)


def test_sign_test_reports_an_even_split_as_uninformative() -> None:
    probe = _load_probe()

    assert probe._sign_test_p(0, 0) is None
    assert probe._sign_test_p(34, 67) == pytest.approx(1.0)
    assert probe._sign_test_p(36, 67) == pytest.approx(0.6254, abs=1e-4)


def _hourly_sensitivity(probe) -> dict[str, dict[str, dict[str, float]]]:
    thresholds = probe.HOURLY_GRID_THRESHOLDS_BP
    sensitivity: dict[str, dict[str, dict[str, float]]] = {"hourly": {}}
    for position, threshold in enumerate(thresholds):
        mean = -20.0 + 50.0 * position / (len(thresholds) - 1)
        for hold in probe.HOURLY_GRID_HOLDS_H:
            sensitivity["hourly"][f"bp{threshold:g}_h{hold}_both"] = {
                "n": 10,
                "net_mean_bp": mean,
                "net_median_bp": mean / 10.0,
                "positive_share": 0.55 if mean > 0 else 0.4,
                "positive_share_sign_p": 0.5,
            }
    return sensitivity


def _primary_hourly() -> dict[str, dict[str, dict[str, float]]]:
    return {
        "both": {
            "full": {
                "top5_net_sum_bp": 120.0,
                "net_sum_bp": 100.0,
                "net_median_bp": 1.0,
            },
            "oos": {
                "n": 4,
                "net_mean_bp": 5.0,
                "net_median_bp": -2.0,
                "positive_share": 0.25,
            },
        },
        "high": {"full": {"n": 1}},
    }


def test_hourly_selection_labels_the_configured_cell(monkeypatch) -> None:
    probe = _load_probe()
    sensitivity = _hourly_sensitivity(probe)

    block = probe.hourly_selection(sensitivity, _primary_hourly())

    assert block["status"] == "exploratory_post_hoc"
    assert block["confirmatory"] is False
    assert block["chosen_cell"] == "bp50_h8"
    assert block["smallest_positive_threshold_bp"] == 50.0
    assert set(block["cells_with_positive_mean"]) == {
        "bp50_h4",
        "bp50_h8",
        "bp50_h24",
        "bp75_h4",
        "bp75_h8",
        "bp75_h24",
    }
    assert block["gradient_monotone"] is True
    assert block["highest_threshold_cell"]["cell"] == "bp75_h8"
    assert block["holds"]["top5_exceeds_total"] is True

    monkeypatch.setattr(probe, "HOURLY_THRESHOLD_BP", 75.0)
    monkeypatch.setattr(probe, "HOURLY_HOLD", 8)
    moved = probe.hourly_selection(sensitivity, _primary_hourly())

    assert moved["chosen_cell"] == "bp75_h8"
    assert moved["chosen_cell_stats"] == sensitivity["hourly"]["bp75_h8_both"]
    assert moved["smallest_positive_threshold_bp"] == 50.0


def test_reported_cells_must_belong_to_their_grids(monkeypatch) -> None:
    probe = _load_probe()
    monkeypatch.setattr(probe, "HOURLY_HOLD", 12)

    with pytest.raises(ValueError, match="not in the sensitivity grid"):
        probe.hourly_selection(_hourly_sensitivity(probe), _primary_hourly())
    with pytest.raises(ValueError, match="not in the sensitivity grid"):
        probe._require_grid_cell(
            "diaria", 2.75, 10, probe.DAILY_GRID_THRESHOLDS_Z, probe.DAILY_GRID_HOLDS_D
        )


def test_periods_enforce_the_window_start() -> None:
    probe = _load_probe()
    events = pd.DataFrame(
        {
            "symbol": ["A", "B", "C"],
            "entry": pd.to_datetime(
                ["2022-12-31", "2023-06-01", "2025-06-01"], utc=True
            ),
            "exit": pd.to_datetime(
                ["2023-01-10", "2023-06-11", "2025-06-09"], utc=True
            ),
            "gross_bp": [100.0, 100.0, 100.0],
        }
    )

    periods = probe._periods(events, 34.0)

    assert periods["full"]["n"] == 2
    assert periods["is"]["n"] == 1
    assert periods["oos"]["n"] == 1


def test_summary_reports_mean_and_median_separately() -> None:
    probe = _load_probe()
    events = pd.DataFrame(
        {
            "symbol": ["A", "B", "C"],
            "gross_bp": [100.0, 0.0, -10.0],
            "entry": pd.to_datetime(["2025-01-01"] * 3, utc=True),
            "exit": pd.to_datetime(["2025-01-02"] * 3, utc=True),
        }
    )

    summary = probe.summarize(events, 34.0)

    assert summary["net_mean_bp"] == pytest.approx(-4.0)
    assert summary["net_median_bp"] == pytest.approx(-34.0)
    assert summary["positive_share"] == pytest.approx(1 / 3)

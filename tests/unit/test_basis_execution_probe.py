from __future__ import annotations

import importlib.util
import json
from pathlib import Path

import pandas as pd
import pytest

from pares.backtest.costs import CostModel


def _load_probe():
    path = Path(__file__).parents[2] / "tools" / "basis_execution_probe.py"
    spec = importlib.util.spec_from_file_location("basis_execution_probe", path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _model() -> CostModel:
    return CostModel(
        taker_fee=0.0005,
        slippage_alpha=0.15,
        slippage_floor_bps=1.0,
        slippage_cap_bps=50.0,
        slippage_stress_multiplier=2.0,
        funding_conservative_8h=0.0001,
        borrow_daily=0.0002,
    )


def test_event_filter_keeps_only_50_to_300_bp(tmp_path: Path) -> None:
    probe = _load_probe()
    path = tmp_path / "tail.json"
    path.write_text(
        json.dumps(
            {
                "mode": "paper",
                "live_enabled": False,
                "events": {
                    "hourly_both": [
                        {"entry_basis_bp": 49.9, "direction": "short_basis"},
                        {"entry_basis_bp": 50.0, "direction": "short_basis"},
                        {"entry_basis_bp": -300.0, "direction": "long_basis"},
                        {"entry_basis_bp": 300.1, "direction": "short_basis"},
                    ]
                },
            }
        ),
        encoding="utf-8",
    )

    events = probe.load_events(path)

    assert [event["entry_basis_bp"] for event in events] == [50.0, -300.0]
    assert [probe.side_of(event) for event in events] == ["high", "low"]


def test_event_filter_rejects_live_evidence(tmp_path: Path) -> None:
    probe = _load_probe()
    path = tmp_path / "tail.json"
    path.write_text(
        json.dumps({"mode": "paper", "live_enabled": True, "events": {"hourly_both": []}}),
        encoding="utf-8",
    )

    with pytest.raises(SystemExit):
        probe.load_events(path)


def test_side_of_rejects_unknown_direction() -> None:
    probe = _load_probe()

    with pytest.raises(ValueError, match="unknown basis direction"):
        probe.side_of({"direction": "flat"})


def test_trailing_adv_requires_25_complete_days() -> None:
    probe = _load_probe()
    stamps = pd.date_range("2024-01-01", periods=30 * 24, freq="h", tz="UTC")
    frame = pd.DataFrame({"ts": stamps, "volume_quote": 1.0})

    adv, days = probe.trailing_adv(frame, pd.Timestamp("2024-01-31", tz="UTC"))
    assert (adv, days) == (pytest.approx(24.0), 30)

    short = frame[frame.ts < pd.Timestamp("2024-01-25", tz="UTC")]
    adv, days = probe.trailing_adv(short, pd.Timestamp("2024-01-25", tz="UTC"))
    assert adv is None
    assert days == 24


def test_trailing_adv_rejects_non_finite_volume() -> None:
    probe = _load_probe()
    stamps = pd.date_range("2024-01-01", periods=30 * 24, freq="h", tz="UTC")
    frame = pd.DataFrame({"ts": stamps, "volume_quote": float("nan")})

    adv, days = probe.trailing_adv(frame, pd.Timestamp("2024-01-31", tz="UTC"))

    assert adv is None
    assert days == 30


def test_tick_bps_uses_price_and_rejects_invalid_values() -> None:
    probe = _load_probe()

    assert probe.tick_bps(0.001, 2.0) == pytest.approx(5.0)
    assert probe.tick_bps(0.1, 60_000.0) == pytest.approx(0.1 / 60_000.0 * 1e4)
    assert probe.tick_bps(None, 2.0) is None
    assert probe.tick_bps(0.001, 0.0) is None


def test_slippage_is_per_leg_and_floored() -> None:
    probe = _load_probe()
    model = _model()

    assert probe.slippage_bps(model, 2_000.0, 1_000_000.0) == pytest.approx(3.0)
    assert probe.slippage_bps(model, 2_000.0, 10_000_000.0) == pytest.approx(1.0)
    assert probe.slippage_bps(model, 1_000_000.0, 1_000_000.0) == pytest.approx(50.0)
    assert probe.slippage_bps(model, 2_000.0, None) is None


def test_participation_uses_the_bottleneck_leg() -> None:
    probe = _load_probe()
    rows = [
        {
            "participation": {
                "2000": {"spot": 0.02, "perp": 0.002, "bottleneck": 0.02}
            }
        },
        {
            "participation": {
                "2000": {"spot": 0.04, "perp": 0.004, "bottleneck": 0.04}
            }
        },
    ]

    stats = probe._participation_stats(rows, 2_000.0)

    assert stats["bottleneck"]["median"] == pytest.approx(0.03)
    assert stats["share_over_1pct"] == pytest.approx(1.0)
    assert stats["share_over_5pct"] == pytest.approx(0.0)


def test_model_summary_counts_flips_and_unmeasured() -> None:
    probe = _load_probe()

    def row(
        gross: float,
        slip: float | None,
        cost: float | None,
        net: float | None,
        measured: bool = True,
    ) -> dict:
        return {
            "adv_measured": measured,
            "gross_bp": gross,
            "model": {
                "2000": {
                    "slip_total_bp": slip,
                    "cost_bp": cost,
                    "net_bp": net,
                }
            },
        }

    rows = [
        row(50.0, 4.0, 34.0, 16.0),
        row(35.0, 6.0, 36.0, -1.0),
        row(80.0, None, None, None, measured=False),
    ]

    summary = probe.summarize_model(
        rows, 2_000.0, fees_bp=30.0, floor_total_bp=4.0
    )

    assert summary["events"] == 2
    assert summary["unmeasured"] == 1
    assert summary["slippage_total_bp"]["median"] == pytest.approx(5.0)
    assert summary["flips_from_positive_floor_net"] == 1
    assert summary["positive_floor_net"] == 2


def test_build_event_rows_joins_both_legs_and_charges_fees() -> None:
    probe = _load_probe()
    from pares.backtest.costs import CostModel
    from pares.config.loaders import load_config

    root = Path(__file__).parents[2]
    cfg = load_config(root / "config")
    model = CostModel.from_config(cfg.costs)
    stamps = pd.date_range("2024-01-01", periods=31 * 24, freq="h", tz="UTC")
    frame = pd.DataFrame(
        {
            "ts": stamps,
            "open": 100.0,
            "close": 100.0,
            "volume_quote": 1_000_000.0,
            "trades": None,
        }
    )
    event = {
        "symbol": "BTC",
        "entry": "2024-01-31T00:00:00",
        "exit": "2024-01-31 08:00:00+00:00",
        "entry_basis_bp": 60.0,
        "gross_bp": 50.0,
        "direction": "short_basis",
    }

    diagnostics: dict[str, int] = {}
    rows = probe.build_event_rows(
        [event],
        {("spot", "BTC"): frame, ("perp", "BTC"): frame.copy()},
        {("spot", "BTC"): 0.1, ("perp", "BTC"): 0.1},
        model,
        cfg,
        notionals=(2_000.0,),
        diagnostics=diagnostics,
    )

    assert len(rows) == 1
    assert diagnostics == {"input": 1, "included": 1, "discarded": 0}
    row = rows[0]
    fees_bp, _, _ = probe.cost_terms(cfg)
    assert row["adv_measured"] is True
    assert row["spot_adv_usd"] == pytest.approx(24_000_000.0)
    assert fees_bp == pytest.approx(30.0)
    assert row["model"]["2000"]["slip_total_bp"] == pytest.approx(4.0)
    assert row["model"]["2000"]["cost_bp"] == pytest.approx(34.0)
    assert row["model"]["2000"]["net_bp"] == pytest.approx(16.0)
    assert row["participation"]["2000"]["bottleneck"] == pytest.approx(0.002)
    assert row["spot_tick_bp"] == pytest.approx(10.0)
    assert row["tick_gt_floor"] is True


def test_notionals_generator_is_consumed_for_every_event() -> None:
    probe = _load_probe()
    from pares.backtest.costs import CostModel
    from pares.config.loaders import load_config

    root = Path(__file__).parents[2]
    cfg = load_config(root / "config")
    model = CostModel.from_config(cfg.costs)
    stamps = pd.date_range("2024-01-01", periods=32 * 24, freq="h", tz="UTC")
    frame = pd.DataFrame(
        {"ts": stamps, "open": 100.0, "volume_quote": 1_000_000.0}
    )
    base = {
        "symbol": "BTC",
        "entry": "2024-01-31T00:00:00",
        "exit": "2024-01-31T08:00:00",
        "entry_basis_bp": 60.0,
        "gross_bp": 50.0,
        "direction": "short_basis",
    }
    events = [dict(base), dict(base, entry="2024-02-01T00:00:00")]

    rows = probe.build_event_rows(
        events,
        {("spot", "BTC"): frame, ("perp", "BTC"): frame.copy()},
        {("spot", "BTC"): 0.1, ("perp", "BTC"): 0.1},
        model,
        cfg,
        notionals=(notional for notional in (2_000.0,)),
        diagnostics={},
    )

    assert [list(row["model"]) for row in rows] == [["2000"], ["2000"]]
    assert [list(row["participation"]) for row in rows] == [["2000"], ["2000"]]

    summary = probe.summarize(
        rows,
        (notional for notional in (2_000.0,)),
        fees_bp=30.0,
        floor_total_bp=4.0,
        min_adv_usd=25_000_000.0,
        project_notional=2_000.0,
    )

    assert list(summary["model"]) == ["2000"]
    assert list(summary["liquidity"]["participation"]) == ["2000"]


def test_default_notionals_stop_before_the_slippage_cap_saturates() -> None:
    probe = _load_probe()

    assert probe.DEFAULT_NOTIONALS == (2_000.0, 25_000.0, 100_000.0)
    assert 1_000_000.0 not in probe.DEFAULT_NOTIONALS


def test_data_gap_audit_checks_1m_and_orderbook_columns(tmp_path: Path) -> None:
    probe = _load_probe()
    folder = tmp_path / "lake" / "okx" / "spot" / "BTC"
    folder.mkdir(parents=True)
    pd.DataFrame({"open_ts": [1], "trades": [None]}).to_parquet(
        folder / "1h.parquet", index=False
    )
    pd.DataFrame({"open_ts": [1], "close": [1.0]}).to_parquet(
        folder / "1m.parquet", index=False
    )
    pd.DataFrame({"bid": [1.0], "ask": [1.1]}).to_parquet(
        folder / "l2.parquet", index=False
    )
    pd.DataFrame({"price": [1.0], "size": [2.0]}).to_parquet(
        folder / "prints.parquet", index=False
    )

    gaps = probe.audit_data_gaps(tmp_path / "lake")

    assert gaps["has_1m"] is True
    assert gaps["has_quotes"] is True
    assert gaps["has_orderbook"] is False
    assert gaps["has_orderbook_files"] is True
    assert gaps["has_trade_files"] is True
    assert gaps["trade_columns"] == ["price", "size"]
    assert gaps["has_trade_prints"] is True
    assert gaps["has_depth_columns"] is False
    assert gaps["depth_columns"] == []
    assert gaps["quote_columns"] == ["ask", "bid"]
    assert gaps["files"] == 1
    assert gaps["parquet_files"] == 4
    assert any(path.endswith("l2.parquet") for path in gaps["orderbook_files"])
    assert any(path.endswith("prints.parquet") for path in gaps["trade_files"])
    assert not any(
        path.endswith("prints.parquet") for path in gaps["orderbook_files"]
    )
    assert gaps["scope"] == "lake local; no se consultó un proveedor externo"


def test_orderbook_filename_without_depth_is_only_a_candidate(tmp_path: Path) -> None:
    probe = _load_probe()
    folder = tmp_path / "lake" / "okx" / "spot" / "BTC"
    folder.mkdir(parents=True)
    pd.DataFrame({"open_ts": [1], "trades": [None]}).to_parquet(
        folder / "1h.parquet", index=False
    )
    pd.DataFrame({"foo": [1]}).to_parquet(folder / "book.parquet", index=False)

    gaps = probe.audit_data_gaps(tmp_path / "lake")

    assert gaps["has_orderbook_files"] is True
    assert gaps["has_orderbook"] is False
    assert gaps["has_depth_columns"] is False


def test_depth_columns_mark_a_verified_orderbook(tmp_path: Path) -> None:
    probe = _load_probe()
    folder = tmp_path / "lake" / "okx" / "spot" / "BTC"
    folder.mkdir(parents=True)
    pd.DataFrame({"open_ts": [1], "trades": [None]}).to_parquet(
        folder / "1h.parquet", index=False
    )
    pd.DataFrame({"bids": [[[1.0, 1.0]]], "asks": [[[2.0, 1.0]]]}).to_parquet(
        folder / "book.parquet", index=False
    )

    gaps = probe.audit_data_gaps(tmp_path / "lake")

    assert gaps["has_orderbook"] is True
    assert gaps["has_depth_columns"] is True
    assert gaps["depth_columns"] == ["asks", "bids"]


def test_build_event_rows_reports_discards_instead_of_crashing() -> None:
    probe = _load_probe()
    from pares.backtest.costs import CostModel
    from pares.config.loaders import load_config

    root = Path(__file__).parents[2]
    cfg = load_config(root / "config")
    model = CostModel.from_config(cfg.costs)
    stamps = pd.date_range("2024-01-01", periods=31 * 24, freq="h", tz="UTC")
    frame = pd.DataFrame(
        {
            "ts": stamps,
            "open": 100.0,
            "close": 100.0,
            "volume_quote": 1_000_000.0,
            "trades": None,
        }
    )
    base = {
        "symbol": "BTC",
        "entry": "2024-01-31T00:00:00",
        "exit": "2024-01-31T08:00:00",
        "entry_basis_bp": 60.0,
        "gross_bp": 50.0,
        "direction": "short_basis",
    }
    nan_frame = frame.copy()
    nan_frame["volume_quote"] = float("nan")
    events = [
        dict(base, direction="flat"),
        dict(base, entry="2024-02-01T00:00:00"),
        dict(base, symbol="ETH"),
        {key: value for key, value in base.items() if key != "gross_bp"},
        dict(base, symbol="NAN"),
    ]
    diagnostics: dict[str, int] = {}
    discard_details: list[dict[str, object]] = []

    rows = probe.build_event_rows(
        events,
        {
            ("spot", "BTC"): frame,
            ("perp", "BTC"): frame.copy(),
            ("spot", "NAN"): nan_frame,
            ("perp", "NAN"): nan_frame.copy(),
        },
        {},
        model,
        cfg,
        notionals=(2_000.0,),
        diagnostics=diagnostics,
        discard_details=discard_details,
    )

    assert rows == []
    assert diagnostics["input"] == 5
    assert diagnostics["included"] == 0
    assert diagnostics["discarded"] == 5
    assert diagnostics["invalid_direction"] == 1
    assert diagnostics["missing_bar"] == 1
    assert diagnostics["missing_leg"] == 1
    assert diagnostics["invalid_event_fields"] == 1
    assert diagnostics["non_finite_bar"] == 1
    assert {detail["reason"] for detail in discard_details} == {
        "invalid_direction",
        "missing_bar",
        "missing_leg",
        "invalid_event_fields",
        "non_finite_bar",
    }
    assert len(discard_details) == 5


def test_tick_snapshot_uses_only_usdt_contracts(tmp_path: Path) -> None:
    probe = _load_probe()
    path = tmp_path / "okx_instruments_1.json"
    path.write_text(
        json.dumps(
            {
                "captured_ms": 1,
                "instruments": [
                    {
                        "market": "spot",
                        "symbol": "BTC",
                        "inst_id": "BTC-USDT",
                        "tick_size": 0.1,
                    },
                    {
                        "market": "spot",
                        "symbol": "BTC",
                        "inst_id": "BTC-EUR",
                        "tick_size": 1.0,
                    },
                    {
                        "market": "perp",
                        "symbol": "BTC",
                        "inst_id": "BTC-USDT-SWAP",
                        "tick_size": 0.1,
                    },
                ],
            }
        ),
        encoding="utf-8",
    )

    ticks, latest = probe.load_tick_sizes(tmp_path)

    assert latest == path
    assert ticks == {("spot", "BTC"): 0.1, ("perp", "BTC"): 0.1}

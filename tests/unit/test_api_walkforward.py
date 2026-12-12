"""The walk-forward panel reads the newest saved study, not live data."""

from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path

from fastapi.testclient import TestClient

from pares.api.app import create_app
from pares.config.loaders import load_config


def _client(tmp_path: Path) -> TestClient:
    cfg = load_config("config")
    (tmp_path / "data" / "reports").mkdir(parents=True)
    report = {
        "meta": {"generated": "2026-12-11T00:00:00+00:00"},
        "windows": [
            {
                "index": 0,
                "is_start": "2025-07-05",
                "is_end": "2026-01-01",
                "oos_start": "2026-01-01",
                "oos_end": "2026-01-30",
                "net_usd": 120.5,
                "gross_usd": 140.0,
                "fees_usd": 5.0,
                "slippage_usd": 14.5,
                "funding_usd": 0.0,
                "end_equity_usd": 10120.5,
                "trades": 4,
                "passed": True,
                "killed": False,
            },
            {
                "index": 1,
                "is_start": "2025-07-05",
                "is_end": "2026-01-31",
                "oos_start": "2026-01-31",
                "oos_end": "2026-03-01",
                "net_usd": -20.5,
                "gross_usd": -10.0,
                "fees_usd": 2.0,
                "slippage_usd": 8.5,
                "funding_usd": 0.0,
                "end_equity_usd": 10100.0,
                "trades": 2,
                "passed": False,
                "killed": True,
            },
        ],
        "trades": [
            {"window": 0, "net_usd": 80.0, "a": "BTC", "b": "ETH", "fees_usd": 4.0, "slippage_usd": 10.0, "funding_usd": -1.0},
            {"window": 0, "net_usd": -20.0, "a": "BTC", "b": "SOL", "fees_usd": 2.0, "slippage_usd": 8.0, "funding_usd": 0.0},
            {"window": 1, "net_usd": 10.0, "a": "ETH", "b": "SOL", "fees_usd": 1.0, "slippage_usd": 2.0, "funding_usd": 0.0},
            {"window": 1, "net_usd": -30.0, "a": "BTC", "b": "ETH", "fees_usd": 3.0, "slippage_usd": 5.0, "funding_usd": 1.0},
        ],
    }
    (tmp_path / "data" / "reports" / "walkforward_demo.json").write_text(
        json.dumps(report), encoding="utf-8"
    )
    return TestClient(create_app(replace(cfg, root=tmp_path)))


def test_walkforward_endpoint_returns_one_bar_per_oos_window(tmp_path: Path) -> None:
    payload = _client(tmp_path).get("/api/walkforward").json()

    assert payload["available"] is True
    assert payload["source"] == "walkforward_demo.json"
    assert payload["summary"] == {
        "windows": 2,
        "net_usd": 100.0,
        "passed_windows": 1,
        "killed_windows": 1,
        "cost_usd": 35.0,
        "symbols": 3,
    }
    assert [row["net_usd"] for row in payload["windows"]] == [120.5, -20.5]
    assert [row["net_5x_usd"] for row in payload["windows"]] == [42.5, -62.5]
    assert payload["windows"][0]["cumulative_usd"] == 120.5
    assert payload["windows"][1]["cumulative_usd"] == 100.0
    assert payload["windows"][0]["is_start"] == "2025-07-05"
    assert payload["windows"][0]["pf"] == 4.0
    assert payload["windows"][1]["pf"] == 0.3333
    assert [row["symbol"] for row in payload["cost_by_symbol"]] == ["BTC", "ETH", "SOL"]
    assert payload["cost_by_symbol"][0] == {
        "symbol": "BTC",
        "legs": 3,
        "wins": 1,
        "losses": 2,
        "win_rate": 0.3333,
        "fees_usd": 4.5,
        "slippage_usd": 11.5,
        "funding_usd": 0.0,
        "cost_usd": 16.0,
        "net_usd": 15.0,
        "drawdown_usd": 25.0,
        "share": 0.4571,
    }
    assert payload["cost_by_symbol"][1]["win_rate"] == 0.6667
    assert payload["cost_by_symbol"][2]["win_rate"] == 0.5
    assert payload["cost_by_symbol"][1]["cost_usd"] == 12.5
    assert payload["cost_by_symbol"][1]["drawdown_usd"] == 15.0
    assert payload["cost_by_symbol"][2]["cost_usd"] == 6.5
    assert payload["cost_by_symbol"][2]["drawdown_usd"] == 10.0
    assert payload["worst_window_alerts"] == [
        {"symbol": "BTC", "window": 2, "window_index": 1,
         "net_usd": -15.0, "prior_worst_usd": 30.0},
        {"symbol": "ETH", "window": 2, "window_index": 1,
         "net_usd": -10.0, "prior_worst_usd": 40.0},
    ]


def test_a_report_without_a_cost_bill_does_not_invent_5x(tmp_path: Path) -> None:
    client = _client(tmp_path)
    path = tmp_path / "data" / "reports" / "walkforward_demo.json"
    report = json.loads(path.read_text(encoding="utf-8"))
    report["windows"][0].pop("fees_usd")
    path.write_text(json.dumps(report), encoding="utf-8")

    payload = client.get("/api/walkforward").json()

    assert payload["windows"][0]["net_5x_usd"] is None
    assert payload["windows"][1]["net_5x_usd"] == -62.5


def test_trades_without_both_legs_do_not_invent_symbol_costs(tmp_path: Path) -> None:
    client = _client(tmp_path)
    path = tmp_path / "data" / "reports" / "walkforward_demo.json"
    report = json.loads(path.read_text(encoding="utf-8"))
    report["trades"].append({"window": 0, "net_usd": 1.0, "fees_usd": "bad"})
    path.write_text(json.dumps(report), encoding="utf-8")

    payload = client.get("/api/walkforward").json()

    assert payload["cost_by_symbol"][0]["symbol"] == "BTC"
    assert payload["cost_by_symbol"][0]["drawdown_usd"] == 25.0
    assert payload["summary"]["symbols"] == 3


def test_walkforward_endpoint_explains_an_empty_directory(tmp_path: Path) -> None:
    cfg = load_config("config")
    (tmp_path / "data" / "reports").mkdir(parents=True)
    client = TestClient(create_app(replace(cfg, root=tmp_path)))

    payload = client.get("/api/walkforward").json()

    assert payload["available"] is False
    assert payload["windows"] == []
    assert payload["worst_window_alerts"] == []
    assert payload["reason"] == "no saved walk-forward report"


def test_the_dashboard_has_the_walkforward_panel(tmp_path: Path) -> None:
    client = _client(tmp_path)
    page = client.get("/").text
    script = client.get("/static/app.js").text

    assert 'id="walkforward-panel"' in page
    assert 'id="walkforward-chart"' in page
    assert 'id="walkforward-table"' in page
    assert 'id="walkforward-cost-table"' in page
    assert 'id="walkforward-edge-table"' in page
    assert "Cost and drawdown by symbol" in page
    assert "Best and worst symbols by net result" in page
    assert "Out-of-sample result for each window" in page
    assert "Walk-forward windows" in page
    assert "/api/walkforward" in script
    assert "loadWalkforward" in script

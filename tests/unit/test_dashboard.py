"""The overview must be honest about where each row came from."""

from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path

import pandas as pd

from pares.api.data import DashboardData, build_edges
from pares.config.loaders import AppConfig, load_config

VENUE = "okx"
TF = "1h"


def _cfg(tmp_path: Path) -> AppConfig:
    cfg = load_config("config")
    (tmp_path / "data" / "lake").mkdir(parents=True)
    (tmp_path / "data" / "quality").mkdir(parents=True)
    return replace(cfg, root=tmp_path)


def _write_report(cfg: AppConfig, checks: list[dict]) -> None:
    payload = {
        "run_id": "20260101T000000Z",
        "generated_at": "2026-01-01T00:00:00+00:00",
        "passed": True,
        "checks": checks,
    }
    (cfg.quality_dir / "20260101T000000Z.json").write_text(json.dumps(payload), encoding="utf-8")


def _bar_entry(spec, market: str) -> dict:
    return {
        "name": f"{VENUE}/{market}/{spec.symbol}/{TF}",
        "rows": 100,
        "coverage": 1.0,
        "max_gap_bars": 0,
        "last_ts": 1_700_000_000_000,
        "passed": True,
        "failures": [],
    }


def _funding_entry(spec) -> dict:
    return {
        "name": f"{VENUE}/funding/{spec.symbol}",
        "rows": 50,
        "last_ts": 1_700_000_000_000,
        "interval_h": 8,
        "passed": True,
        "failures": [],
    }


def test_build_edges_keeps_pairs_found_from_either_side() -> None:
    # A's strongest partner is C, so the A-B pair only shows up in B's ranking.
    # Filtering by "left < right" would drop it and leave B isolated.
    corr = pd.DataFrame(
        [[1.0, 0.9, 0.95], [0.9, 1.0, 0.1], [0.95, 0.1, 1.0]],
        index=["A", "B", "C"],
        columns=["A", "B", "C"],
    )
    edges = build_edges(corr, min_rho=0.45, top=1)
    pairs = {tuple(sorted((edge["a"], edge["b"]))) for edge in edges}
    assert pairs == {("A", "B"), ("A", "C")}
    assert len(edges) == 2


def test_build_edges_deduplicates_and_filters_by_threshold() -> None:
    corr = pd.DataFrame(
        [[1.0, 0.8], [0.8, 1.0]], index=["A", "B"], columns=["A", "B"]
    )
    assert build_edges(corr, min_rho=0.45, top=3) == [{"a": "A", "b": "B", "rho": 0.8}]
    assert build_edges(corr, min_rho=0.9, top=3) == []


def test_empty_lake_reports_missing_not_failed(tmp_path: Path) -> None:
    cfg = _cfg(tmp_path)
    overview = DashboardData(cfg).overview()

    assert overview["series_source"] == "live"
    assert overview["quality"] is None
    assert len(overview["series"]) == 2 * len(cfg.universe.symbols)
    assert all(row["rows"] == 0 for row in overview["series"])
    assert all(row["failures"] == ["sin datos"] for row in overview["series"])
    assert overview["funding"] == []


def test_full_report_is_used_without_reading_the_lake(tmp_path: Path) -> None:
    cfg = _cfg(tmp_path)
    checks = []
    for spec in cfg.universe.symbols:
        checks.append(_bar_entry(spec, "spot"))
        checks.append(_bar_entry(spec, "perp"))
        checks.append(_funding_entry(spec))
    _write_report(cfg, checks)

    overview = DashboardData(cfg).overview()

    assert overview["series_source"] == "report"
    assert len(overview["series"]) == 2 * len(cfg.universe.symbols)
    assert len(overview["funding"]) == len(cfg.universe.symbols)
    assert overview["last_bar_ts"] == 1_700_000_000_000
    assert overview["quality"]["checks"] == len(checks)


def test_partial_report_is_labelled_mixed(tmp_path: Path) -> None:
    cfg = _cfg(tmp_path)
    only_btc = next(spec for spec in cfg.universe.symbols if spec.symbol == "BTC")
    _write_report(cfg, [_bar_entry(only_btc, "spot")])

    overview = DashboardData(cfg).overview()

    assert overview["series_source"] == "mixed"
    btc = next(row for row in overview["series"] if row["symbol"] == "BTC" and row["market"] == "spot")
    eth = next(row for row in overview["series"] if row["symbol"] == "ETH" and row["market"] == "spot")
    assert btc["rows"] == 100
    assert eth["rows"] == 0

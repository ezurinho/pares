"""The overview must be honest about where each row came from."""

from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path

import pandas as pd

from pares.api.data import DashboardData, build_edges
from pares.config.loaders import AppConfig, load_config
from pares.evidence import MANIFEST_LABELS
from pares.manifest import build_manifest, write_manifest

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
    assert all(row["failures"] == ["no data"] for row in overview["series"])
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


def _saved_report(
    cfg: AppConfig, name: str, *, evidence: bool
) -> tuple[Path, dict | None]:
    directory = cfg.reports_dir
    directory.mkdir(parents=True, exist_ok=True)
    meta: dict = {
        "generated": "2026-01-01T00:00:00+00:00",
        "commit": "abc123",
        "command": "walkforward",
    }
    block = None
    if evidence:
        block = {
            "run_id": f"run-{name}",
            "generated": "2026-01-01T00:00:00+00:00",
            "command": "walkforward",
            "git": {"commit": "abc123", "branch": "master", "dirty": False},
            "config_sha256": "1" * 64,
            "source_sha256": "2" * 64,
        }
        meta["evidence"] = block
    path = directory / name
    path.write_text(json.dumps({"meta": meta}), encoding="utf-8")
    return path, block


def _write_sidecar(path: Path, evidence: dict) -> None:
    write_manifest(path, build_manifest(evidence, kind="walkforward", report_path=path))


def test_reports_panel_says_so_without_a_reports_directory(tmp_path: Path) -> None:
    payload = DashboardData(_cfg(tmp_path)).reports()

    assert payload["available"] is False
    assert "reports directory" in payload["reason"]
    assert payload["reports"] == []
    assert payload["summary"]["reports"] == 0


def test_reports_panel_uses_the_inventory_for_manifest_statuses(tmp_path: Path) -> None:
    cfg = _cfg(tmp_path)
    verified, block = _saved_report(cfg, "walkforward_ok.json", evidence=True)
    _write_sidecar(verified, block)
    _saved_report(cfg, "walkforward_missing.json", evidence=True)
    _saved_report(cfg, "walkforward_absent.json", evidence=False)
    edited, block = _saved_report(cfg, "walkforward_edited.json", evidence=True)
    _write_sidecar(edited, block)
    edited.write_text(
        edited.read_text(encoding="utf-8").replace("abc123", "def456"),
        encoding="utf-8",
    )

    payload = DashboardData(cfg).reports()

    assert payload["available"] is True
    assert payload["summary"] == {
        "reports": 4,
        "verified": 1,
        "missing": 1,
        "mismatched": 1,
        "absent": 1,
        "with_provenance": 3,
    }
    assert {row["report"]: row["status"] for row in payload["reports"]} == {
        "walkforward_ok.json": "ok",
        "walkforward_missing.json": "missing",
        "walkforward_absent.json": "absent",
        "walkforward_edited.json": "invalid",
    }
    # The label is the presenter's, not the panel's: one mapping decides it.
    assert {row["report"]: row["label"] for row in payload["reports"]} == {
        "walkforward_ok.json": MANIFEST_LABELS["ok"]["label"],
        "walkforward_missing.json": MANIFEST_LABELS["missing"]["label"],
        "walkforward_absent.json": MANIFEST_LABELS["absent"]["label"],
        "walkforward_edited.json": MANIFEST_LABELS["invalid"]["label"],
    }
    # The age follows each sidecar's mtime; no sidecar means no age to state.
    assert {row["report"]: row["age"] for row in payload["reports"]} == {
        "walkforward_ok.json": "<1h",
        "walkforward_missing.json": "unknown",
        "walkforward_absent.json": "unknown",
        "walkforward_edited.json": "<1h",
    }
    # Missing or mismatched is not a dead end: the panel names the command
    # that writes the sidecars, and only when there is one to write.
    assert "pares evidence manifests --write" in payload["hint"]


def test_reports_panel_hides_the_hint_when_every_manifest_verifies(tmp_path: Path) -> None:
    cfg = _cfg(tmp_path)
    verified, block = _saved_report(cfg, "walkforward_ok.json", evidence=True)
    _write_sidecar(verified, block)
    _saved_report(cfg, "walkforward_absent.json", evidence=False)

    payload = DashboardData(cfg).reports()

    assert payload["summary"]["verified"] == 1
    assert payload["summary"]["absent"] == 1
    assert payload["hint"] is None


def test_reports_panel_hint_ignores_absent_reports(tmp_path: Path) -> None:
    cfg = _cfg(tmp_path)
    _saved_report(cfg, "walkforward_absent.json", evidence=False)

    payload = DashboardData(cfg).reports()

    assert payload["summary"]["missing"] == 0
    assert payload["summary"]["mismatched"] == 0
    assert payload["hint"] is None

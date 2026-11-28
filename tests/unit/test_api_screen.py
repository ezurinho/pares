"""The screening panel reads saved JSON reports; it must never invent one."""

from __future__ import annotations

import json
import os
from dataclasses import replace
from pathlib import Path

from fastapi.testclient import TestClient

from pares.api.app import create_app
from pares.config.loaders import AppConfig, load_config


def _cfg(tmp_path: Path) -> AppConfig:
    cfg = load_config("config")
    (tmp_path / "data" / "lake").mkdir(parents=True)
    (tmp_path / "data" / "reports").mkdir(parents=True)
    return replace(cfg, root=tmp_path)


def _pair(passed: bool) -> dict:
    return {
        "a": "SOL",
        "b": "ADA",
        "corr": 0.81,
        "eg_stat": -3.4,
        "eg_p": 0.0008,
        "reverse_eg_p": 0.099,
        "beta": 1.098,
        "beta_tls": 1.279,
        "beta_divergence": 0.164,
        "beta_divergent": False,
        "flagged_for_beta": False,
        "direction_dependent": False,
        "q": 0.0114,
        "half_life_days": 4.06,
        "adf_p": 0.0001,
        "kpss_p": 0.1,
        "phi": 0.92,
        "phi_tstat": -4.1,
        "ou_r2": 0.31,
        "n": 180,
        "passed": passed,
    }


def _report(start_ms: int, days: int, *, universe: dict | None = None) -> dict:
    payload = {
        "window": {
            "venue": "okx",
            "market": "perp",
            "start_ms": start_ms,
            "end_ms": start_ms + days * 86_400_000,
            "days": days,
            "daily_closes": days,
        },
        "params": {"min_corr": 0.5},
        "stages": {
            "symbols": 2,
            "dropped": [],
            "no_data": [],
            "pairs_total": 1,
            "pairs_corr": 1,
            "pairs_tested": 1,
            "eg_pass": 1,
            "fdr_pass": 1,
            "ou_pass": 1,
            "stationarity_pass": 1,
            "beta_flagged": 0,
            "direction_dependent_passed": 0,
            "passed": 1,
        },
        "pairs": [_pair(True)],
    }
    if universe is not None:
        payload["universe"] = universe
    return payload


def _write(cfg: AppConfig, name: str, payload: dict, mtime: int) -> None:
    path = cfg.reports_dir / name
    path.write_text(json.dumps(payload), encoding="utf-8")
    os.utime(path, (mtime, mtime))


def _universe() -> dict:
    return {
        "enabled": True,
        "declared": 2,
        "declared_symbols": ["SOL", "ADA"],
        "included_count": 2,
        "included": ["SOL", "ADA"],
        "decisions": [],
        "reason_counts": {"included": 2},
        "snapshot": {"path": "okx_instruments_test.json"},
    }


def test_screen_returns_latest_and_lists_windows(tmp_path: Path) -> None:
    cfg = _cfg(tmp_path)
    client = TestClient(create_app(cfg))
    _write(
        cfg,
        "screen_okx_perp_2023-01-01_180d.json",
        _report(1_672_531_200_000, 180, universe=_universe()),
        1_700_000_000,
    )
    _write(
        cfg,
        "screen_okx_perp_2024-01-01_90d.json",
        _report(1_704_067_200_000, 90, universe=_universe()),
        1_700_000_100,
    )

    response = client.get("/api/screen")
    assert response.status_code == 200
    payload = response.json()

    assert payload["selected"] == "screen_okx_perp_2024-01-01_90d"
    assert [window["id"] for window in payload["windows"]] == [
        "screen_okx_perp_2024-01-01_90d",
        "screen_okx_perp_2023-01-01_180d",
    ]
    assert payload["windows"][0]["label"] == "2024-01-01 · 90 d · OKX perp"
    report = payload["report"]
    assert report["stages"]["passed"] == 1
    assert report["universe"]["included_count"] == 2
    pair = report["pairs"][0]
    assert pair["beta"] == 1.098
    assert pair["beta_tls"] == 1.279
    assert pair["q"] == 0.0114
    assert pair["half_life_days"] == 4.06
    assert pair["adf_p"] == 0.0001
    assert pair["kpss_p"] == 0.1
    assert pair["passed"] is True


def test_screen_window_parameter_selects_a_saved_run(tmp_path: Path) -> None:
    cfg = _cfg(tmp_path)
    client = TestClient(create_app(cfg))
    _write(
        cfg,
        "screen_okx_perp_2023-01-01_180d.json",
        _report(1_672_531_200_000, 180, universe=_universe()),
        1_700_000_000,
    )
    _write(
        cfg,
        "screen_okx_perp_2024-01-01_90d.json",
        _report(1_704_067_200_000, 90, universe=_universe()),
        1_700_000_100,
    )

    response = client.get("/api/screen?window=screen_okx_perp_2023-01-01_180d")
    assert response.status_code == 200
    payload = response.json()
    assert payload["selected"] == "screen_okx_perp_2023-01-01_180d"
    assert payload["report"]["window"]["days"] == 180


def test_screen_without_reports_is_an_empty_state(tmp_path: Path) -> None:
    cfg = _cfg(tmp_path)
    response = TestClient(create_app(cfg)).get("/api/screen")

    assert response.status_code == 200
    assert response.json() == {
        "windows": [],
        "selected": None,
        "saved_at": None,
        "report": None,
    }


def test_screen_ignores_malformed_reports(tmp_path: Path) -> None:
    cfg = _cfg(tmp_path)
    (cfg.reports_dir / "screen_okx_perp_2023-01-01_180d.json").write_text(
        "{not json", encoding="utf-8"
    )
    response = TestClient(create_app(cfg)).get("/api/screen")

    assert response.status_code == 200
    assert response.json()["windows"] == []


def test_screen_old_report_without_universe_is_honest(tmp_path: Path) -> None:
    cfg = _cfg(tmp_path)
    report = _report(1_672_531_200_000, 180)
    report["stages"].pop("stationarity_pass", None)
    report["stages"].pop("direction_dependent_passed", None)
    report["pairs"][0].update(
        {"adf_p": None, "kpss_p": None, "flagged_for_beta": None, "direction_dependent": None}
    )
    _write(cfg, "screen_okx_spot_2023-01-01_180d.json", report, 1_700_000_000)

    payload = TestClient(create_app(cfg)).get("/api/screen").json()["report"]
    assert payload["universe"] is None
    assert "stationarity_pass" not in payload["stages"]
    assert payload["pairs"][0]["adf_p"] is None
    assert payload["pairs"][0]["flagged_for_beta"] is None


def test_screen_sanitizes_non_finite_values_and_null_pairs(tmp_path: Path) -> None:
    cfg = _cfg(tmp_path)
    report = _report(1_672_531_200_000, 180)
    report["pairs"] = [None, _pair(True)]
    report["pairs"][1]["beta"] = float("nan")
    report["stages"]["pairs_total"] = float("inf")
    _write(cfg, "screen_okx_perp_2023-01-01_180d.json", report, 1_700_000_000)

    response = TestClient(create_app(cfg)).get("/api/screen")
    assert response.status_code == 200
    payload = response.json()["report"]
    assert len(payload["pairs"]) == 1
    assert payload["pairs"][0]["beta"] is None
    assert payload["stages"]["pairs_total"] is None


def test_screen_normalizes_a_legacy_report(tmp_path: Path) -> None:
    cfg = _cfg(tmp_path)
    report = _report(1_672_531_200_000, 180)
    report["stages"] = []
    report["pairs"] = {}
    report["universe"] = "old-schema"
    _write(cfg, "screen_okx_perp_2023-01-01_180d.json", report, 1_700_000_000)

    payload = TestClient(create_app(cfg)).get("/api/screen").json()["report"]
    assert payload["stages"] == {}
    assert payload["pairs"] == []
    assert payload["universe"] is None


def test_screen_ignores_an_impossible_window(tmp_path: Path) -> None:
    cfg = _cfg(tmp_path)
    report = _report(1_672_531_200_000, 180)
    report["window"]["start_ms"] = 10**30
    _write(cfg, "screen_okx_perp_2023-01-01_180d.json", report, 1_700_000_000)

    payload = TestClient(create_app(cfg)).get("/api/screen").json()
    assert payload["windows"] == []


def test_screen_unknown_window_is_404(tmp_path: Path) -> None:
    cfg = _cfg(tmp_path)
    _write(
        cfg,
        "screen_okx_perp_2023-01-01_180d.json",
        _report(1_672_531_200_000, 180, universe=_universe()),
        1_700_000_000,
    )

    response = TestClient(create_app(cfg)).get("/api/screen?window=../../etc/passwd")
    assert response.status_code == 404

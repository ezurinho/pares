"""The dashboard API must answer without a populated lake and reject bad symbols."""

from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path

from fastapi.testclient import TestClient

from pares.api.app import create_app
from pares.config.loaders import load_config
from pares.manifest import build_manifest, write_manifest


def _client() -> TestClient:
    return TestClient(create_app(load_config("config")))


def _empty_client(tmp_path: Path) -> TestClient:
    cfg = load_config("config")
    (tmp_path / "data" / "lake").mkdir(parents=True)
    (tmp_path / "data" / "quality").mkdir(parents=True)
    return TestClient(create_app(replace(cfg, root=tmp_path)))


def test_health_reports_paper_mode() -> None:
    response = _client().get("/api/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "mode": "paper"}


def test_unknown_symbol_is_404() -> None:
    assert _client().get("/api/series/NOPE").status_code == 404


def test_bad_market_is_400() -> None:
    assert _client().get("/api/series/BTC?market=futures").status_code == 400


def test_graph_without_lake_has_nodes_and_no_edges(tmp_path: Path) -> None:
    response = _empty_client(tmp_path).get("/api/graph")
    assert response.status_code == 200
    payload = response.json()
    assert len(payload["nodes"]) == 23
    assert payload["edges"] == []
    assert payload["window_days"] == 90
    assert all(node["points"] == 0 for node in payload["nodes"])


def test_graph_cache_is_keyed_by_window(tmp_path: Path) -> None:
    client = _empty_client(tmp_path)
    assert client.get("/api/graph?days=30").json()["window_days"] == 30
    assert client.get("/api/graph?days=365").json()["window_days"] == 365
    assert client.get("/api/graph?days=30").json()["window_days"] == 30


def test_index_is_served() -> None:
    response = _client().get("/")
    assert response.status_code == 200
    assert "Pares" in response.text


def test_index_has_the_selection_panel() -> None:
    client = _client()
    text = client.get("/").text
    app = client.get("/static/app.js").text
    screen = client.get("/static/screen.js").text
    assert 'id="screen-panel"' in text
    assert 'id="screen-window"' in text
    assert '<html lang="en">' in text
    assert "Pair screening" in text
    assert "/api/screen" in app
    assert "window.ParesScreen.create" in app
    assert "window.ParesScreen = { create }" in screen
    assert text.index("/static/screen.js") < text.index("/static/app.js")


def test_index_has_the_reports_panel() -> None:
    client = _client()
    text = client.get("/").text
    app = client.get("/static/app.js").text
    assert 'id="reports-panel"' in text
    assert 'id="reports-rows"' in text
    assert "Saved reports" in text
    assert ">Age</th>" in text
    assert "/api/reports" in app


def test_reports_endpoint_without_a_directory_is_labelled(tmp_path: Path) -> None:
    response = _empty_client(tmp_path).get("/api/reports")

    assert response.status_code == 200
    payload = response.json()
    assert payload["available"] is False
    assert payload["reports"] == []
    assert payload["summary"]["verified"] == 0


def test_reports_endpoint_reuses_the_inventory(tmp_path: Path) -> None:
    cfg = load_config("config")
    for sub in ("data/lake", "data/quality", "data/reports"):
        (tmp_path / sub).mkdir(parents=True)
    block = {
        "run_id": "run-ok",
        "generated": "2026-01-01T00:00:00+00:00",
        "command": "walkforward",
        "git": {"commit": "abc123", "branch": "master", "dirty": False},
        "config_sha256": "1" * 64,
        "source_sha256": "2" * 64,
    }
    report = tmp_path / "data" / "reports" / "walkforward_ok.json"
    report.write_text(json.dumps({"meta": {"evidence": block}}), encoding="utf-8")
    write_manifest(report, build_manifest(block, kind="walkforward", report_path=report))
    client = TestClient(create_app(replace(cfg, root=tmp_path)))

    payload = client.get("/api/reports").json()

    assert payload["available"] is True
    assert payload["summary"]["verified"] == 1
    assert payload["reports"][0]["report"] == "walkforward_ok.json"
    assert payload["reports"][0]["status"] == "ok"
    assert payload["reports"][0]["label"] == "verified"
    assert payload["reports"][0]["tone"] == "ok"
    assert payload["reports"][0]["age"] == "<1h"
    assert payload["reports"][0]["modified_at"]

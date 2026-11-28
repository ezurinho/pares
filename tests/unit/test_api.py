"""The dashboard API must answer without a populated lake and reject bad symbols."""

from __future__ import annotations

from fastapi.testclient import TestClient

from pares.api.app import create_app
from pares.config.loaders import load_config


def _client() -> TestClient:
    return TestClient(create_app(load_config("config")))


def test_health_reports_paper_mode() -> None:
    response = _client().get("/api/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "mode": "paper"}


def test_unknown_symbol_is_404() -> None:
    assert _client().get("/api/series/NOPE").status_code == 404


def test_bad_market_is_400() -> None:
    assert _client().get("/api/series/BTC?market=futures").status_code == 400


def test_index_is_served() -> None:
    response = _client().get("/")
    assert response.status_code == 200
    assert "Pares" in response.text

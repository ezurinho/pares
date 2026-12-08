"""The reports panel must work over a real socket, not only through ASGI.

`TestClient` calls the app in-process; it never binds a port, serializes a
response over HTTP or serves the static files. This test starts the same
`create_app` on loopback, waits until it is ready and fetches the panel, its
script and the JSON endpoint with a plain HTTP client. No browser is opened.
"""

from __future__ import annotations

import json
import socket
import threading
import time
from dataclasses import replace
from pathlib import Path
from urllib.request import urlopen

import uvicorn

from pares.api.app import create_app
from pares.config.loaders import load_config
from pares.manifest import build_manifest, write_manifest


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
        probe.bind(("127.0.0.1", 0))
        return int(probe.getsockname()[1])


def _get(url: str) -> tuple[int, str, str]:
    with urlopen(url, timeout=10) as response:  # noqa: S310 - loopback only
        return response.status, response.headers.get_content_type(), response.read().decode("utf-8")


def test_reports_answer_over_a_real_loopback_server(tmp_path: Path) -> None:
    cfg = load_config("config")
    (tmp_path / "data" / "lake").mkdir(parents=True)
    (tmp_path / "data" / "quality").mkdir(parents=True)
    reports = tmp_path / "data" / "reports"
    reports.mkdir(parents=True)
    block = {
        "run_id": "run-loopback",
        "generated": "2026-01-01T00:00:00+00:00",
        "command": "walkforward",
        "git": {"commit": "abc123", "branch": "master", "dirty": False},
        "config_sha256": "1" * 64,
        "source_sha256": "2" * 64,
    }
    report = reports / "walkforward_loopback.json"
    report.write_text(json.dumps({"meta": {"evidence": block}}), encoding="utf-8")
    write_manifest(report, build_manifest(block, kind="walkforward", report_path=report))
    app = create_app(replace(cfg, root=tmp_path))

    port = _free_port()
    server = uvicorn.Server(
        uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning")
    )
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    try:
        deadline = time.monotonic() + 10
        while not server.started:
            if time.monotonic() > deadline:
                raise AssertionError("the dashboard server did not start")
            time.sleep(0.02)

        status, kind, body = _get(f"http://127.0.0.1:{port}/api/reports")
        assert status == 200
        assert kind == "application/json"
        payload = json.loads(body)
        assert payload["available"] is True
        assert payload["summary"]["reports"] == 1
        assert set(payload["summary"]) >= {"verified", "missing", "mismatched", "absent"}
        assert payload["reports"][0]["label"] == "verified"
        assert payload["reports"][0]["tone"] == "ok"
        assert payload["reports"][0]["age"] == "<1h"
        assert payload["reports"][0]["modified_at"]
        assert payload["hint"] is None

        status, kind, html = _get(f"http://127.0.0.1:{port}/")
        assert status == 200
        assert kind == "text/html"
        assert 'id="reports-panel"' in html
        assert 'id="reports-rows"' in html

        status, kind, script = _get(f"http://127.0.0.1:{port}/static/app.js")
        assert status == 200
        assert kind in {"text/javascript", "application/javascript", "text/plain"}
        assert "/api/reports" in script
        assert "#reports-rows" in script
    finally:
        server.should_exit = True
        thread.join(timeout=10)


def test_host_header_guard(tmp_path: Path) -> None:
    from fastapi.testclient import TestClient

    cfg = replace(load_config("config"), root=tmp_path)
    client = TestClient(create_app(cfg))
    assert client.get("/api/health").status_code == 200
    assert client.get("/api/health", headers={"Host": "evil.example"}).status_code == 403
    assert client.get("/api/health", headers={"Host": "[bad"}).status_code == 403

    remote = TestClient(create_app(cfg, allowed_host="192.168.1.10"), base_url="http://192.168.1.10:8088")
    assert remote.get("/api/health").status_code == 200
    wildcard = TestClient(create_app(cfg, allowed_host="0.0.0.0"), base_url="http://192.168.1.10:8088")
    assert wildcard.get("/api/health").status_code == 200
    assert wildcard.get("/api/health", headers={"Host": "evil.example"}).status_code == 403

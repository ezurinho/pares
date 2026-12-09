from types import SimpleNamespace

from typer.testing import CliRunner

from pares.cli import app
from pares.commands import serve as serve_command


def test_serve_rejects_a_public_host_without_the_remote_flag(monkeypatch) -> None:
    def fail_load(_path):
        raise AssertionError("config must not load before the bind guard")

    monkeypatch.setattr(serve_command, "_load", fail_load)

    result = CliRunner().invoke(app, ["serve", "--host", "0.0.0.0"])

    assert result.exit_code == 2
    message = result.output + result.stderr
    assert "not a loopback address" in message
    assert "--allow-remote" in message


def test_serve_allows_a_public_host_with_the_remote_flag(monkeypatch) -> None:
    calls: dict[str, object] = {}
    monkeypatch.setattr(
        serve_command,
        "_load",
        lambda _path: SimpleNamespace(settings=SimpleNamespace(app_port=8765)),
    )
    seen: dict[str, object] = {}

    def fake_create_app(_cfg, allowed_host=None):
        seen["allowed_host"] = allowed_host
        return object()

    monkeypatch.setattr("pares.api.app.create_app", fake_create_app)
    monkeypatch.setattr(
        "uvicorn.run",
        lambda application, **kwargs: calls.update(application=application, **kwargs),
    )

    result = CliRunner().invoke(
        app, ["serve", "--host", "0.0.0.0", "--allow-remote"]
    )

    assert result.exit_code == 0
    assert "no authentication" in " ".join(result.output.split())
    assert calls["host"] == "0.0.0.0"
    assert calls["port"] == 8765
    assert seen["allowed_host"] == "0.0.0.0"


def test_serve_strips_the_port_from_a_public_host(monkeypatch) -> None:
    monkeypatch.setattr(
        serve_command,
        "_load",
        lambda _path: SimpleNamespace(settings=SimpleNamespace(app_port=8765)),
    )
    seen: dict[str, object] = {}

    def fake_create_app(_cfg, allowed_host=None):
        seen["allowed_host"] = allowed_host
        return object()

    monkeypatch.setattr("pares.api.app.create_app", fake_create_app)
    monkeypatch.setattr("uvicorn.run", lambda application, **kwargs: None)

    result = CliRunner().invoke(
        app,
        [
            "serve",
            "--host",
            "0.0.0.0",
            "--allow-remote",
            "--public-host",
            "pares.example:443",
        ],
    )

    assert result.exit_code == 0, result.output
    assert seen["allowed_host"] == "pares.example"

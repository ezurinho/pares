"""CLI commands: serve."""

from __future__ import annotations

from ipaddress import ip_address
from pathlib import Path
import typer
from pares.cli_helpers import (
    _load,
)
from pares.cli_helpers import console


def _is_loopback(host: str) -> bool:
    """Return whether a bind address stays on this machine."""
    candidate = host.strip().strip("[]")
    if candidate.lower() == "localhost":
        return True
    try:
        return ip_address(candidate).is_loopback
    except ValueError:
        return False


def serve(
    host: str = typer.Option("127.0.0.1", "--host", help="Loopback only by default."),
    port: int | None = typer.Option(None, "--port", help="Defaults to app_port in settings."),
    config_dir: Path = typer.Option(Path("config"), "--config-dir"),
    allow_remote: bool = typer.Option(
        False,
        "--allow-remote",
        help="Allow a non-loopback bind; the dashboard has no authentication and accepts only loopback, the bound host, or IP-literal hosts for a wildcard bind.",
    ),
    public_host: str | None = typer.Option(
        None,
        "--public-host",
        help="Host header a reverse proxy keeps; defaults to the bind address.",
    ),
) -> None:
    """Serve the read-only dashboard (price, funding, coverage)."""
    import uvicorn

    from pares.api.app import create_app

    loopback = _is_loopback(host)
    if not loopback and not allow_remote:
        typer.echo(
            f"Refusing {host!r}: not a loopback address. "
            "Pass --allow-remote to serve without authentication.",
            err=True,
        )
        raise typer.Exit(2)
    if not loopback:
        console.print(
            f"[yellow]Warning:[/yellow] the dashboard has no authentication; "
            f"binding to {host} exposes it to the network."
        )

    cfg = _load(config_dir)
    chosen = cfg.settings.app_port if port is None else port
    if not 1024 <= chosen <= 65535:
        raise typer.BadParameter("port must be between 1024 and 65535")
    allowed_host = (public_host or ("" if loopback else host)).strip().strip("[]").lower()
    application = create_app(cfg, allowed_host=allowed_host)
    console.print(f"[bold]Pares[/bold] · paper · http://{host}:{chosen}")
    uvicorn.run(application, host=host, port=chosen, log_level="warning")


def register(app: typer.Typer) -> None:
    """Attach the commands to the root app."""
    app.command()(serve)

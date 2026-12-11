"""FastAPI application serving the dashboard and a read-only JSON API.

Bound to loopback by design: the UI has no authentication because it is never
exposed directly. On the VPS it is published behind Caddy or an SSH tunnel.
"""

from __future__ import annotations

from ipaddress import ip_address
import logging
from pathlib import Path
from urllib.parse import urlsplit

from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from pares.api.data import ApiError, DashboardData
from pares.config.loaders import AppConfig


log = logging.getLogger("pares.api")


def _find_web_dir(cfg: AppConfig) -> Path | None:
    """The UI lives next to the project; fall back to the package's source tree."""
    for candidate in (Path(cfg.root) / "web", Path(__file__).resolve().parents[3] / "web"):
        if (candidate / "index.html").is_file():
            return candidate
    return None


def create_app(cfg: AppConfig, allowed_host: str | None = None) -> FastAPI:
    app = FastAPI(title="Pares", docs_url=None, redoc_url=None, openapi_url=None)
    data = DashboardData(cfg)
    web_dir = _find_web_dir(cfg)

    @app.middleware("http")
    async def local_origin(request, call_next):
        """Reject a Host that is neither loopback nor the configured bind."""
        host = request.headers.get("host", "")
        try:
            hostname = (urlsplit(f"//{host}").hostname or "").strip("[]").lower()
        except ValueError:
            hostname = ""
        client_host = request.client.host if request.client else ""
        configured = (allowed_host or "").strip().strip("[]").lower()
        allowed = hostname in {"127.0.0.1", "localhost", "::1"}
        if hostname == "testserver" and client_host == "testclient":
            allowed = True
        if configured and hostname == configured:
            allowed = True
        if configured in {"0.0.0.0", "::"}:
            try:
                allowed = allowed or (bool(hostname) and ip_address(hostname) is not None)
            except ValueError:
                pass
        if not allowed:
            return JSONResponse(
                {"detail": "host not allowed: use a loopback host or the configured bind address"},
                status_code=403,
            )
        return await call_next(request)

    @app.get("/api/health")
    def health() -> dict:
        return {"status": "ok", "mode": cfg.settings.mode}

    @app.get("/api/overview")
    def overview() -> JSONResponse:
        return JSONResponse(data.overview())

    @app.get("/api/series/{symbol}")
    def series(
        symbol: str,
        market: str = Query("spot"),
        days: int = Query(90, ge=1, le=400),
    ) -> JSONResponse:
        if market not in {"spot", "perp"}:
            raise HTTPException(status_code=400, detail="market must be 'spot' or 'perp'")
        try:
            return JSONResponse(data.series(symbol, market, days))
        except ApiError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @app.get("/api/basis/{symbol}")
    def basis(symbol: str, days: int = Query(90, ge=1, le=400)) -> JSONResponse:
        try:
            return JSONResponse(data.basis(symbol, days))
        except ApiError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @app.get("/api/graph")
    def graph(
        days: int = Query(90, ge=14, le=400),
        min_rho: float = Query(0.45, ge=0.0, le=1.0),
    ) -> JSONResponse:
        return JSONResponse(data.graph(days, min_rho))

    @app.get("/api/funding/{symbol}")
    def funding(symbol: str, days: int = Query(180, ge=1, le=400)) -> JSONResponse:
        try:
            return JSONResponse(data.funding(symbol, days))
        except ApiError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @app.get("/api/screen")
    def screen(window: str | None = Query(None)) -> JSONResponse:
        """Latest saved screen report, or one window by its stable id."""
        try:
            return JSONResponse(data.screen(window))
        except ApiError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @app.get("/api/reports")
    def reports() -> JSONResponse:
        """Manifest status of the saved reports, reused from the inventory."""
        return JSONResponse(data.reports())

    @app.get("/api/walkforward")
    def walkforward() -> JSONResponse:
        """Latest saved walk-forward study, by out-of-sample window."""
        return JSONResponse(data.walkforward())

    if web_dir is None:
        log.warning("web/ not found: serving the API only")
    else:
        app.mount("/static", StaticFiles(directory=web_dir), name="static")

        @app.get("/")
        def index() -> FileResponse:
            return FileResponse(web_dir / "index.html")

    return app

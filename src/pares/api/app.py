"""FastAPI application serving the dashboard and a read-only JSON API.

Bound to loopback by design: the UI has no authentication because it is never
exposed directly. On the VPS it is published behind Caddy or an SSH tunnel.
"""

from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from pares.api.data import ApiError, DashboardData
from pares.config.loaders import AppConfig


def create_app(cfg: AppConfig) -> FastAPI:
    app = FastAPI(title="Pares", docs_url=None, redoc_url=None, openapi_url=None)
    data = DashboardData(cfg)
    web_dir = Path(cfg.root) / "web"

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

    @app.get("/api/funding/{symbol}")
    def funding(symbol: str, days: int = Query(180, ge=1, le=400)) -> JSONResponse:
        try:
            return JSONResponse(data.funding(symbol, days))
        except ApiError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    if web_dir.is_dir():
        app.mount("/static", StaticFiles(directory=web_dir), name="static")

        @app.get("/")
        def index() -> FileResponse:
            return FileResponse(web_dir / "index.html")

    return app

"""Read-only data access for the dashboard.

Everything here is derived from the Parquet lake and the last quality report.
There is no synthetic data: a panel with nothing to show says so.
"""

from __future__ import annotations

import json
import time
from dataclasses import dataclass
from pathlib import Path

import pandas as pd

from pares.config.loaders import AppConfig
from pares.domain.types import Market
from pares.lake.reader import LakeReader
from pares.quality.checks import QualityThresholds, check_bars

TF = "1h"


class ApiError(ValueError):
    pass


@dataclass(slots=True)
class _Cached:
    at: float
    payload: dict


class DashboardData:
    def __init__(self, cfg: AppConfig, ttl_s: float = 30.0) -> None:
        self.cfg = cfg
        self.reader = LakeReader(cfg.lake_dir)
        self.ttl_s = ttl_s
        self._overview: _Cached | None = None
        self.thresholds = QualityThresholds()

    # -- overview ---------------------------------------------------------
    def overview(self) -> dict:
        now = time.monotonic()
        if self._overview and now - self._overview.at < self.ttl_s:
            return self._overview.payload

        series: list[dict] = []
        funding: list[dict] = []
        last_bar = 0

        for spec in self.cfg.universe.symbols:
            for market in (Market.SPOT, Market.PERP):
                frame = self.reader.read_bars(
                    venue="okx", market=market.value, symbol=spec.symbol, timeframe=TF
                )
                if frame.empty:
                    series.append(
                        {
                            "symbol": spec.symbol,
                            "group": spec.group,
                            "market": market.value,
                            "rows": 0,
                            "coverage": 0.0,
                            "max_gap_bars": 0,
                            "duplicates": 0,
                            "first_ts": None,
                            "last_ts": None,
                            "passed": False,
                            "missing": True,
                        }
                    )
                    continue
                checks = check_bars(
                    frame,
                    name=f"okx/{market.value}/{spec.symbol}",
                    timeframe=TF,
                    thresholds=self.thresholds,
                )
                last_bar = max(last_bar, int(checks.last_ts or 0))
                series.append(
                    {
                        "symbol": spec.symbol,
                        "group": spec.group,
                        "market": market.value,
                        "rows": checks.rows,
                        "coverage": round(checks.coverage, 6),
                        "max_gap_bars": checks.max_gap_bars,
                        "duplicates": checks.duplicates,
                        "first_ts": checks.first_ts,
                        "last_ts": checks.last_ts,
                        "passed": checks.passed,
                        "failures": checks.failures,
                        "missing": False,
                    }
                )

            rates = self.reader.read_funding(venue="okx", symbol=spec.symbol)
            if not rates.empty:
                last = rates.sort_values("funding_ts").iloc[-1]
                deltas = rates["funding_ts"].diff().dropna()
                interval = (
                    int(round(float(deltas.median()) / 3_600_000)) if len(deltas) else 8
                )
                funding.append(
                    {
                        "symbol": spec.symbol,
                        "rows": int(len(rates)),
                        "last_ts": int(last["funding_ts"]),
                        "last_rate": float(last["rate"]),
                        "interval_h": interval,
                    }
                )

        quality = self._latest_quality()
        payload = {
            "generated_at": int(time.time() * 1000),
            "mode": self.cfg.settings.mode,
            "capital_usd": self.cfg.settings.capital_usd,
            "venues": {
                "primary": self.cfg.settings.primary_venue,
                "secondary": self.cfg.settings.secondary_venue,
            },
            "universe_size": len(self.cfg.universe.symbols),
            "last_bar_ts": last_bar or None,
            "series": series,
            "funding": funding,
            "quality": quality,
            "strategy": {
                "entry_z": self.cfg.strategy.entry_z,
                "exit_z": self.cfg.strategy.exit_z,
                "stop_z": self.cfg.strategy.stop_z,
                "time_stop_days": self.cfg.strategy.time_stop_days,
                "max_pairs": self.cfg.strategy.risk.max_pairs,
                "max_drawdown_usd": self.cfg.strategy.kill.max_drawdown_usd,
            },
        }
        self._overview = _Cached(at=now, payload=payload)
        return payload

    def _latest_quality(self) -> dict | None:
        directory: Path = self.cfg.quality_dir
        if not directory.is_dir():
            return None
        reports = sorted(directory.glob("*.json"))
        if not reports:
            return None
        try:
            data = json.loads(reports[-1].read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None
        checks = data.get("checks", [])
        return {
            "run_id": data.get("run_id"),
            "generated_at": data.get("generated_at"),
            "passed": bool(data.get("passed")),
            "checks": len(checks),
            "failed": sum(1 for c in checks if not c.get("passed")),
        }

    # -- series -----------------------------------------------------------
    def _symbol(self, symbol: str):
        spec = self.cfg.universe.by_symbol().get(symbol.upper())
        if spec is None:
            raise ApiError(f"symbol not in universe: {symbol}")
        return spec

    def series(self, symbol: str, market: str, days: int) -> dict:
        spec = self._symbol(symbol)
        if market not in {"spot", "perp"}:
            raise ApiError("market must be 'spot' or 'perp'")
        days = max(1, min(days, 400))
        end = int(time.time() * 1000)
        start = end - days * 86_400_000
        frame = self.reader.read_bars(
            venue="okx", market=market, symbol=spec.symbol, timeframe=TF, start_ms=start
        )
        if frame.empty:
            return {"symbol": spec.symbol, "market": market, "t": [], "c": [], "v": []}
        return {
            "symbol": spec.symbol,
            "market": market,
            "t": (frame["open_ts"] // 1000).astype("int64").tolist(),
            "c": frame["close"].astype(float).round(8).tolist(),
            "v": frame["volume_quote"].astype(float).round(2).tolist(),
        }

    def basis(self, symbol: str, days: int) -> dict:
        spec = self._symbol(symbol)
        days = max(1, min(days, 400))
        end = int(time.time() * 1000)
        start = end - days * 86_400_000
        okx = self.reader.read_bars(
            venue="okx", market="spot", symbol=spec.symbol, timeframe=TF, start_ms=start
        )
        gate = self.reader.read_bars(
            venue="gate", market="spot", symbol=spec.symbol, timeframe=TF, start_ms=start
        )
        if okx.empty or gate.empty:
            return {"symbol": spec.symbol, "t": [], "bps": [], "available": False}
        merged = okx[["open_ts", "close"]].merge(
            gate[["open_ts", "close"]], on="open_ts", suffixes=("_okx", "_gate")
        )
        if merged.empty:
            return {"symbol": spec.symbol, "t": [], "bps": [], "available": False}
        bps = (merged["close_okx"] / merged["close_gate"] - 1.0) * 10_000
        return {
            "symbol": spec.symbol,
            "available": True,
            "t": (merged["open_ts"] // 1000).astype("int64").tolist(),
            "bps": bps.astype(float).round(2).tolist(),
        }

    def funding(self, symbol: str, days: int) -> dict:
        spec = self._symbol(symbol)
        days = max(1, min(days, 400))
        frame = self.reader.read_funding(venue="okx", symbol=spec.symbol)
        if frame.empty:
            return {"symbol": spec.symbol, "t": [], "rate": []}
        cutoff = int(time.time() * 1000) - days * 86_400_000
        frame = frame[frame["funding_ts"] >= cutoff]
        return {
            "symbol": spec.symbol,
            "t": (frame["funding_ts"] // 1000).astype("int64").tolist(),
            "rate": (frame["rate"].astype(float) * 100).round(4).tolist(),
        }


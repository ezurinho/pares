"""Read-only data access for the dashboard.

Everything here is derived from the Parquet lake and the last quality report.
There is no synthetic data: a panel with nothing to show says so.

The overview prefers the latest `verify-data` report because it already computed
coverage over all 46 series; recomputing it on every cold cache costs seconds.
When no report exists, the live path runs the same checks.
"""

from __future__ import annotations

import json
import time
from pathlib import Path

import pandas as pd

from pares.config.loaders import AppConfig
from pares.domain.types import Market
from pares.lake.reader import LakeReader
from pares.quality.checks import (
    QualityThresholds,
    check_bars,
    infer_funding_interval_h,
)

TF = "1h"


class ApiError(ValueError):
    pass


class DashboardData:
    def __init__(self, cfg: AppConfig, ttl_s: float = 30.0) -> None:
        self.cfg = cfg
        self.reader = LakeReader(cfg.lake_dir)
        self.venue = cfg.settings.primary_venue
        self.ttl_s = ttl_s
        self.thresholds = QualityThresholds()
        self._overview: tuple[float, dict] | None = None
        self._report: tuple[float, dict | None] | None = None

    # -- quality report ---------------------------------------------------
    def _latest_report(self) -> dict | None:
        """Newest report, cached briefly so a page load does not re-read it."""
        now = time.monotonic()
        if self._report and now - self._report[0] < 10.0:
            return self._report[1]
        directory: Path = self.cfg.quality_dir
        payload: dict | None = None
        if directory.is_dir():
            reports = sorted(directory.glob("*.json"))
            if reports:
                try:
                    payload = json.loads(reports[-1].read_text(encoding="utf-8"))
                except (OSError, ValueError):
                    payload = None
        self._report = (now, payload)
        return payload

    def _report_summary(self, report: dict | None) -> dict | None:
        if not report:
            return None
        checks = report.get("checks", [])
        return {
            "run_id": report.get("run_id"),
            "generated_at": report.get("generated_at"),
            "passed": bool(report.get("passed")),
            "checks": len(checks),
            "failed": sum(1 for c in checks if not c.get("passed")),
        }

    # -- overview ---------------------------------------------------------
    def overview(self) -> dict:
        now = time.monotonic()
        if self._overview and now - self._overview[0] < self.ttl_s:
            return self._overview[1]

        report = self._latest_report()
        index: dict[str, dict] = {}
        if report:
            index = {c.get("name", ""): c for c in report.get("checks", [])}

        series: list[dict] = []
        funding: list[dict] = []
        last_bar = 0
        live = False

        for spec in self.cfg.universe.symbols:
            for market in (Market.SPOT, Market.PERP):
                key = f"{self.venue}/{market.value}/{spec.symbol}/{TF}"
                row = index.get(key)
                if row and row.get("rows"):
                    last_bar = max(last_bar, int(row.get("last_ts") or 0))
                    series.append(
                        {
                            "symbol": spec.symbol,
                            "group": spec.group,
                            "market": market.value,
                            "rows": int(row["rows"]),
                            "coverage": float(row.get("coverage") or 0.0),
                            "max_gap_bars": int(row.get("max_gap_bars") or 0),
                            "last_ts": row.get("last_ts"),
                            "passed": bool(row.get("passed")),
                            "failures": row.get("failures") or [],
                        }
                    )
                    continue

                live = True
                frame = self.reader.read_bars(
                    venue=self.venue, market=market.value, symbol=spec.symbol, timeframe=TF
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
                            "last_ts": None,
                            "passed": False,
                            "failures": ["sin datos"],
                        }
                    )
                    continue
                checks = check_bars(
                    frame,
                    name=key,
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
                        "last_ts": checks.last_ts,
                        "passed": checks.passed,
                        "failures": checks.failures,
                    }
                )

            funding_key = f"{self.venue}/funding/{spec.symbol}"
            frow = index.get(funding_key)
            if frow and frow.get("rows"):
                funding.append(
                    {
                        "symbol": spec.symbol,
                        "rows": int(frow["rows"]),
                        "last_ts": frow.get("last_ts"),
                        "interval_h": int(frow.get("interval_h") or 8),
                    }
                )
                continue

            rates = self.reader.read_funding(venue=self.venue, symbol=spec.symbol)
            if not rates.empty:
                funding.append(
                    {
                        "symbol": spec.symbol,
                        "rows": int(len(rates)),
                        "last_ts": int(rates["funding_ts"].max()),
                        "interval_h": infer_funding_interval_h(rates),
                    }
                )

        summary = self._report_summary(report)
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
            "series_source": "live" if live else "report",
            "series": series,
            "funding": funding,
            "quality": summary,
            "strategy": {
                "entry_z": self.cfg.strategy.entry_z,
                "exit_z": self.cfg.strategy.exit_z,
                "stop_z": self.cfg.strategy.stop_z,
                "time_stop_days": self.cfg.strategy.time_stop_days,
                "max_pairs": self.cfg.strategy.risk.max_pairs,
                "max_drawdown_usd": self.cfg.strategy.kill.max_drawdown_usd,
            },
        }
        self._overview = (now, payload)
        return payload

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
        start = int(time.time() * 1000) - days * 86_400_000
        frame = self.reader.read_bars(
            venue=self.venue, market=market, symbol=spec.symbol, timeframe=TF, start_ms=start
        )
        if frame.empty:
            return {"symbol": spec.symbol, "market": market, "t": [], "c": []}
        return {
            "symbol": spec.symbol,
            "market": market,
            "t": (frame["open_ts"] // 1000).astype("int64").tolist(),
            "c": frame["close"].astype(float).round(8).tolist(),
        }

    def basis(self, symbol: str, days: int) -> dict:
        spec = self._symbol(symbol)
        days = max(1, min(days, 400))
        start = int(time.time() * 1000) - days * 86_400_000
        primary = self.reader.read_bars(
            venue=self.venue, market="spot", symbol=spec.symbol, timeframe=TF, start_ms=start
        )
        secondary = self.reader.read_bars(
            venue=self.cfg.settings.secondary_venue,
            market="spot",
            symbol=spec.symbol,
            timeframe=TF,
            start_ms=start,
        )
        if primary.empty or secondary.empty:
            return {
                "symbol": spec.symbol,
                "venue": self.venue,
                "reference": self.cfg.settings.secondary_venue,
                "t": [],
                "bps": [],
                "available": False,
            }
        merged = primary[["open_ts", "close"]].merge(
            secondary[["open_ts", "close"]], on="open_ts", suffixes=("_a", "_b")
        )
        if merged.empty:
            return {
                "symbol": spec.symbol,
                "venue": self.venue,
                "reference": self.cfg.settings.secondary_venue,
                "t": [],
                "bps": [],
                "available": False,
            }
        bps = (merged["close_a"] / merged["close_b"] - 1.0) * 10_000
        return {
            "symbol": spec.symbol,
            "venue": self.venue,
            "reference": self.cfg.settings.secondary_venue,
            "available": True,
            "t": (merged["open_ts"] // 1000).astype("int64").tolist(),
            "bps": bps.astype(float).round(2).tolist(),
        }

    def funding(self, symbol: str, days: int) -> dict:
        spec = self._symbol(symbol)
        days = max(1, min(days, 400))
        frame = self.reader.read_funding(venue=self.venue, symbol=spec.symbol)
        if frame.empty:
            return {"symbol": spec.symbol, "t": [], "rate": []}
        cutoff = int(time.time() * 1000) - days * 86_400_000
        frame = frame[frame["funding_ts"] >= cutoff]
        return {
            "symbol": spec.symbol,
            "t": (frame["funding_ts"] // 1000).astype("int64").tolist(),
            "rate": (frame["rate"].astype(float) * 100).round(4).tolist(),
        }

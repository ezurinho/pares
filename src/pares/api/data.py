"""Read-only data access for the dashboard.

Everything here is derived from the Parquet lake and the last quality report.
There is no synthetic data: a panel with nothing to show says so.

The overview prefers the latest `verify-data` report because it already computed
coverage over all 46 series; recomputing it on every cold cache costs seconds.
When a report is missing or incomplete, the live path runs the same checks and
the payload says which source each row came from.
"""

from __future__ import annotations

import json
import math
import re
import time
from collections.abc import Callable
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, TypeVar, cast

import pandas as pd

from pares.config.loaders import AppConfig
from pares.config.models import SymbolSpec
from pares.domain.types import Market
from pares.evidence import (
    REGISTRY_NAME,
    EvidenceError,
    inventory_reports,
    present_manifests,
)
from pares.lake.reader import LakeReader
from pares.quality.checks import (
    QualityThresholds,
    check_bars,
    infer_funding_interval_h,
)

TF = "1h"
T = TypeVar("T")
_SCREEN_RE = re.compile(
    r"^screen_(?P<venue>[a-z]+)_(?P<market>[a-z]+)_"
    r"(?P<start>\d{4}-\d{2}-\d{2})_(?P<days>\d+)d$"
)


def _finite(value: object) -> object:
    """JSON-safe copy: Python reads NaN, but JSONResponse refuses to emit it."""
    if isinstance(value, float):
        return value if math.isfinite(value) else None
    if isinstance(value, list):
        return [_finite(item) for item in value]
    if isinstance(value, dict):
        return {key: _finite(item) for key, item in value.items()}
    return value


class ApiError(ValueError):
    pass


def build_edges(corr: pd.DataFrame, min_rho: float, top: int) -> list[dict]:
    """Undirected edge set: union of each node's strongest correlations.

    A pair must survive even when it only appears in the ranking of the
    alphabetically later symbol; filtering by ``left < right`` silently drops
    half the network and leaves nodes isolated.
    """
    seen: dict[tuple[str, str], float] = {}
    for left in corr.columns:
        row = corr.loc[left].drop(labels=[left], errors="ignore").dropna()
        if row.empty:
            continue
        ranked = row.reindex(row.abs().sort_values(ascending=False).index).head(top)
        for right, rho in ranked.items():
            if abs(rho) < min_rho:
                continue
            key = (left, right) if left < right else (right, left)
            current = seen.get(key)
            if current is None or abs(rho) > abs(current):
                seen[key] = float(rho)
    return [
        {"a": a, "b": b, "rho": round(rho, 3)} for (a, b), rho in sorted(seen.items())
    ]


class DashboardData:
    def __init__(self, cfg: AppConfig, ttl_s: float = 30.0) -> None:
        self.cfg = cfg
        self.reader = LakeReader(cfg.lake_dir)
        self.venue = cfg.settings.primary_venue
        self.ttl_s = ttl_s
        self.thresholds = QualityThresholds()
        self._overview: tuple[float, dict] | None = None
        self._cache: dict[str, tuple[float, Any]] = {}
        self._graph: dict[tuple[int, float], tuple[float, dict]] = {}

    # -- quality report ---------------------------------------------------
    def _cached(self, key: str, ttl_s: float, load: Callable[[], T]) -> T:
        """One short cache for the panels: one owner, one expiry rule."""
        entry = self._cache.get(key)
        now = time.monotonic()
        if entry and now - entry[0] < ttl_s:
            return cast(T, entry[1])
        payload = load()
        self._cache[key] = (now, payload)
        return payload

    def _latest_report(self) -> dict | None:
        """Newest report, cached briefly so a page load does not re-read it."""
        return self._cached("quality-report", 10.0, self._load_report)

    def _load_report(self) -> dict | None:
        directory: Path = self.cfg.quality_dir
        payload: dict | None = None
        if directory.is_dir():
            reports = sorted(directory.glob("*.json"))
            if reports:
                try:
                    payload = json.loads(reports[-1].read_text(encoding="utf-8"))
                except (OSError, ValueError):
                    payload = None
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

    # -- walk-forward report ----------------------------------------------
    def walkforward(self) -> dict:
        """Per-window OOS result from the newest saved walk-forward study."""
        empty = {"available": False, "windows": [], "summary": None,
                 "cost_by_symbol": [], "worst_window_alerts": []}
        directory = self.cfg.reports_dir
        if not directory.is_dir():
            return {**empty, "reason": "no reports directory"}
        reports = sorted(directory.glob("walkforward_*.json"))
        if not reports:
            return {**empty, "reason": "no saved walk-forward report"}
        path = reports[-1]
        try:
            report = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            return {**empty, "reason": "walk-forward report cannot be read: %s" % exc}
        windows = report.get("windows")
        if not isinstance(windows, list) or not windows:
            return {**empty, "source": path.name, "reason": "walk-forward report has no windows"}
        # One pass over the closed trades gives a profit factor for each
        # window. The report saves the trades, so the dashboard does not have
        # to invent a PF from the net result.
        wins: dict[object, float] = {}
        losses: dict[object, float] = {}
        # A pair trade has two legs. The report gives one cost bill for the
        # trade, so each leg carries half of fees, slippage and funding. This
        # is attribution for the panel, not a second cost model.
        by_symbol: dict[str, dict[str, Any]] = {}
        by_symbol_window: dict[str, dict[object, float]] = {}
        for order, trade in enumerate(report.get("trades") or []):
            if not isinstance(trade, dict):
                continue
            try:
                net = float(trade.get("net_usd") or 0.0)
            except (TypeError, ValueError):
                continue
            if not math.isfinite(net):
                continue
            bucket = wins if net > 0 else losses
            bucket[trade.get("window")] = bucket.get(trade.get("window"), 0.0) + abs(net)
            symbols = [str(trade.get(key) or "").strip().upper() for key in ("a", "b")]
            symbols = [symbol for symbol in symbols if symbol]
            if not symbols:
                continue
            values = []
            for key in ("fees_usd", "slippage_usd", "funding_usd"):
                try:
                    value = float(trade.get(key) or 0.0)
                except (TypeError, ValueError):
                    value = 0.0
                values.append(value if math.isfinite(value) else 0.0)
            share = 1.0 / len(symbols)
            for symbol in dict.fromkeys(symbols):
                row = by_symbol.setdefault(
                    symbol,
                    {"fees": 0.0, "slippage": 0.0, "funding": 0.0, "legs": 0.0, "wins": 0.0, "losses": 0.0, "pnl": []},
                )
                row["fees"] = float(row["fees"]) + values[0] * share
                row["slippage"] = float(row["slippage"]) + values[1] * share
                row["funding"] = float(row["funding"]) + values[2] * share
                row["legs"] = float(row["legs"]) + 1
                if net > 0:
                    row["wins"] = float(row["wins"]) + 1
                elif net < 0:
                    row["losses"] = float(row["losses"]) + 1
                row["pnl"].append((order, net * share))
                window_values = by_symbol_window.setdefault(symbol, {})
                window_key = trade.get("window")
                window_values[window_key] = float(window_values.get(window_key, 0.0)) + net * share
        costs: list[dict[str, Any]] = []
        for symbol, row in by_symbol.items():
            cost = float(row["fees"]) + float(row["slippage"]) - float(row["funding"])
            equity = 0.0
            peak = 0.0
            drawdown = 0.0
            net_total = 0.0
            for _order, pnl in sorted(row["pnl"], key=lambda point: point[0]):
                equity += pnl
                peak = max(peak, equity)
                drawdown = max(drawdown, peak - equity)
                net_total += pnl
            costs.append({
                "symbol": symbol,
                "legs": int(row["legs"]),
                "wins": int(row["wins"]),
                "losses": int(row["losses"]),
                "win_rate": (round(float(row["wins"]) / float(row["legs"]), 4)
                             if float(row["legs"]) else None),
                "fees_usd": round(float(row["fees"]), 2),
                "slippage_usd": round(float(row["slippage"]), 2),
                "funding_usd": round(float(row["funding"]), 2),
                "cost_usd": round(cost, 2),
                "net_usd": round(net_total, 2),
                "drawdown_usd": round(drawdown, 2),
            })
        costs.sort(key=lambda row: (-row["cost_usd"], row["symbol"]))
        total_cost = round(sum(row["cost_usd"] for row in costs), 2)
        for row in costs:
            row["share"] = (round(row["cost_usd"] / total_cost, 4)
                            if total_cost > 0 else None)
        rows = []
        running = 0.0
        for window in windows:
            if not isinstance(window, dict):
                continue
            try:
                net = float(window.get("net_usd") or 0.0)
            except (TypeError, ValueError):
                net = 0.0
            if not math.isfinite(net):
                net = 0.0
            running += net
            index = window.get("index")
            won = wins.get(index, 0.0)
            lost = losses.get(index, 0.0)
            stored = window.get("pf")
            try:
                pf = float(stored) if stored is not None else (won / lost if lost else None)
            except (TypeError, ValueError):
                pf = won / lost if lost else None
            if pf is not None and not math.isfinite(pf):
                pf = None
            # The report stores the cost bill per window. A 5x fee and
            # slippage stress is the same trades at five times those costs;
            # funding is signed and stays as reported. An old report without
            # the bill is not guessed: the field stays null.
            net_5x = None
            try:
                gross = float(window["gross_usd"])
                fees = float(window["fees_usd"])
                slippage = float(window["slippage_usd"])
                funding = float(window["funding_usd"])
                stressed = gross - 5.0 * (fees + slippage) + funding
                if math.isfinite(stressed):
                    net_5x = round(stressed, 2)
            except (KeyError, TypeError, ValueError):
                net_5x = None
            rows.append({
                "index": index,
                "is_start": window.get("is_start"),
                "is_end": window.get("is_end"),
                "oos_start": window.get("oos_start"),
                "oos_end": window.get("oos_end"),
                "net_usd": net,
                "net_5x_usd": net_5x,
                "pf": round(pf, 4) if pf is not None else None,
                "cumulative_usd": running,
                "equity_usd": _finite(window.get("end_equity_usd")),
                "trades": window.get("trades"),
                "passed": bool(window.get("passed")),
                "killed": bool(window.get("killed")),
            })
        if not rows:
            return {**empty, "source": path.name, "reason": "walk-forward report has no readable windows"}
        # A symbol breaks its prior worst window when its net in the newest
        # window is below every earlier window. Only observed windows count;
        # a missing symbol in the latest window is not a zero.
        latest = rows[-1]["index"]
        latest_position = len(rows)
        alerts: list[dict[str, Any]] = []
        for symbol, values in by_symbol_window.items():
            if latest not in values:
                continue
            earlier = [float(value) for key, value in values.items()
                       if key != latest and math.isfinite(float(value))]
            if not earlier:
                continue
            prior_worst = min(earlier)
            current = float(values[latest])
            if current < prior_worst - 1e-9:
                alerts.append({
                    "symbol": symbol,
                    "window": latest_position,
                    "window_index": latest,
                    "net_usd": round(current, 2),
                    "prior_worst_usd": round(prior_worst, 2),
                })
        alerts.sort(key=lambda row: (row["net_usd"], row["symbol"]))
        return {
            "available": True,
            "source": path.name,
            "generated_at": (report.get("meta") or {}).get("generated"),
            "summary": {
                "windows": len(rows),
                "net_usd": round(running, 2),
                "passed_windows": sum(1 for row in rows if row["passed"]),
                "killed_windows": sum(1 for row in rows if row["killed"]),
                "cost_usd": total_cost,
                "symbols": len(costs),
            },
            "windows": rows,
            "cost_by_symbol": costs,
            "worst_window_alerts": alerts,
        }

    # -- saved reports ----------------------------------------------------
    def reports(self) -> dict:
        """Manifest status of every saved report, from the evidence inventory.

        Read-only: the panel shows verified, missing, mismatched and absent
        sidecars plus each report's own provenance. It reuses the inventory
        (which calls ``manifest_status``), so the panel cannot disagree with
        ``pares evidence inventory --check``. Cached briefly because the page
        polls every minute.
        """
        return self._cached("reports", 10.0, self._reports_payload)

    def _reports_payload(self) -> dict:
        empty = {
            "available": False,
            "generated_at": None,
            "summary": {
                "reports": 0,
                "verified": 0,
                "missing": 0,
                "mismatched": 0,
                "absent": 0,
                "with_provenance": 0,
            },
            "reports": [],
        }
        if not self.cfg.reports_dir.is_dir():
            return {**empty, "reason": "no reports directory"}
        try:
            inventory = inventory_reports(
                self.cfg.reports_dir,
                registry_path=self.cfg.evidence_dir / REGISTRY_NAME,
            )
        except EvidenceError as exc:
            return {**empty, "reason": str(exc)}
        # One presenter decides the counts, each row's label and the hint, from
        # the statuses the inventory already computed.
        presented = present_manifests(inventory)
        counts = presented["counts"]
        rows = presented["rows"]
        return {
            "available": True,
            "generated_at": inventory["generated_at"],
            "summary": {
                "reports": len(rows),
                "verified": counts["ok"],
                "missing": counts["missing"],
                "mismatched": counts["invalid"],
                "absent": counts["absent"],
                "with_provenance": inventory["summary"]["reports_with_provenance"],
            },
            "reports": rows[:40],
            "truncated": max(0, len(rows) - 40),
            "hint": presented["hint"],
        }

    # -- screening reports -------------------------------------------------
    def _screen_index(self) -> list[dict]:
        """Valid, saved screen reports, newest window first.

        The UI only needs the JSON the CLI already wrote; nothing is recomputed
        here. A malformed file is ignored instead of taking the panel down, and
        only filenames matching the CLI convention are considered, so the query
        string can never address an arbitrary path.
        """
        directory = self.cfg.reports_dir
        if not directory.is_dir():
            return []
        entries: list[dict] = []
        for path in directory.glob("screen_*.json"):
            match = _SCREEN_RE.match(path.stem)
            if match is None:
                continue
            try:
                payload = json.loads(path.read_text(encoding="utf-8"))
                window = payload["window"]
                start_ms = int(window["start_ms"])
                days = int(window["days"])
                if start_ms <= 0 or days <= 0:
                    continue
                start = datetime.fromtimestamp(start_ms / 1000, timezone.utc).strftime(
                    "%Y-%m-%d"
                )
                saved_at = int(path.stat().st_mtime * 1000)
            except (OSError, ValueError, KeyError, TypeError, OverflowError):
                continue
            venue = str(window.get("venue") or match.group("venue"))
            market = str(window.get("market") or match.group("market"))
            entries.append(
                {
                    "id": path.stem,
                    "path": path,
                    "venue": venue,
                    "market": market,
                    "start": start,
                    "start_ms": start_ms,
                    "days": days,
                    "saved_at": saved_at,
                    "label": f"{start} · {days} d · {venue.upper()} {market}",
                }
            )
        entries.sort(key=lambda entry: (entry["start_ms"], entry["saved_at"]), reverse=True)
        return entries

    def screen(self, window: str | None = None) -> dict:
        """Latest screen report, or the one named by its stable id.

        ``window`` is matched against the discovered ids, never joined to a
        path. No reports is a normal empty state: the UI must say there is no
        run rather than invent one.
        """
        entries = self._screen_index()
        if not entries:
            return {"windows": [], "selected": None, "saved_at": None, "report": None}
        if window:
            selected = next((entry for entry in entries if entry["id"] == window), None)
            if selected is None:
                raise ApiError(f"screen report not found: {window}")
        else:
            selected = max(entries, key=lambda entry: (entry["saved_at"], entry["start_ms"]))
        try:
            report = json.loads(selected["path"].read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            raise ApiError(f"cannot read screen report: {selected['id']}") from exc
        if not isinstance(report, dict):
            raise ApiError(f"screen report is not an object: {selected['id']}")
        # Older spot reports predate the universe block and lazy ADF/KPSS:
        # keep the keys present, with the expected container types, so a legacy
        # or partially written report cannot take the panel down.
        report["stages"] = report.get("stages") if isinstance(report.get("stages"), dict) else {}
        raw_pairs = report.get("pairs")
        report["pairs"] = (
            [pair for pair in raw_pairs if isinstance(pair, dict)]
            if isinstance(raw_pairs, list)
            else []
        )
        report["universe"] = report.get("universe") if isinstance(report.get("universe"), dict) else None
        report = _finite(report)  # type: ignore[assignment]
        windows = [
            {
                key: entry[key]
                for key in (
                    "id",
                    "label",
                    "venue",
                    "market",
                    "start",
                    "start_ms",
                    "days",
                    "saved_at",
                )
            }
            for entry in entries
        ]
        return {
            "windows": windows,
            "selected": selected["id"],
            "saved_at": selected["saved_at"],
            "report": report,
        }

    # -- rows -------------------------------------------------------------
    @staticmethod
    def _row(
        spec: SymbolSpec,
        market: Market,
        *,
        rows: int,
        coverage: float,
        max_gap_bars: int,
        last_ts: int | None,
        passed: bool,
        failures: list[str],
    ) -> dict:
        return {
            "symbol": spec.symbol,
            "group": spec.group,
            "market": market.value,
            "rows": rows,
            "coverage": coverage,
            "max_gap_bars": max_gap_bars,
            "last_ts": last_ts,
            "passed": passed,
            "failures": failures,
        }

    def _from_report(self, spec: SymbolSpec, market: Market, entry: dict) -> dict:
        return self._row(
            spec,
            market,
            rows=int(entry["rows"]),
            coverage=float(entry.get("coverage") or 0.0),
            max_gap_bars=int(entry.get("max_gap_bars") or 0),
            last_ts=entry.get("last_ts"),
            passed=bool(entry.get("passed")),
            failures=entry.get("failures") or [],
        )

    def _from_lake(self, spec: SymbolSpec, market: Market, key: str) -> dict:
        frame = self.reader.read_bars(
            venue=self.venue, market=market.value, symbol=spec.symbol, timeframe=TF
        )
        if frame.empty:
            return self._row(
                spec,
                market,
                rows=0,
                coverage=0.0,
                max_gap_bars=0,
                last_ts=None,
                passed=False,
                failures=["no data"],
            )
        checks = check_bars(frame, name=key, timeframe=TF, thresholds=self.thresholds)
        return self._row(
            spec,
            market,
            rows=checks.rows,
            coverage=round(checks.coverage, 6),
            max_gap_bars=checks.max_gap_bars,
            last_ts=checks.last_ts,
            passed=checks.passed,
            failures=checks.failures,
        )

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
        reported = 0

        for spec in self.cfg.universe.symbols:
            for market in (Market.SPOT, Market.PERP):
                key = f"{self.venue}/{market.value}/{spec.symbol}/{TF}"
                entry = index.get(key)
                if entry and entry.get("rows"):
                    reported += 1
                    row = self._from_report(spec, market, entry)
                else:
                    row = self._from_lake(spec, market, key)
                last_bar = max(last_bar, int(row["last_ts"] or 0))
                series.append(row)

            funding_key = f"{self.venue}/funding/{spec.symbol}"
            fentry = index.get(funding_key)
            if fentry and fentry.get("rows"):
                funding.append(
                    {
                        "symbol": spec.symbol,
                        "rows": int(fentry["rows"]),
                        "last_ts": fentry.get("last_ts"),
                        "interval_h": int(fentry.get("interval_h") or 8),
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

        if reported == 0:
            source = "live"
        elif reported == len(series):
            source = "report"
        else:
            source = "mixed"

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
            "series_source": source,
            "series": series,
            "funding": funding,
            "quality": self._report_summary(report),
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
    def _symbol(self, symbol: str) -> SymbolSpec:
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
        payload = {
            "symbol": spec.symbol,
            "market": market,
            "t": (frame["open_ts"] // 1000).astype("int64").tolist(),
            "c": frame["close"].astype(float).round(8).tolist(),
        }
        # JSON cannot carry NaN or infinity. One bad lake row must not turn
        # the whole series into a 500: keep the time axis and blank the value.
        return cast(dict, _finite(payload))

    def basis(self, symbol: str, days: int) -> dict:
        spec = self._symbol(symbol)
        days = max(1, min(days, 400))
        start = int(time.time() * 1000) - days * 86_400_000
        reference = self.cfg.settings.secondary_venue
        empty = {
            "symbol": spec.symbol,
            "venue": self.venue,
            "reference": reference,
            "t": [],
            "bps": [],
            "available": False,
        }
        primary = self.reader.read_bars(
            venue=self.venue, market="spot", symbol=spec.symbol, timeframe=TF, start_ms=start
        )
        secondary = self.reader.read_bars(
            venue=reference, market="spot", symbol=spec.symbol, timeframe=TF, start_ms=start
        )
        if primary.empty or secondary.empty:
            return empty
        merged = primary[["open_ts", "close"]].merge(
            secondary[["open_ts", "close"]], on="open_ts", suffixes=("_a", "_b")
        )
        if merged.empty:
            return empty
        # A zero or missing reference close is not a basis. Dividing by it
        # produced inf or NaN, and JSONResponse refused the whole panel with a
        # 500. Drop the bad pair and keep the time and value axes aligned.
        merged = merged.replace([float("inf"), float("-inf")], float("nan"))
        merged = merged[(merged["close_a"] > 0) & (merged["close_b"] > 0)]
        bps = (merged["close_a"] / merged["close_b"] - 1.0) * 10_000
        finite = bps.map(math.isfinite)
        merged = merged[finite]
        bps = bps[finite]
        if merged.empty:
            return empty
        return {
            "symbol": spec.symbol,
            "venue": self.venue,
            "reference": reference,
            "available": True,
            "t": (merged["open_ts"] // 1000).astype("int64").tolist(),
            "bps": bps.astype(float).round(2).tolist(),
        }

    def graph(self, days: int = 90, min_rho: float = 0.45, top: int = 3) -> dict:
        """Correlation network of daily returns: real edges, not decoration.

        Each node keeps its strongest `top` correlations above `min_rho`, so the
        drawing stays readable with 23 symbols and reflects the actual window.
        """
        now = time.monotonic()
        days = max(14, min(days, 400))
        cache_key = (days, round(min_rho, 4))
        cached = self._graph.get(cache_key)
        if cached and now - cached[0] < 300.0:
            return cached[1]
        start = int(time.time() * 1000) - days * 86_400_000
        returns: dict[str, pd.Series] = {}
        adv: dict[str, float] = {}

        for spec in self.cfg.universe.symbols:
            frame = self.reader.read_bars(
                venue=self.venue,
                market="spot",
                symbol=spec.symbol,
                timeframe=TF,
                start_ms=start,
            )
            if frame.empty or len(frame) < 10:
                continue
            index = pd.to_datetime(frame["open_ts"], unit="ms", utc=True)
            closes = pd.Series(frame["close"].to_numpy(), index=index)
            daily = closes.resample("1D").last()
            returns[spec.symbol] = daily.pct_change()
            adv[spec.symbol] = float(frame["volume_quote"].mean() * 24)

        nodes = [
            {
                "symbol": spec.symbol,
                "group": spec.group,
                "adv_usd": round(adv.get(spec.symbol, 0.0), 2),
                "points": int(returns[spec.symbol].notna().sum())
                if spec.symbol in returns
                else 0,
            }
            for spec in self.cfg.universe.symbols
        ]

        edges: list[dict] = []
        if len(returns) >= 2:
            frame = pd.DataFrame(returns)
            corr = frame.corr(min_periods=max(10, days // 3))
            edges = build_edges(corr, min_rho, top)

        payload = {
            "window_days": days,
            "min_rho": min_rho,
            "top": top,
            "nodes": nodes,
            "edges": sorted(edges, key=lambda e: -abs(e["rho"])),
            "computed_at": int(time.time() * 1000),
        }
        # Bounded: a float query parameter must not grow the cache forever.
        if len(self._graph) >= 8:
            oldest = min(self._graph, key=lambda key: self._graph[key][0])
            self._graph.pop(oldest, None)
        self._graph[cache_key] = (now, payload)
        return payload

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

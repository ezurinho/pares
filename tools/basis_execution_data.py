"""Data loading and quality inventory for the basis execution diagnostic.

This module is read-only. It reads the local lake, the canonical tail evidence,
the current instrument snapshot and the configuration; it never downloads
data, writes to the lake or places orders.
"""

from __future__ import annotations

import json
import math
from datetime import timedelta
from pathlib import Path
from typing import Any, Iterable

import pandas as pd
import pyarrow.parquet as pq

MIN_ENTRY_BP = 50.0
MAX_ENTRY_BP = 300.0
ADV_DAYS = 30
MIN_ADV_DAYS = 25
MIN_BARS_PER_DAY = 20


def utc_timestamp(value: Any) -> pd.Timestamp:
    """Parse an event timestamp and make naive values explicitly UTC."""
    timestamp = pd.Timestamp(value)
    if timestamp.tzinfo is None:
        return timestamp.tz_localize("UTC")
    return timestamp.tz_convert("UTC")


def _latest_instruments(path: Path) -> tuple[dict[str, Any], Path]:
    files = sorted(path.glob("okx_instruments_*.json"))
    if not files:
        raise SystemExit(f"no OKX instrument snapshot in {path}")
    latest = max(files, key=lambda item: json.loads(item.read_text())["captured_ms"])
    return json.loads(latest.read_text(encoding="utf-8")), latest


def load_tick_sizes(path: Path) -> tuple[dict[tuple[str, str], float], Path]:
    """Current USDT spot/perp tick size per symbol from the latest snapshot."""
    payload, latest = _latest_instruments(path)
    ticks: dict[tuple[str, str], float] = {}
    for row in payload["instruments"]:
        market = str(row["market"])
        inst_id = str(row["inst_id"])
        if market == "spot" and inst_id.endswith("-USDT"):
            ticks[("spot", str(row["symbol"]))] = float(row["tick_size"])
        elif market == "perp" and inst_id.endswith("-USDT-SWAP"):
            ticks[("perp", str(row["symbol"]))] = float(row["tick_size"])
    if not ticks:
        raise SystemExit(f"no USDT instruments in {latest}")
    return ticks, latest


def load_bars(lake: Path, symbols: Iterable[str]) -> dict[tuple[str, str], pd.DataFrame]:
    bars: dict[tuple[str, str], pd.DataFrame] = {}
    for market in ("spot", "perp"):
        for symbol in symbols:
            path = lake / "okx" / market / symbol / "1h.parquet"
            if not path.is_file():
                continue
            frame = pd.read_parquet(
                path, columns=["open_ts", "open", "volume_quote"]
            )
            frame["ts"] = pd.to_datetime(frame["open_ts"], unit="ms", utc=True)
            frame = (
                frame.drop_duplicates("ts")
                .sort_values("ts")
                .reset_index(drop=True)
            )
            bars[(market, symbol)] = frame
    return bars


def load_events(path: Path) -> list[dict[str, Any]]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if payload.get("mode") != "paper" or payload.get("live_enabled") is not False:
        raise SystemExit("tail evidence is not a paper-only diagnostic")
    return [
        dict(event)
        for event in payload["events"]["hourly_both"]
        if MIN_ENTRY_BP <= abs(float(event["entry_basis_bp"])) <= MAX_ENTRY_BP
    ]


def trailing_adv(
    frame: pd.DataFrame,
    timestamp: pd.Timestamp,
    *,
    days: int = ADV_DAYS,
    min_days: int = MIN_ADV_DAYS,
    min_bars_per_day: int = MIN_BARS_PER_DAY,
) -> tuple[float | None, int]:
    """Trailing daily quote volume, or ``None`` when history is incomplete."""
    start = timestamp - pd.Timedelta(timedelta(days=int(days)))
    window = frame[(frame["ts"] >= start) & (frame["ts"] < timestamp)].copy()
    if window.empty:
        return None, 0
    day = window["ts"].dt.floor("D")
    counts = day.value_counts()
    complete = counts[counts >= min_bars_per_day].index
    if len(complete) < min_days:
        return None, int(len(complete))
    volume = float(
        window.loc[day.isin(complete), "volume_quote"].sum(min_count=1)
    )
    if not math.isfinite(volume):
        return None, int(len(complete))
    return volume / days, int(len(complete))


def _named_files(root: Path, tokens: Iterable[str]) -> list[str]:
    """Files under ``root`` whose name looks like one of the data families."""
    return [
        str(path)
        for path in root.rglob("*")
        if path.is_file()
        and any(token in path.name.lower() for token in tokens)
    ]


def audit_data_gaps(lake: Path) -> dict[str, Any]:
    parquet_paths = list(lake.glob("okx/*/*/*.parquet"))
    timeframes = sorted({path.stem for path in parquet_paths})
    columns: set[str] = set()
    for path in parquet_paths:
        try:
            columns.update(pq.ParquetFile(path).schema_arrow.names)
        except Exception:
            continue
    rows = 0
    hourly_files = 0
    nonnull = 0
    for path in lake.glob("okx/*/*/1h.parquet"):
        frame = pd.read_parquet(path, columns=["trades"])
        hourly_files += 1
        rows += len(frame)
        nonnull += int(frame["trades"].notna().sum())
    orderbook_files = _named_files(
        lake.parent, ("order", "book", "depth", "l2", "level2")
    )
    trade_files = _named_files(lake.parent, ("trade", "tick", "print"))
    trade_columns = sorted(
        columns & {"price", "size", "qty", "quantity", "trade_id", "side", "aggressor"}
    )
    depth_columns = sorted(
        columns
        & {
            "bids",
            "asks",
            "depth",
            "orderbook",
            "bid_size",
            "ask_size",
            "bid_sizes",
            "ask_sizes",
            "bid_depth",
            "ask_depth",
        }
    )
    quote_columns = sorted(
        columns & {"bid", "ask", "bid_price", "ask_price", "best_bid", "best_ask"}
    )
    return {
        "timeframe": "1h" if "1h" in timeframes else None,
        "timeframes": timeframes,
        "bars": rows,
        "files": hourly_files,
        "parquet_files": len(parquet_paths),
        "trades_nonnull": nonnull,
        "has_1m": "1m" in timeframes,
        "has_orderbook": bool(depth_columns),
        "has_orderbook_files": bool(orderbook_files),
        "has_depth_columns": bool(depth_columns),
        "depth_columns": depth_columns,
        "orderbook_files": orderbook_files,
        "has_quotes": bool(quote_columns),
        "quote_columns": quote_columns,
        "has_trade_files": bool(trade_files),
        "trade_columns": trade_columns,
        "has_trade_prints": nonnull > 0 or bool(trade_files and trade_columns),
        "trade_files": trade_files,
        "scope": "lake local; no se consultó un proveedor externo",
    }

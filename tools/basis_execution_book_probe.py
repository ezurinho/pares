#!/usr/bin/env python
"""Read-only order-book review of the 50-300 bp basis events.

The execution probe measures liquidity with hourly quote volume and a
volume-based cost model. It cannot see the bid/ask spread or resting depth.
This probe fills that gap with OKX's public historical L2 archive:

* queries the public ``market-data-history`` endpoint for the daily 400-level
  order-book files of the spot and perpetual legs;
* streams each ``.tar.gz`` from the OKX CDN, without writing it to the lake;
* reconstructs the book at the event timestamp from the last snapshot plus
  every update up to that timestamp; the snapshot cadence is one minute in
  older files and fifteen minutes in the 2026 files;
* measures quoted spread, notional depth at +/-5/10/25 bp and the cost of
  walking the book for the project notionals;
* reports the entry side implied by the basis direction and a round-trip
  proxy that uses both sides of the entry book.

It is a diagnostic, not a strategy. It does not download into the lake, does
not write to the lake, does not use credentials and cannot generate orders.
The events were selected ex post, so the probe measures execution quality at
those timestamps; it does not create or validate a signal.

Method and limits
-----------------
* Module 4, 400 levels per side. The archive contains a full snapshot (one
  per minute in older files, one per 15 minutes in the 2026 files) and
  incremental updates between snapshots. The reader keeps the last snapshot
  at or before the event and applies up to 15 minutes of updates to the
  event. A snapshot older than that, or an update gap over five minutes, is
  flagged as stale instead of being silently used.
* Order-book timestamps are UTC milliseconds. The event timestamps are UTC.
* Depth is quote notional (price x base size) within the threshold measured
  from the mid. It is a lower bound when the 400 observed levels do not reach
  the threshold. Book-walk slippage is a lower bound when the visible book
  cannot fill the notional.
* The round-trip proxy sums the buy and sell walks of the entry book. It is
  not an exit-timestamp measurement and it ignores queue position, hidden
  liquidity, maker fills, simultaneous execution and fill probability.
* Fees are the project's OKX taker fees. Borrow and funding are out of scope.
* The source is public and can be revised by OKX; files are normally available
  with a T+3 delay. The probe records filenames and sizes for reproducibility.
"""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import math
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, BinaryIO, Iterable, Iterator

import numpy as np
import pandas as pd

from pares.config.loaders import AppConfig, load_config

sys.path.insert(0, str(Path(__file__).resolve().parent))
from basis_execution_data import (  # noqa: E402
    MAX_ENTRY_BP,
    MIN_ENTRY_BP,
    load_bars,
    load_events,
    utc_timestamp,
)
from probe_common import code_hash, content_hash, file_hash  # noqa: E402

OKX_HISTORY_URL = "https://www.okx.com/api/v5/public/market-data-history"
OKX_STATIC_HOST = "static.okx.com"
USER_AGENT = "pares-research/1.0 (paper; read-only order-book probe)"
MODULE = 4
LEVELS = 400
DEPTH_BPS = (5.0, 10.0, 25.0)
DEFAULT_NOTIONALS = (2_000.0, 25_000.0, 100_000.0)
SNAPSHOT_INTERVAL_MS = 60_000  # legacy files; 2026 files use 15 minutes
SNAPSHOT_REPLAY_WINDOW_MS = 15 * 60_000 + 5_000
MAX_UPDATE_LAG_MS = 5 * 60_000
AFTER_TARGET_TOLERANCE_MS = 1_000
DISCARD_DETAILS_LIMIT = 20


class ArchiveError(RuntimeError):
    """The public API did not return a usable archive."""


class BookError(RuntimeError):
    """The archive could not reconstruct a book at the event timestamp."""


def _stats(values: Iterable[Any]) -> dict[str, Any]:
    numbers = [
        float(value)
        for value in values
        if value is not None and math.isfinite(float(value))
    ]
    if not numbers:
        return {"n": 0}
    array = np.asarray(numbers, dtype=float)
    return {
        "n": len(numbers),
        "median": float(np.median(array)),
        "p25": float(np.quantile(array, 0.25)),
        "p75": float(np.quantile(array, 0.75)),
        "p90": float(np.quantile(array, 0.90)),
        "min": float(array.min()),
        "max": float(array.max()),
    }


def _share(values: Iterable[Any], predicate: Any) -> float | None:
    items = [value for value in values if value is not None]
    if not items:
        return None
    return float(sum(1 for value in items if predicate(value)) / len(items))


def complete_round_trip_share(rows: list[dict[str, Any]], key: str) -> float | None:
    """Share of usable rows with a complete two-leg round trip."""
    if not rows:
        return None
    return float(
        sum(
            1
            for row in rows
            if row["round_trip_proxy_bp"].get(key) is not None
        )
        / len(rows)
    )


def _finite(value: float | None) -> float | None:
    if value is None or not math.isfinite(float(value)):
        return None
    return float(value)


def side_of(event: dict[str, Any]) -> str:
    direction = event.get("direction")
    if direction == "short_basis":
        return "high"
    if direction == "long_basis":
        return "low"
    raise ValueError(f"unknown basis direction: {direction!r}")


def entry_sides(direction: str) -> dict[str, str]:
    """The side taken on each leg at entry."""
    if direction == "short_basis":
        return {"spot": "buy", "perp": "sell"}
    if direction == "long_basis":
        return {"spot": "sell", "perp": "buy"}
    raise ValueError(f"unknown basis direction: {direction!r}")


def _line_ts(raw: bytes) -> int | None:
    """Read the millisecond timestamp of an NDJSON line without full JSON."""
    marker = b'"ts":"'
    start = raw.find(marker)
    if start < 0:
        return None
    start += len(marker)
    end = raw.find(b'"', start)
    if end < 0:
        return None
    try:
        return int(raw[start:end])
    except ValueError:
        return None


@dataclass
class Book:
    bids: dict[float, float] = field(default_factory=dict)
    asks: dict[float, float] = field(default_factory=dict)

    @classmethod
    def from_snapshot(cls, payload: dict[str, Any]) -> "Book":
        book = cls()
        book._load(payload.get("bids"), book.bids)
        book._load(payload.get("asks"), book.asks)
        return book

    def apply(self, payload: dict[str, Any]) -> None:
        self._load(payload.get("bids"), self.bids)
        self._load(payload.get("asks"), self.asks)

    @staticmethod
    def _load(levels: Any, target: dict[float, float]) -> None:
        for level in levels or []:
            if not isinstance(level, (list, tuple)) or len(level) < 2:
                continue
            try:
                price = float(level[0])
                size = float(level[1])
            except (TypeError, ValueError):
                continue
            if not math.isfinite(price) or price <= 0:
                continue
            if not math.isfinite(size) or size <= 0:
                target.pop(price, None)
            else:
                target[price] = size

    def copy(self) -> "Book":
        return Book(dict(self.bids), dict(self.asks))


@dataclass(frozen=True)
class BookAtTime:
    book: Book
    snapshot_ts: int
    last_ts: int
    updates: int
    stale: bool
    after_target: bool


def book_at(lines: Iterable[bytes], target_ms: int) -> BookAtTime:
    """Reconstruct the book at ``target_ms`` from snapshot + updates.

    Earlier snapshots are not parsed and earlier updates are skipped. Only the
    last snapshot inside the replay window is materialised, which is what
    makes a daily archive cheap to scan without replaying the whole day.
    """
    active: Book | None = None
    snapshot_ts: int | None = None
    last_ts: int | None = None
    updates = 0
    last_snapshot_raw: bytes | None = None
    last_snapshot_ts: int | None = None
    after_target = False

    for raw in lines:
        if not raw:
            continue
        if b'"action":"snapshot"' in raw:
            ts = _line_ts(raw)
            if ts is None:
                continue
            if ts <= target_ms:
                last_snapshot_raw = raw
                last_snapshot_ts = ts
                if target_ms - ts <= SNAPSHOT_REPLAY_WINDOW_MS:
                    active = Book.from_snapshot(json.loads(raw))
                    snapshot_ts = ts
                    last_ts = ts
                    updates = 0
                continue

            # A snapshot after the event closes the window. If no snapshot
            # fell inside the window, use the latest one we saw, flagged stale.
            if active is not None:
                break
            if last_snapshot_raw is not None and last_snapshot_ts is not None:
                active = Book.from_snapshot(json.loads(last_snapshot_raw))
                snapshot_ts = last_snapshot_ts
                last_ts = last_snapshot_ts
                updates = 0
            else:
                active = Book.from_snapshot(json.loads(raw))
                snapshot_ts = ts
                last_ts = ts
                updates = 0
                after_target = True
            break

        if active is None:
            continue
        ts = _line_ts(raw)
        if ts is None:
            continue
        if ts > target_ms:
            break
        active.apply(json.loads(raw))
        last_ts = ts
        updates += 1

    if active is None:
        if last_snapshot_raw is not None and last_snapshot_ts is not None:
            active = Book.from_snapshot(json.loads(last_snapshot_raw))
            snapshot_ts = last_snapshot_ts
            last_ts = last_snapshot_ts
            updates = 0
        else:
            raise BookError(f"no snapshot at or before {target_ms}")

    assert snapshot_ts is not None
    assert last_ts is not None
    near_target = (
        after_target
        and snapshot_ts - target_ms <= AFTER_TARGET_TOLERANCE_MS
    )
    stale = (
        (after_target and not near_target)
        or target_ms - snapshot_ts > SNAPSHOT_REPLAY_WINDOW_MS
        or target_ms - last_ts > MAX_UPDATE_LAG_MS
    )
    return BookAtTime(
        book=active,
        snapshot_ts=snapshot_ts,
        last_ts=last_ts,
        updates=updates,
        stale=stale,
        after_target=after_target,
    )


def _tar_header_size(header: bytes) -> int:
    field = header[124:136].split(b"\0", 1)[0].strip()
    if not field:
        return 0
    return int(field, 8)


def iter_tar_lines(fileobj: BinaryIO) -> Iterator[bytes]:
    """Yield NDJSON lines from the first regular member of a tar.gz stream.

    ``tarfile`` in streaming mode is an order of magnitude slower than
    ``gzip`` here because it reads the huge member through a Python file
    wrapper.  The archive has a single regular member, so we parse the tar
    header ourselves and stream the member in 1 MiB chunks.  Extended
    headers (PAX/GNU) are skipped correctly.
    """
    with gzip.GzipFile(fileobj=fileobj, mode="rb") as stream:
        while True:
            header = stream.read(512)
            if len(header) < 512 or header == b"\0" * 512:
                return
            size = _tar_header_size(header)
            typeflag = header[156:157]
            if typeflag in (b"x", b"g", b"L", b"K"):
                stream.read(size)
                stream.read((-size) % 512)
                continue
            if typeflag in (b"0", b"\0"):
                remaining = size
                while remaining > 0:
                    line = stream.readline()
                    if not line:
                        break
                    if len(line) > remaining:
                        line = line[:remaining]
                    remaining -= len(line)
                    if line.strip():
                        yield line.rstrip(b"\n")
                stream.read((-size) % 512)
                return
            stream.read(size)
            stream.read((-size) % 512)


def fetch_book_at(url: str, target_ms: int, *, timeout: float) -> BookAtTime:
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(request, timeout=timeout) as response:
        lines = iter_tar_lines(response)
        try:
            return book_at(lines, target_ms)
        finally:
            lines.close()


def _retry_after(exc: urllib.error.HTTPError) -> float:
    value = exc.headers.get("Retry-After") if exc.headers else None
    try:
        return max(0.0, float(value))
    except (TypeError, ValueError):
        return 0.0


def fetch_book_with_retries(
    url: str,
    target_ms: int,
    *,
    timeout: float,
    attempts: int = 3,
) -> BookAtTime:
    last: Exception | None = None
    for attempt in range(attempts):
        try:
            return fetch_book_at(url, target_ms, timeout=timeout)
        except urllib.error.HTTPError as exc:
            last = exc
            if exc.code not in (429, 500, 502, 503, 504) or attempt == attempts - 1:
                raise
            time.sleep(max(2.0 * (attempt + 1), _retry_after(exc)))
        except (urllib.error.URLError, TimeoutError, EOFError, OSError) as exc:
            last = exc
            if attempt == attempts - 1:
                raise
            time.sleep(2.0 * (attempt + 1))
    assert last is not None
    raise last


class RateLimiter:
    def __init__(self, min_interval_s: float = 0.45) -> None:
        self.min_interval_s = max(0.0, float(min_interval_s))
        self._last = 0.0

    def wait(self) -> None:
        if self.min_interval_s <= 0:
            return
        delay = self.min_interval_s - (time.monotonic() - self._last)
        if delay > 0:
            time.sleep(delay)
        self._last = time.monotonic()


def _get_json(url: str, *, timeout: float, attempts: int = 3) -> dict[str, Any]:
    last: Exception | None = None
    for attempt in range(attempts):
        request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:
                payload = json.loads(response.read().decode("utf-8"))
            if not isinstance(payload, dict):
                raise ArchiveError("history API did not return a JSON object")
            return payload
        except urllib.error.HTTPError as exc:
            last = exc
            if exc.code not in (429, 500, 502, 503, 504) or attempt == attempts - 1:
                raise
            time.sleep(max(2.0 * (attempt + 1), _retry_after(exc)))
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            last = exc
            if attempt == attempts - 1:
                raise
            time.sleep(2.0 * (attempt + 1))
    assert last is not None
    raise last


def archive_query_url(symbol: str, day: str, inst_type: str, module: int = MODULE) -> str:
    timestamp = pd.Timestamp(day)
    if timestamp.tzinfo is None:
        timestamp = timestamp.tz_localize("UTC")
    begin = int(timestamp.floor("D").value // 1_000_000)
    if inst_type == "SPOT":
        key = "instIdList"
        value = f"{symbol}-USDT"
    elif inst_type == "SWAP":
        key = "instFamilyList"
        value = f"{symbol}-USDT"
    else:
        raise ValueError(f"unsupported instType: {inst_type!r}")
    params = {
        "module": str(module),
        "instType": inst_type,
        key: value,
        "dateAggrType": "daily",
        "begin": str(begin),
        "end": str(begin + 86_399_999),
    }
    return f"{OKX_HISTORY_URL}?{urllib.parse.urlencode(params)}"


@dataclass(frozen=True)
class Archive:
    symbol: str
    day: str
    inst_type: str
    filename: str
    size_mb: float
    url: str


def parse_archive(
    payload: dict[str, Any], symbol: str, day: str, inst_type: str
) -> Archive:
    if payload.get("code") != "0":
        raise ArchiveError(
            f"history API error for {symbol} {day} {inst_type}: "
            f"code={payload.get('code')!r} msg={payload.get('msg')!r}"
        )
    groups: list[dict[str, Any]] = []
    for item in payload.get("data") or []:
        if not isinstance(item, dict):
            continue
        for detail in item.get("details") or []:
            if isinstance(detail, dict):
                groups.extend(
                    group
                    for group in detail.get("groupDetails") or []
                    if isinstance(group, dict)
                )
    if not groups:
        raise ArchiveError(f"no order-book archive for {symbol} {day} {inst_type}")

    prefix = (
        f"{symbol}-USDT-L2orderbook-{LEVELS}lv-"
        if inst_type == "SPOT"
        else f"{symbol}-USDT-SWAP-L2orderbook-{LEVELS}lv-"
    )
    matches = [
        group
        for group in groups
        if str(group.get("filename") or "").startswith(prefix)
    ]
    if not matches:
        names = [str(group.get("filename")) for group in groups]
        raise ArchiveError(
            f"no {LEVELS}-level archive for {symbol} {day} {inst_type}; "
            f"filenames={names}"
        )
    group = matches[0]
    url = str(group.get("url") or "")
    parsed = urllib.parse.urlparse(url)
    if parsed.scheme != "https" or parsed.hostname != OKX_STATIC_HOST:
        raise ArchiveError(f"unexpected archive host for {symbol} {day}: {url!r}")
    try:
        size_mb = float(group.get("sizeMB") or 0.0)
    except (TypeError, ValueError):
        size_mb = 0.0
    return Archive(
        symbol=symbol,
        day=day,
        inst_type=inst_type,
        filename=str(group.get("filename") or ""),
        size_mb=size_mb,
        url=url,
    )


def fetch_archive(
    symbol: str,
    day: str,
    inst_type: str,
    *,
    limiter: RateLimiter,
    timeout: float,
) -> Archive:
    limiter.wait()
    payload = _get_json(
        archive_query_url(symbol, day, inst_type, MODULE), timeout=timeout
    )
    return parse_archive(payload, symbol, day, inst_type)


def depth_side(
    levels: list[tuple[float, float]],
    mid: float,
    side: str,
    threshold_bp: float,
    size_multiplier: float = 1.0,
) -> tuple[float, float, bool]:
    """Quote/base depth within ``threshold_bp`` and whether the book covers it."""
    quote = 0.0
    base = 0.0
    for price, size in levels:
        if side == "bid":
            if price > mid:
                continue
            distance = (mid - price) / mid * 1e4
        else:
            if price < mid:
                continue
            distance = (price - mid) / mid * 1e4
        if distance > threshold_bp:
            return quote, base, quote > 0
        base_size = size * size_multiplier
        quote += price * base_size
        base += base_size
    return quote, base, quote > 0


def walk_levels(
    levels: list[tuple[float, float]],
    notional_usd: float,
    side: str,
    mid: float,
    size_multiplier: float = 1.0,
) -> dict[str, Any]:
    """Walk the visible book and return the average fill and slippage."""
    if notional_usd <= 0 or mid <= 0:
        return {
            "avg_price": None,
            "filled_usd": 0.0,
            "filled_base": 0.0,
            "slippage_bp": None,
            "complete": False,
        }
    remaining = float(notional_usd)
    quote = 0.0
    base = 0.0
    for price, size in levels:
        if price <= 0 or size <= 0:
            continue
        level_quote = price * size * size_multiplier
        take = min(remaining, level_quote)
        quote += take
        base += take / price
        remaining -= take
        if remaining <= max(1e-9, notional_usd * 1e-12):
            break
    if base <= 0 or quote <= 0:
        return {
            "avg_price": None,
            "filled_usd": 0.0,
            "filled_base": 0.0,
            "slippage_bp": None,
            "complete": False,
        }
    average = quote / base
    if side == "buy":
        slippage = (average / mid - 1.0) * 1e4
    else:
        slippage = (1.0 - average / mid) * 1e4
    return {
        "avg_price": _finite(average),
        "filled_usd": _finite(quote),
        "filled_base": _finite(base),
        "slippage_bp": _finite(slippage),
        "complete": remaining <= max(1e-6, notional_usd * 1e-12),
    }


def leg_metrics(
    snapshot: BookAtTime,
    target_ms: int,
    entry_side: str,
    notionals: Iterable[float],
    *,
    size_multiplier: float = 1.0,
) -> dict[str, Any]:
    notionals = tuple(notionals)
    bids = sorted(snapshot.book.bids.items(), reverse=True)
    asks = sorted(snapshot.book.asks.items())
    snapshot_age_ms = max(0, target_ms - snapshot.snapshot_ts)
    after_target_ms = max(0, snapshot.snapshot_ts - target_ms)
    update_lag_ms = max(0, target_ms - snapshot.last_ts)
    base = {
        "snapshot_ts": pd.Timestamp(
            snapshot.snapshot_ts, unit="ms", tz="UTC"
        ).isoformat(),
        "last_ts": pd.Timestamp(snapshot.last_ts, unit="ms", tz="UTC").isoformat(),
        "snapshot_age_ms": snapshot_age_ms,
        "after_target_ms": after_target_ms,
        "update_lag_ms": update_lag_ms,
        "updates": snapshot.updates,
        "stale": snapshot.stale,
        "after_target": snapshot.after_target,
        "entry_side": entry_side,
        "size_multiplier": size_multiplier,
        "levels_bid": len(bids),
        "levels_ask": len(asks),
    }
    if not bids or not asks:
        return {
            **base,
            "best_bid": None,
            "best_ask": None,
            "mid": None,
            "spread_bp": None,
            "depth": {},
            "entry_depth_usd": {},
            "walk": {},
            "entry_slippage_bp": {},
            "entry_complete": {},
            "round_trip_bp": {},
            "quality": "empty",
            "usable": False,
        }

    best_bid = bids[0][0]
    best_ask = asks[0][0]
    mid = (best_bid + best_ask) / 2.0
    spread_bp = (best_ask - best_bid) / mid * 1e4
    crossed = best_bid >= best_ask

    depth: dict[str, dict[str, Any]] = {}
    for threshold in DEPTH_BPS:
        bid_quote, bid_base, bid_has_depth = depth_side(
            bids, mid, "bid", threshold, size_multiplier
        )
        ask_quote, ask_base, ask_has_depth = depth_side(
            asks, mid, "ask", threshold, size_multiplier
        )
        depth[str(int(threshold))] = {
            "bid_usd": _finite(bid_quote),
            "ask_usd": _finite(ask_quote),
            "bid_base": _finite(bid_base),
            "ask_base": _finite(ask_base),
            "bid_has_depth": bid_has_depth,
            "ask_has_depth": ask_has_depth,
            "entry_usd": _finite(
                bid_quote if entry_side == "sell" else ask_quote
            ),
            "entry_has_depth": (
                bid_has_depth if entry_side == "sell" else ask_has_depth
            ),
        }

    walk: dict[str, dict[str, Any]] = {}
    entry_slippage: dict[str, float | None] = {}
    entry_complete: dict[str, bool] = {}
    round_trip: dict[str, float | None] = {}
    for notional in notionals:
        key = str(int(notional))
        buy = walk_levels(asks, notional, "buy", mid, size_multiplier)
        sell = walk_levels(bids, notional, "sell", mid, size_multiplier)
        walk[key] = {"buy": buy, "sell": sell}
        chosen = buy if entry_side == "buy" else sell
        entry_slippage[key] = chosen["slippage_bp"]
        entry_complete[key] = bool(chosen["complete"])
        round_trip[key] = (
            _finite(buy["slippage_bp"] + sell["slippage_bp"])
            if buy["complete"] and sell["complete"]
            else None
        )

    quality = "ok"
    if crossed:
        quality = "crossed"
    elif snapshot.after_target and after_target_ms > AFTER_TARGET_TOLERANCE_MS:
        quality = "after_target"
    elif snapshot.stale:
        quality = "stale"
    usable = quality == "ok"
    return {
        **base,
        "best_bid": _finite(best_bid),
        "best_ask": _finite(best_ask),
        "mid": _finite(mid),
        "spread_bp": _finite(spread_bp),
        "depth": depth,
        "entry_depth_usd": {
            key: value["entry_usd"] for key, value in depth.items()
        },
        "walk": walk,
        "entry_slippage_bp": entry_slippage,
        "entry_complete": entry_complete,
        "round_trip_bp": round_trip,
        "quality": quality,
        "usable": usable,
    }


def _bar_open(
    bars: dict[tuple[str, str], pd.DataFrame],
    market: str,
    symbol: str,
    timestamp: pd.Timestamp,
) -> float | None:
    frame = bars.get((market, symbol))
    if frame is None:
        return None
    rows = frame.loc[frame["ts"] == timestamp]
    if rows.empty:
        return None
    return _finite(float(rows.iloc[0]["open"]))


def _mid_vs_open(mid: float | None, open_price: float | None) -> float | None:
    if mid is None or open_price is None or open_price <= 0:
        return None
    return _finite((mid / open_price - 1.0) * 1e4)


def build_event_row(
    event: dict[str, Any],
    spot_book: BookAtTime,
    perp_book: BookAtTime,
    spot_archive: Archive,
    perp_archive: Archive,
    *,
    notionals: Iterable[float],
    fees_bp: float,
    bars: dict[tuple[str, str], pd.DataFrame],
    model_slippage: dict[str, float | None] | None = None,
    perp_size_multiplier: float = 1.0,
) -> dict[str, Any]:
    notionals = tuple(notionals)
    timestamp = utc_timestamp(event["entry"])
    target_ms = int(timestamp.value // 1_000_000)
    direction = str(event["direction"])
    side = side_of(event)
    sides = entry_sides(direction)
    spot = leg_metrics(spot_book, target_ms, sides["spot"], notionals)
    perp = leg_metrics(
        perp_book,
        target_ms,
        sides["perp"],
        notionals,
        size_multiplier=perp_size_multiplier,
    )
    spot_open = _bar_open(bars, "spot", str(event["symbol"]), timestamp)
    perp_open = _bar_open(bars, "perp", str(event["symbol"]), timestamp)
    gross_bp = float(event["gross_bp"])
    entry_total: dict[str, float | None] = {}
    round_trip: dict[str, float | None] = {}
    net_round_trip: dict[str, float | None] = {}
    for notional in notionals:
        key = str(int(notional))
        spot_entry = spot["entry_slippage_bp"].get(key)
        perp_entry = perp["entry_slippage_bp"].get(key)
        entry_total[key] = (
            _finite(spot_entry + perp_entry)
            if spot_entry is not None and perp_entry is not None
            else None
        )
        spot_rt = spot["round_trip_bp"].get(key)
        perp_rt = perp["round_trip_bp"].get(key)
        total_rt = (
            _finite(spot_rt + perp_rt)
            if spot_rt is not None and perp_rt is not None
            else None
        )
        round_trip[key] = total_rt
        net_round_trip[key] = (
            _finite(gross_bp - fees_bp - total_rt) if total_rt is not None else None
        )
    entry_depth: dict[str, float | None] = {}
    entry_depth_has_depth: dict[str, bool] = {}
    for threshold in DEPTH_BPS:
        key = str(int(threshold))
        spot_depth = spot["entry_depth_usd"].get(key)
        perp_depth = perp["entry_depth_usd"].get(key)
        entry_depth[key] = (
            _finite(min(spot_depth, perp_depth))
            if spot_depth is not None and perp_depth is not None
            else None
        )
        entry_depth_has_depth[key] = bool(
            spot["depth"].get(key, {}).get("entry_has_depth")
            and perp["depth"].get(key, {}).get("entry_has_depth")
        )
    spread_total = (
        _finite(spot["spread_bp"] + perp["spread_bp"])
        if spot["spread_bp"] is not None and perp["spread_bp"] is not None
        else None
    )
    model = model_slippage or {}
    model_total = {
        key: _finite(model.get(key)) for key in (str(int(n)) for n in notionals)
    }
    model_net = {
        key: (
            _finite(gross_bp - fees_bp - model_total[key])
            if model_total[key] is not None
            else None
        )
        for key in model_total
    }
    book_minus_model = {
        key: (
            _finite(round_trip[key] - model_total[key])
            if round_trip[key] is not None and model_total[key] is not None
            else None
        )
        for key in (str(int(n)) for n in notionals)
    }
    usable = bool(spot["usable"] and perp["usable"])
    quality = "ok" if usable else "invalid"
    if not usable:
        if not spot["usable"]:
            quality = f"spot_{spot['quality']}"
        elif not perp["usable"]:
            quality = f"perp_{perp['quality']}"
    return {
        "symbol": str(event["symbol"]),
        "side": side,
        "direction": direction,
        "entry": str(timestamp),
        "exit": str(event.get("exit")),
        "entry_basis_bp": float(event["entry_basis_bp"]),
        "gross_bp": gross_bp,
        "spot": spot,
        "perp": perp,
        "spread_total_bp": spread_total,
        "entry_total_bp": entry_total,
        "round_trip_proxy_bp": round_trip,
        "net_round_trip_proxy_bp": net_round_trip,
        "entry_depth_usd": entry_depth,
        "entry_depth_has_depth": entry_depth_has_depth,
        "model_slippage_total_bp": model_total,
        "model_net_bp": model_net,
        "book_minus_model_bp": book_minus_model,
        "bar_open_spot": spot_open,
        "bar_open_perp": perp_open,
        "mid_vs_open_bp": {
            "spot": _mid_vs_open(spot["mid"], spot_open),
            "perp": _mid_vs_open(perp["mid"], perp_open),
        },
        "archives": {
            "spot": {
                "filename": spot_archive.filename,
                "sizeMB": spot_archive.size_mb,
            },
            "perp": {
                "filename": perp_archive.filename,
                "sizeMB": perp_archive.size_mb,
            },
        },
        "quality": quality,
        "usable": usable,
    }


def load_model_slippage(
    path: Path, notionals: Iterable[float]
) -> dict[tuple[str, int], dict[str, float | None]]:
    """Join the existing execution evidence by symbol and event millisecond."""
    if not path.is_file():
        return {}
    payload = json.loads(path.read_text(encoding="utf-8"))
    if payload.get("mode") != "paper" or payload.get("live_enabled") is not False:
        raise SystemExit(f"execution evidence is not paper-only: {path}")
    keys = {str(int(notional)) for notional in notionals}
    out: dict[tuple[str, int], dict[str, float | None]] = {}
    for row in payload.get("events_detail") or []:
        try:
            symbol = str(row["symbol"])
            timestamp = utc_timestamp(row["entry"])
            ms = int(timestamp.value // 1_000_000)
        except (KeyError, TypeError, ValueError):
            continue
        values: dict[str, float | None] = {}
        for key in keys:
            value = (row.get("model") or {}).get(key, {}).get("slip_total_bp")
            values[key] = _finite(value) if value is not None else None
        out[(symbol, ms)] = values
    return out


def load_contract_values(path: Path) -> tuple[dict[str, float], Path]:
    """Current OKX linear-swap contract value in base units per contract."""
    files = sorted(path.glob("okx_instruments_*.json"))
    if not files:
        raise SystemExit(f"no OKX instrument snapshot in {path}")
    latest = max(
        files, key=lambda item: json.loads(item.read_text(encoding="utf-8"))["captured_ms"]
    )
    payload = json.loads(latest.read_text(encoding="utf-8"))
    values: dict[str, float] = {}
    for row in payload.get("instruments") or []:
        if row.get("market") != "perp":
            continue
        if not str(row.get("inst_id") or "").endswith("-USDT-SWAP"):
            continue
        value = row.get("contract_value")
        if value is None:
            continue
        try:
            number = float(value)
        except (TypeError, ValueError):
            continue
        if math.isfinite(number) and number > 0:
            values[str(row["symbol"])] = number
    if not values:
        raise SystemExit(f"no USDT contract values in {latest}")
    return values, latest


def load_bars_safe(
    lake: Path, symbols: Iterable[str]
) -> dict[tuple[str, str], pd.DataFrame]:
    try:
        return load_bars(lake, symbols)
    except (FileNotFoundError, OSError, ValueError):
        return {}


def _summary_rows(
    rows: list[dict[str, Any]],
    notionals: Iterable[float],
) -> dict[str, Any]:
    notionals = tuple(notionals)
    usable = [row for row in rows if row.get("usable")]
    keys = [str(int(n)) for n in notionals]
    spread_spot = [row["spot"]["spread_bp"] for row in usable]
    spread_perp = [row["perp"]["spread_bp"] for row in usable]
    spread_total = [row["spread_total_bp"] for row in usable]
    entry_total = {
        key: _stats(row["entry_total_bp"].get(key) for row in usable)
        for key in keys
    }
    entry_total_complete = {
        key: _stats(
            row["entry_total_bp"].get(key)
            for row in usable
            if row["spot"]["entry_complete"].get(key)
            and row["perp"]["entry_complete"].get(key)
        )
        for key in keys
    }
    round_trip = {
        key: _stats(row["round_trip_proxy_bp"].get(key) for row in usable)
        for key in keys
    }
    net_round_trip = {
        key: _stats(row["net_round_trip_proxy_bp"].get(key) for row in usable)
        for key in keys
    }
    entry_complete = {
        key: _share(
            [
                row["spot"]["entry_complete"].get(key)
                and row["perp"]["entry_complete"].get(key)
                for row in usable
            ],
            lambda value: bool(value),
        )
        for key in keys
    }
    round_trip_complete = {
        key: complete_round_trip_share(usable, key) for key in keys
    }
    depth: dict[str, Any] = {}
    for threshold in DEPTH_BPS:
        threshold_key = str(int(threshold))
        values = [
            row["entry_depth_usd"].get(threshold_key) for row in usable
        ]
        depth[threshold_key] = {
            "entry_bottleneck_usd": _stats(values),
            "has_depth_share": _share(
                [
                    row["entry_depth_has_depth"].get(threshold_key)
                    for row in usable
                ],
                lambda value: bool(value),
            ),
            "below_notional_share": {
                key: _share(
                    values,
                    lambda value, notional=float(key): value is not None
                    and value < notional,
                )
                for key in keys
            },
        }
    model_comparison: dict[str, Any] = {}
    for key in keys:
        pairs = [
            (row["round_trip_proxy_bp"].get(key), row["model_slippage_total_bp"].get(key))
            for row in usable
        ]
        pairs = [(book, model) for book, model in pairs if book is not None and model is not None]
        model_comparison[key] = {
            "n": len(pairs),
            "book_median_bp": _stats(book for book, _ in pairs).get("median"),
            "model_median_bp": _stats(model for _, model in pairs).get("median"),
            "book_minus_model_median_bp": _stats(
                book - model for book, model in pairs
            ).get("median"),
            "book_lower_share": _share(
                [book - model for book, model in pairs],
                lambda value: value < 0,
            ),
        }
    mid_vs_open = [
        abs(value)
        for row in usable
        for value in (
            row["mid_vs_open_bp"].get("spot"),
            row["mid_vs_open_bp"].get("perp"),
        )
        if value is not None
    ]
    return {
        "events": len(rows),
        "usable": len(usable),
        "spread_bp": {
            "spot": _stats(spread_spot),
            "perp": _stats(spread_perp),
            "total": _stats(spread_total),
        },
        "entry_total_bp": entry_total,
        "entry_total_complete_bp": entry_total_complete,
        "round_trip_proxy_bp": round_trip,
        "net_round_trip_proxy_bp": net_round_trip,
        "entry_complete_share": entry_complete,
        "round_trip_complete_share": round_trip_complete,
        "depth": depth,
        "model_comparison": model_comparison,
        "quality": {
            "snapshot_age_ms": _stats(
                row["spot"]["snapshot_age_ms"] for row in usable
            ),
            "update_lag_ms": _stats(
                row["spot"]["update_lag_ms"] for row in usable
            ),
            "updates": _stats(row["spot"]["updates"] for row in usable),
            "levels_bid": _stats(
                row["spot"]["levels_bid"] for row in usable
            ),
            "levels_ask": _stats(
                row["spot"]["levels_ask"] for row in usable
            ),
            "mid_vs_open_abs_bp": _stats(mid_vs_open),
            "stale": sum(
                1
                for row in rows
                if row.get("spot", {}).get("stale")
                or row.get("perp", {}).get("stale")
            ),
            "invalid": len(rows) - len(usable),
            "crossed": sum(
                1
                for row in rows
                if row.get("spot", {}).get("quality") == "crossed"
                or row.get("perp", {}).get("quality") == "crossed"
            ),
            "after_target": sum(
                1
                for row in rows
                if row.get("spot", {}).get("quality") == "after_target"
                or row.get("perp", {}).get("quality") == "after_target"
            ),
        },
    }


def summarize(
    rows: list[dict[str, Any]],
    notionals: Iterable[float],
) -> dict[str, Any]:
    return {
        side: _summary_rows(
            [row for row in rows if side == "all" or row.get("side") == side],
            notionals,
        )
        for side in ("all", "high", "low")
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=Path("config"))
    parser.add_argument("--lake", type=Path, default=Path("data/lake"))
    parser.add_argument("--instruments", type=Path, default=Path("data/universe"))
    parser.add_argument(
        "--tail-evidence",
        type=Path,
        default=Path("docs/evidence/basis-tails-2026-11-29.json"),
    )
    parser.add_argument(
        "--execution-evidence",
        type=Path,
        default=Path("docs/evidence/basis-execution-2026-11-29.json"),
    )
    parser.add_argument("--json", type=Path)
    parser.add_argument("--limit", type=int, default=None)
    parser.add_argument("--timeout", type=float, default=120.0)
    parser.add_argument("--sleep", type=float, default=0.45)
    parser.add_argument("--no-bars", action="store_true")
    args = parser.parse_args()

    cfg = load_config(args.config)
    if cfg.settings.live_enabled:
        raise SystemExit("order-book probe is paper-only")
    contract_values, instrument_path = load_contract_values(args.instruments)
    spot_fee_bp = cfg.costs.fees.okx.spot.taker * 1e4
    perp_fee_bp = cfg.costs.fees.okx.perp.taker * 1e4
    fees_bp = 2.0 * spot_fee_bp + 2.0 * perp_fee_bp
    notionals = DEFAULT_NOTIONALS
    events = load_events(args.tail_evidence)
    if args.limit is not None:
        events = events[: max(0, args.limit)]
    symbols = sorted({str(event["symbol"]) for event in events})
    bars = (
        {}
        if args.no_bars
        else load_bars_safe(args.lake, symbols)
    )
    model_map = load_model_slippage(args.execution_evidence, notionals)
    limiter = RateLimiter(args.sleep)
    archives: dict[tuple[str, str, str], Archive | Exception] = {}
    rows: list[dict[str, Any]] = []
    errors: list[dict[str, Any]] = []

    for index, event in enumerate(events, 1):
        symbol = str(event.get("symbol") or "")
        try:
            timestamp = utc_timestamp(event["entry"])
            day = str(timestamp.date())
            required: dict[str, Archive] = {}
            for inst_type in ("SPOT", "SWAP"):
                key = (symbol, day, inst_type)
                cached = archives.get(key)
                if isinstance(cached, Exception):
                    raise cached
                if isinstance(cached, Archive):
                    required[inst_type] = cached
                    continue
                try:
                    archive = fetch_archive(
                        symbol,
                        day,
                        inst_type,
                        limiter=limiter,
                        timeout=args.timeout,
                    )
                except Exception as exc:
                    archives[key] = exc
                    raise
                archives[key] = archive
                required[inst_type] = archive
            target_ms = int(timestamp.value // 1_000_000)
            print(
                f"[{index}/{len(events)}] {symbol} {timestamp.isoformat()} "
                f"spot={required['SPOT'].size_mb:.1f}MB "
                f"perp={required['SWAP'].size_mb:.1f}MB",
                file=sys.stderr,
                flush=True,
            )
            spot_book = fetch_book_with_retries(
                required["SPOT"].url,
                target_ms,
                timeout=args.timeout,
            )
            perp_book = fetch_book_with_retries(
                required["SWAP"].url,
                target_ms,
                timeout=args.timeout,
            )
            if symbol not in contract_values:
                raise ArchiveError(f"no contract_value for {symbol}")
            row = build_event_row(
                event,
                spot_book,
                perp_book,
                required["SPOT"],
                required["SWAP"],
                notionals=notionals,
                fees_bp=fees_bp,
                bars=bars,
                model_slippage=model_map.get((symbol, target_ms)),
                perp_size_multiplier=contract_values[symbol],
            )
        except Exception as exc:  # noqa: BLE001 - one bad event must not stop the run
            detail = {
                "symbol": symbol,
                "entry": str(event.get("entry")),
                "error": f"{type(exc).__name__}: {exc}",
            }
            errors.append(detail)
            rows.append({**detail, "usable": False, "side": None})
            print(
                f"[{index}/{len(events)}] {symbol} ERROR {detail['error']}",
                file=sys.stderr,
                flush=True,
            )
            continue
        rows.append(row)
        print(
            f"[{index}/{len(events)}] {symbol} spread={row['spread_total_bp']}bp "
            f"entry2k={row['entry_total_bp']['2000']}bp "
            f"rt2k={row['round_trip_proxy_bp']['2000']}bp",
            file=sys.stderr,
            flush=True,
        )

    measured = [row for row in rows if row.get("usable")]
    if not measured:
        raise SystemExit(
            f"no usable events; errors={len(errors)} first={errors[:3]}"
        )

    archive_values = [
        archive for archive in archives.values() if isinstance(archive, Archive)
    ]
    archive_values.sort(key=lambda item: (item.symbol, item.day, item.inst_type))
    summary = summarize(rows, notionals)
    payload: dict[str, Any] = {
        "mode": "paper",
        "live_enabled": False,
        "kind": "basis_execution_book_diagnostic",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "scope": (
            "entry order-book execution only; no signal, carry, funding or borrow"
        ),
        "source": {
            "provider": "OKX",
            "endpoint": OKX_HISTORY_URL,
            "module": MODULE,
            "levels": LEVELS,
            "date_aggr_type": "daily",
            "format": "tar.gz/NDJSON",
            "timezone": "UTC",
            "snapshot_cadence_s": {
                "older_files": SNAPSHOT_INTERVAL_MS / 1000,
                "2026_files": 900,
            },
            "coverage": {
                "archives": len(archive_values),
                "expected_archives": 2 * len(
                    {(str(row.get("symbol")), str(row.get("entry"))[:10]) for row in events}
                ),
                "total_size_mb": round(
                    sum(archive.size_mb for archive in archive_values), 2
                ),
            },
            "contract_values": {
                symbol: contract_values[symbol]
                for symbol in symbols
                if symbol in contract_values
            },
            "instrument_snapshot": str(instrument_path),
            "note": (
                "public historical market data; no API key, no credentials, "
                "read-only; files are normally T+3"
            ),
        },
        "events": {
            "source": str(args.tail_evidence),
            "n": len(events),
            "measured": len(measured),
            "errors": len(errors),
            "high": sum(1 for row in measured if row.get("side") == "high"),
            "low": sum(1 for row in measured if row.get("side") == "low"),
            "filter": "50 <= |entry basis| <= 300 bp; hourly_both events",
            "error_details": errors[:DISCARD_DETAILS_LIMIT],
            "error_details_truncated": len(errors) > DISCARD_DETAILS_LIMIT,
        },
        "costs": {
            "spot_taker_bp": spot_fee_bp,
            "perp_taker_bp": perp_fee_bp,
            "fees_round_trip_bp": fees_bp,
            "note": "project OKX taker fees; borrow and funding excluded",
        },
        "summary": summary,
        "archives": [
            {
                "symbol": archive.symbol,
                "day": archive.day,
                "inst_type": archive.inst_type,
                "filename": archive.filename,
                "sizeMB": archive.size_mb,
                "url": archive.url,
            }
            for archive in archive_values
        ],
        "method": {
            "book": (
                "last 400-level snapshot at or before the event, plus updates "
                "up to the event; earlier snapshots/updates are skipped"
            ),
            "spread": "(best ask - best bid) / mid * 1e4",
            "depth": (
                "quote notional (price * base size) within +/-5/10/25 bp of "
                "mid; lower bound if the 400 visible levels do not reach it"
            ),
            "units": (
                "spot sizes are base units; SWAP sizes are contracts and are "
                "multiplied by the current contract_value (ctVal) in base units"
            ),
            "book_walk": (
                "market order walking asks (buy) or bids (sell); average fill "
                "versus mid; lower bound if visible depth is insufficient"
            ),
            "round_trip_proxy": (
                "buy walk + sell walk on the entry book; not an exit-timestamp "
                "measurement"
            ),
            "entry_sides": {
                "short_basis": "buy spot, sell perp",
                "long_basis": "sell spot, buy perp",
            },
            "fees": "2 * spot taker + 2 * perp taker, as in the execution probe",
            "quality": (
                "up to 15 min of updates after the last snapshot; a snapshot "
                "older than that, or update lag over 5 min, is flagged and "
                "excluded from the usable summary"
            ),
        },
        "limits": [
            "400 levels per side; depth beyond level 400 is unobserved",
            "SWAP sizes are converted with the current contract_value; the "
            "historical contract value may differ",
            "snapshot cadence is 1/min in older files and 15/min in 2026 files; "
            "venue update latency remains",
            "single venue (OKX); no simultaneous-leg or fill-probability model",
            "entry book only; round-trip is a proxy using both sides of that book",
            "no queue position, hidden liquidity, maker fills, funding or borrow",
            "public archives can be revised and are normally T+3",
            "events are selected ex post; this is execution diagnostics, not a signal",
            "no lake writes and no orders; the probe is read-only",
        ],
        "config_sha256": file_hash(
            [
                args.config / "settings.yaml",
                args.config / "universe.yaml",
                args.config / "costs.yaml",
                args.config / "strategy.yaml",
            ]
        ),
        "source_sha256": file_hash(
            [args.tail_evidence, instrument_path]
            + ([args.execution_evidence] if args.execution_evidence.is_file() else [])
        ),
        "probe_sha256": content_hash(Path(__file__)),
        "code_sha256": code_hash(
            [
                Path(__file__),
                Path(__file__).with_name("basis_execution_data.py"),
                Path(__file__).with_name("probe_common.py"),
            ]
        ),
        "events_detail": rows,
    }
    digest = hashlib.sha256(
        json.dumps(payload, sort_keys=True, default=str).encode()
    ).hexdigest()
    payload["run_id"] = f"basis-book-{digest[:12]}"
    if args.json:
        args.json.parent.mkdir(parents=True, exist_ok=True)
        args.json.write_text(
            json.dumps(payload, indent=2, ensure_ascii=False, default=str) + "\n",
            encoding="utf-8",
        )

    print("Eventos")
    print(
        json.dumps(
            {
                "n": payload["events"]["n"],
                "measured": payload["events"]["measured"],
                "errors": payload["events"]["errors"],
                "high": payload["events"]["high"],
                "low": payload["events"]["low"],
                "archives": payload["source"]["coverage"],
            },
            ensure_ascii=False,
        )
    )
    block = payload["summary"]["all"]
    print("Spread total bp", json.dumps(block["spread_bp"]["total"]))
    print("Profundidad entry 10 bp", json.dumps(block["depth"]["10"]["entry_bottleneck_usd"]))
    print("Slippage entry total bp", json.dumps(block["entry_total_bp"]))
    print("Round-trip proxy bp", json.dumps(block["round_trip_proxy_bp"]))
    print("Net round-trip proxy bp", json.dumps(block["net_round_trip_proxy_bp"]))
    print("Model comparison", json.dumps(block["model_comparison"]))
    print("Calidad", json.dumps(block["quality"]))
    if args.json:
        print(f"Evidencia: {args.json}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

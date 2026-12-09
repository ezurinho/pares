"""Append-only Parquet lake.

Guarantees, in order of importance:

1. a crash never leaves a half-written series (write to a temp file, then
   ``os.replace``, which is atomic on POSIX)
2. re-running a backfill is idempotent (dedupe on ``open_ts``, keep last)
3. invalid prices never enter the lake (rejected and counted, not silently kept)
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

from pares.domain.types import Bar, FundingRate, Market

BAR_COLUMNS: dict[str, str] = {
    "open_ts": "int64",
    "open": "float64",
    "high": "float64",
    "low": "float64",
    "close": "float64",
    "volume_base": "float64",
    "volume_quote": "float64",
    "trades": "Int32",
    "source": "string",
}

FUNDING_COLUMNS: dict[str, str] = {
    "funding_ts": "int64",
    "rate": "float64",
    "source": "string",
}


@dataclass(frozen=True, slots=True)
class AppendResult:
    path: Path
    added: int
    total: int
    rejected: int


def _atomic_write(frame: pd.DataFrame, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    frame.to_parquet(tmp, engine="pyarrow", compression="zstd", index=False)
    os.replace(tmp, path)


def _coerce(frame: pd.DataFrame, schema: dict[str, str]) -> pd.DataFrame:
    out = frame.copy()
    for column, dtype in schema.items():
        if column not in out.columns:
            out[column] = pd.NA
        out[column] = out[column].astype(dtype)
    return out[list(schema)]


class LakeWriter:
    def __init__(self, base_dir: Path | str) -> None:
        self.base = Path(base_dir)

    def bars_path(self, venue: str, market: Market, symbol: str, timeframe: str) -> Path:
        return self.base / venue / str(market.value) / symbol / f"{timeframe}.parquet"

    def funding_path(self, venue: str, symbol: str) -> Path:
        return self.base / venue / "perp" / symbol / "funding.parquet"

    def append_bars(
        self,
        *,
        venue: str,
        market: Market,
        symbol: str,
        timeframe: str,
        bars: list[Bar],
    ) -> AppendResult:
        path = self.bars_path(venue, market, symbol, timeframe)
        existing = pd.read_parquet(path) if path.is_file() else pd.DataFrame(columns=BAR_COLUMNS)

        rows = [bar.as_row() for bar in bars]
        rejected = 0
        fresh = pd.DataFrame(rows, columns=list(BAR_COLUMNS))
        if not fresh.empty:
            # A bar whose close is above its high (or below its low) is corrupt
            # data, not a price: the guarantee is that invalid prices never
            # enter the lake. Only checking ``high >= low`` let it through.
            # An infinite price passed every comparison (`inf > 0` is true and
            # `high >= top` holds when both are inf), so it entered the lake.
            # The guarantee is about valid prices, so finiteness is explicit.
            prices = fresh[["open", "high", "low", "close"]].to_numpy(dtype=float)
            finite = np.isfinite(prices).all(axis=1)
            top = fresh[["open", "close"]].max(axis=1)
            bottom = fresh[["open", "close"]].min(axis=1)
            valid = (
                finite
                & (fresh["open"] > 0)
                & (fresh["high"] > 0)
                & (fresh["low"] > 0)
                & (fresh["close"] > 0)
                & (fresh["high"] >= top)
                & (fresh["low"] <= bottom)
            )
            rejected = int((~valid).sum())
            fresh = fresh[valid]

        if fresh.empty:
            total = len(existing)
            if not path.is_file() and total == 0:
                return AppendResult(path=path, added=0, total=0, rejected=rejected)
            return AppendResult(path=path, added=0, total=total, rejected=rejected)

        before = set(existing["open_ts"].tolist()) if not existing.empty else set()
        merged = fresh.copy() if existing.empty else pd.concat([existing, fresh], ignore_index=True)
        merged = merged.drop_duplicates(subset=["open_ts"], keep="last")
        merged = merged.sort_values("open_ts").reset_index(drop=True)
        merged = _coerce(merged, BAR_COLUMNS)
        _atomic_write(merged, path)

        added = len(set(fresh["open_ts"].tolist()) - before)
        return AppendResult(path=path, added=added, total=len(merged), rejected=rejected)

    def append_funding(
        self,
        *,
        venue: str,
        symbol: str,
        rates: list[FundingRate],
    ) -> AppendResult:
        path = self.funding_path(venue, symbol)
        existing = (
            pd.read_parquet(path) if path.is_file() else pd.DataFrame(columns=FUNDING_COLUMNS)
        )
        if not rates:
            return AppendResult(path=path, added=0, total=len(existing), rejected=0)

        fresh = pd.DataFrame([rate.as_row() for rate in rates], columns=list(FUNDING_COLUMNS))
        # Funding did not have the gate the candles have: a NaN or an inf got
        # into the lake and failed much later, when it was converted to micro-USD
        # inside the backtest. It is rejected at the gate, not at consumption.
        finite = np.isfinite(
            pd.to_numeric(fresh["rate"], errors="coerce").to_numpy(dtype=float)
        )
        rejected = int((~finite).sum())
        fresh = fresh[finite]
        if fresh.empty:
            return AppendResult(path=path, added=0, total=len(existing), rejected=rejected)
        before = set(existing["funding_ts"].tolist()) if not existing.empty else set()
        merged = fresh.copy() if existing.empty else pd.concat([existing, fresh], ignore_index=True)
        merged = merged.drop_duplicates(subset=["funding_ts"], keep="last")
        merged = merged.sort_values("funding_ts").reset_index(drop=True)
        merged = _coerce(merged, FUNDING_COLUMNS)
        _atomic_write(merged, path)
        added = len(set(fresh["funding_ts"].tolist()) - before)
        return AppendResult(path=path, added=added, total=len(merged), rejected=rejected)

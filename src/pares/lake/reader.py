"""Range reads over the lake without loading the whole universe."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import pandas as pd


@dataclass(frozen=True, slots=True)
class SeriesRef:
    path: Path
    venue: str
    market: str
    symbol: str
    timeframe: str


class LakeReader:
    def __init__(self, base_dir: Path | str) -> None:
        self.base = Path(base_dir)

    def read_bars(
        self,
        *,
        venue: str,
        market: str,
        symbol: str,
        timeframe: str,
        start_ms: int | None = None,
        end_ms: int | None = None,
    ) -> pd.DataFrame:
        path = self.base / venue / market / symbol / f"{timeframe}.parquet"
        if not path.is_file():
            return pd.DataFrame()
        frame = pd.read_parquet(path)
        if start_ms is not None:
            frame = frame[frame["open_ts"] >= start_ms]
        if end_ms is not None:
            frame = frame[frame["open_ts"] <= end_ms]
        return frame.reset_index(drop=True)

    def read_funding(self, *, venue: str, symbol: str) -> pd.DataFrame:
        path = self.base / venue / "perp" / symbol / "funding.parquet"
        if not path.is_file():
            return pd.DataFrame()
        return pd.read_parquet(path).reset_index(drop=True)

    def last_bar_ts(
        self, *, venue: str, market: str, symbol: str, timeframe: str
    ) -> int | None:
        path = self.base / venue / market / symbol / f"{timeframe}.parquet"
        if not path.is_file():
            return None
        frame = pd.read_parquet(path, columns=["open_ts"])
        if frame.empty:
            return None
        return int(frame["open_ts"].max())

    def first_bar_ts(
        self, *, venue: str, market: str, symbol: str, timeframe: str
    ) -> int | None:
        path = self.base / venue / market / symbol / f"{timeframe}.parquet"
        if not path.is_file():
            return None
        frame = pd.read_parquet(path, columns=["open_ts"])
        if frame.empty:
            return None
        return int(frame["open_ts"].min())

    def list_series(self) -> list[SeriesRef]:
        if not self.base.is_dir():
            return []
        refs: list[SeriesRef] = []
        for path in sorted(self.base.rglob("*.parquet")):
            rel = path.relative_to(self.base).parts
            if len(rel) != 4:
                continue
            venue, market, symbol, filename = rel
            refs.append(
                SeriesRef(
                    path=path,
                    venue=venue,
                    market=market,
                    symbol=symbol,
                    timeframe=path.stem,
                )
            )
        return refs

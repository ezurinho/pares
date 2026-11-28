"""Value objects shared by every layer.

Time convention, fixed once and never negotiated per module:

* every timestamp is UTC milliseconds since epoch
* ``Bar.open_ts`` is the *opening* timestamp of the candle
* a bar is only visible at ``open_ts + timeframe_ms``
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum


class Market(StrEnum):
    SPOT = "spot"
    PERP = "perp"



TIMEFRAME_MINUTES: dict[str, int] = {
    "1m": 1,
    "3m": 3,
    "5m": 5,
    "15m": 15,
    "30m": 30,
    "1h": 60,
    "2h": 120,
    "4h": 240,
    "1d": 1440,
}


def timeframe_ms(tf: str) -> int:
    try:
        return TIMEFRAME_MINUTES[tf] * 60_000
    except KeyError as exc:  # pragma: no cover - guarded by config validation
        raise ValueError(f"unsupported timeframe: {tf}") from exc


@dataclass(frozen=True, slots=True)
class Bar:
    symbol: str
    market: Market
    open_ts: int
    open: float
    high: float
    low: float
    close: float
    volume_base: float
    volume_quote: float
    trades: int | None
    source: str

    def as_row(self) -> dict[str, object]:
        return {
            "open_ts": self.open_ts,
            "open": self.open,
            "high": self.high,
            "low": self.low,
            "close": self.close,
            "volume_base": self.volume_base,
            "volume_quote": self.volume_quote,
            "trades": self.trades,
            "source": self.source,
        }

    @property
    def close_ts(self) -> int:
        return self.open_ts


@dataclass(frozen=True, slots=True)
class FundingRate:
    symbol: str
    funding_ts: int
    rate: float
    source: str

    def as_row(self) -> dict[str, object]:
        return {
            "funding_ts": self.funding_ts,
            "rate": self.rate,
            "source": self.source,
        }


@dataclass(frozen=True, slots=True)
class Instrument:
    venue: str
    market: Market
    symbol: str
    inst_id: str
    tick_size: float
    lot_size: float
    listed_ts: int | None = None
    funding_interval_h: int = 8
    # Contract size in base currency (OKX ctVal / Gate quanto_multiplier).
    # It is needed for costs and execution and is captured with the snapshot.
    contract_value: float | None = None

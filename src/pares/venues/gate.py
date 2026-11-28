"""Gate.io v4 public market data.

Limits verified against the official docs on 2026-11-28:
  /spot/candlesticks              1000 points/request
  /futures/{settle}/candlesticks  2000 points/request, accepts from/to
  /futures/{settle}/funding_rate  deep history via from/to

Gate returns candle fields in a different order from OKX and seconds instead
of milliseconds; both are handled in the parsers, not at the call site.
"""

from __future__ import annotations

from pares.domain.types import Bar, FundingRate, Instrument, Market, timeframe_ms
from pares.venues.base import HttpClient, VenueError, last_closed_open
from pares.venues.ratelimit import TokenBucket

INTERVAL_MAP = {
    "1m": "1m",
    "5m": "5m",
    "15m": "15m",
    "30m": "30m",
    "1h": "1h",
    "4h": "4h",
    "1d": "1d",
}
SETTLE = "usdt"


class GateVenue:
    name = "gate"
    BASE = "https://api.gateio.ws/api/v4"
    # Verified live: Gate caps the *age* of ``from`` (not the range width) at 180
    # days. Older windows answer HTTP 400 "from time exceeds 180-day limit", so
    # this is a 6-month source, not an unlimited one.
    funding_lookback_days: int | None = 179

    def __init__(self, http: HttpClient, limiter: TokenBucket) -> None:
        self.http = http
        self._limit = limiter

    def _get(self, path: str, params: dict[str, str]) -> list:
        payload = self.http.get_json(self.BASE + path, params)
        if isinstance(payload, dict) and "message" in payload:
            raise VenueError(f"Gate error: {payload.get('message')}")
        if not isinstance(payload, list):
            return []
        return payload

    def instruments(self, market: Market) -> list[Instrument]:
        self._limit.acquire()
        if market is Market.SPOT:
            rows = self._get("/spot/currency_pairs", {})
        else:
            rows = self._get(f"/futures/{SETTLE}/contracts", {})
        out: list[Instrument] = []
        for row in rows:
            contract: float | None = None
            if market is Market.SPOT:
                pair = str(row.get("id", ""))
                if not pair.endswith("_USDT") or row.get("trade_status") != "tradable":
                    continue
                inst_id = pair
                symbol = pair.split("_")[0]
                tick = _float(row.get("precision"))
                lot = _float(row.get("amount_precision"))
            else:
                name = str(row.get("name", ""))
                if not name.endswith("_USDT"):
                    continue
                inst_id = name
                symbol = name.split("_")[0]
                tick = _float(row.get("order_price_round"))
                lot = _float(row.get("order_size_min"))
                contract = _float(row.get("quanto_multiplier")) or None
            out.append(
                Instrument(
                    venue=self.name,
                    market=market,
                    symbol=symbol,
                    inst_id=inst_id,
                    tick_size=tick,
                    lot_size=lot,
                    listed_ts=None,
                    funding_interval_h=int(float(row.get("funding_interval") or 28800) / 3600)
                    if market is Market.PERP
                    else 0,
                    contract_value=contract,
                )
            )
        return out

    def candles(
        self,
        *,
        inst_id: str,
        symbol: str,
        market: Market,
        timeframe: str,
        start_ms: int,
        end_ms: int,
    ) -> list[Bar]:
        if timeframe not in INTERVAL_MAP:
            raise ValueError(f"Gate does not support timeframe {timeframe}")
        tf_ms = timeframe_ms(timeframe)
        end_ms = min(end_ms, last_closed_open(_now_ms(), tf_ms))
        if end_ms <= start_ms:
            return []

        page = 1000 if market is Market.SPOT else 2000
        # Gate rejects a spot range spanning a full 1000 points with HTTP 400.
        # Verified live: 999 h -> 200, 1000 h -> 400. Stay one interval short.
        span_ms = (page - 1) * tf_ms
        path = (
            "/spot/candlesticks"
            if market is Market.SPOT
            else f"/futures/{SETTLE}/candlesticks"
        )
        key = "currency_pair" if market is Market.SPOT else "contract"

        found: dict[int, Bar] = {}
        cursor = start_ms
        while cursor < end_ms:
            chunk_end = min(cursor + span_ms, end_ms)
            self._limit.acquire()
            rows = self._get(
                path,
                {
                    key: inst_id,
                    "interval": INTERVAL_MAP[timeframe],
                    "from": str(cursor // 1000),
                    "to": str(chunk_end // 1000),
                },
            )
            for row in rows:
                bar = self._parse_bar(row, symbol, market)
                if bar is not None and start_ms <= bar.open_ts < end_ms:
                    found[bar.open_ts] = bar
            cursor = chunk_end
        return [found[ts] for ts in sorted(found)]

    @staticmethod
    def _parse_bar(row: object, symbol: str, market: Market) -> Bar | None:
        try:
            if market is Market.SPOT:
                # [t, quote_vol, close, high, low, open, base_vol, closed]
                ts_s = int(row[0])  # type: ignore[index]
                quote_vol = _float(row[1])  # type: ignore[index]
                close = _float(row[2])  # type: ignore[index]
                high = _float(row[3])  # type: ignore[index]
                low = _float(row[4])  # type: ignore[index]
                open_ = _float(row[5])  # type: ignore[index]
                base_vol = _float(row[6])  # type: ignore[index]
            else:
                ts_s = int(row["t"])  # type: ignore[index]
                close = _float(row["c"])  # type: ignore[index]
                high = _float(row["h"])  # type: ignore[index]
                low = _float(row["l"])  # type: ignore[index]
                open_ = _float(row["o"])  # type: ignore[index]
                # Gate futures: ``v`` is contracts, ``sum`` is quote volume (USDT).
                # Verified against a live BTC_USDT row: 17_031_388 contracts x
                # 1e-4 BTC x 58_572 = 99.8M USDT ~= the 100.06M ``sum``.
                quote_vol = _float(row.get("sum", 0))  # type: ignore[union-attr]
                base_vol = quote_vol / close if close > 0 else 0.0
        except (KeyError, IndexError, TypeError, ValueError):
            return None
        if min(open_, high, low, close) <= 0 or high < low:
            return None
        return Bar(
            symbol=symbol,
            market=market,
            open_ts=ts_s * 1000,
            open=open_,
            high=high,
            low=low,
            close=close,
            volume_base=base_vol,
            volume_quote=quote_vol,
            trades=None,
            source="gate",
        )

    def funding(
        self,
        *,
        inst_id: str,
        symbol: str,
        start_ms: int,
        end_ms: int,
    ) -> list[FundingRate]:
        found: dict[int, FundingRate] = {}
        cursor = start_ms
        # Gate caps a funding range at 180 days and rejects exactly 180:
        # {"label":"INVALID_PARAM_VALUE","message":"from time exceeds 180-day limit"}
        step_ms = 179 * 24 * 3600 * 1000
        # ``chunk_end`` reaches end_ms on the last slice; break explicitly instead
        # of looping forever on an inclusive bound.
        while cursor <= end_ms:
            chunk_end = min(cursor + step_ms, end_ms)
            self._limit.acquire()
            rows = self._get(
                f"/futures/{SETTLE}/funding_rate",
                {
                    "contract": inst_id,
                    "from": str(cursor // 1000),
                    "to": str(chunk_end // 1000),
                    "limit": "1000",
                },
            )
            for row in rows:
                ts = int(row["t"]) * 1000
                if start_ms <= ts <= end_ms:
                    found[ts] = FundingRate(
                        symbol=symbol,
                        funding_ts=ts,
                        rate=_float(row["r"]),
                        source="gate_realized",
                    )
            if chunk_end >= end_ms:
                break
            cursor = chunk_end
        return [found[ts] for ts in sorted(found)]


def _float(value: object) -> float:
    if value is None or value == "":
        return 0.0
    return float(value)


def _now_ms() -> int:
    import time

    return int(time.time() * 1000)

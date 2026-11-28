"""OKX v5 public market data.

Limits verified against the official docs on 2026-11-28:
  /market/history-candles      300 rows/request, 20 req per 2 s per IP
  /public/funding-rate-history 400 rows/request, 10 req per 2 s per IP+instrument
  /public/instruments          20 req per 2 s per IP

Two details that silently corrupt a dataset if ignored:
  * rows carry a ``confirm`` flag; ``0`` is a candle still being built
  * spot and swap return volume in different units (see ``_parse_bar``)
"""

from __future__ import annotations

from pares.domain.types import Bar, FundingRate, Instrument, Market, timeframe_ms
from pares.venues.base import HttpClient, VenueError, last_closed_open
from pares.venues.ratelimit import TokenBucket

BAR_MAP = {
    "1m": "1m",
    "3m": "3m",
    "5m": "5m",
    "15m": "15m",
    "30m": "30m",
    "1h": "1H",
    "2h": "2H",
    "4h": "4H",
    "1d": "1D",
}
INST_TYPE = {Market.SPOT: "SPOT", Market.PERP: "SWAP"}
PAGE_CANDLES = 300
PAGE_FUNDING = 400


class OKXVenue:
    name = "okx"
    BASE = "https://www.okx.com"
    # OKX publishes roughly three months of funding history (documented limit).
    funding_lookback_days: int | None = 89

    def __init__(
        self,
        http: HttpClient,
        candles_limiter: TokenBucket,
        funding_limiter: TokenBucket,
        instruments_limiter: TokenBucket,
    ) -> None:
        self.http = http
        self._candles_limit = candles_limiter
        self._funding_limit = funding_limiter
        self._instruments_limit = instruments_limiter

    def _get(self, path: str, params: dict[str, str]) -> list[dict]:
        payload = self.http.get_json(self.BASE + path, params)
        if not isinstance(payload, dict):
            raise VenueError(f"unexpected OKX payload from {path}")
        code = str(payload.get("code", "0"))
        if code != "0":
            raise VenueError(
                f"OKX error {code} from {path}: {payload.get('msg')}", code=code
            )
        data = payload.get("data")
        if not isinstance(data, list):
            return []
        return data

    def instruments(self, market: Market) -> list[Instrument]:
        self._instruments_limit.acquire()
        rows = self._get("/api/v5/public/instruments", {"instType": INST_TYPE[market]})
        out: list[Instrument] = []
        for row in rows:
            if row.get("state") != "live":
                continue
            inst_id = str(row["instId"])
            symbol = inst_id.split("-")[0]
            try:
                tick = float(row.get("tickSz") or 0.0)
                lot = float(row.get("lotSz") or 0.0)
                # ctVal is only meaningful for swaps; spot rows report "1".
                contract = (
                    float(row.get("ctVal") or 0.0) or None
                    if market is Market.PERP
                    else None
                )
            except (TypeError, ValueError):
                continue
            listed = row.get("listTime")
            out.append(
                Instrument(
                    venue=self.name,
                    market=market,
                    symbol=symbol,
                    inst_id=inst_id,
                    tick_size=tick,
                    lot_size=lot,
                    listed_ts=int(listed) if listed else None,
                    funding_interval_h=0 if market is Market.SPOT else 8,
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
        if timeframe not in BAR_MAP:
            raise ValueError(f"OKX does not support timeframe {timeframe}")
        tf_ms = timeframe_ms(timeframe)
        end_ms = min(end_ms, last_closed_open(_now_ms(), tf_ms))
        if end_ms <= start_ms:
            return []

        found: dict[int, Bar] = {}
        cursor = end_ms
        while cursor > start_ms:
            self._candles_limit.acquire()
            params = {
                "instId": inst_id,
                "bar": BAR_MAP[timeframe],
                "limit": str(PAGE_CANDLES),
                "after": str(cursor),
            }
            rows = self._get("/api/v5/market/history-candles", params)
            if not rows:
                break
            oldest: int | None = None
            for row in rows:
                if len(row) < 9 or str(row[8]) != "1":
                    continue
                ts = int(row[0])
                oldest = ts if oldest is None else min(oldest, ts)
                if start_ms <= ts < end_ms:
                    found[ts] = self._parse_bar(row, symbol, market)
            if oldest is None or oldest <= start_ms or oldest >= cursor:
                break
            cursor = oldest
        return [found[ts] for ts in sorted(found)]

    @staticmethod
    def _parse_bar(row: list, symbol: str, market: Market) -> Bar:
        open_ts = int(row[0])
        o, h, low, c = (float(row[i]) for i in range(1, 5))
        vol = float(row[5])
        vol_ccy = float(row[6])
        vol_quote = float(row[7]) if len(row) > 7 and row[7] not in (None, "") else 0.0
        if market is Market.SPOT:
            volume_base, quote = vol, vol_ccy
        else:
            volume_base, quote = vol_ccy, vol_quote
        return Bar(
            symbol=symbol,
            market=market,
            open_ts=open_ts,
            open=o,
            high=h,
            low=low,
            close=c,
            volume_base=volume_base,
            volume_quote=quote,
            trades=None,
            source="okx",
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
        cursor = end_ms + 1
        while cursor > start_ms:
            self._funding_limit.acquire()
            rows = self._get(
                "/api/v5/public/funding-rate-history",
                {"instId": inst_id, "limit": str(PAGE_FUNDING), "after": str(cursor)},
            )
            if not rows:
                break
            oldest: int | None = None
            for row in rows:
                ts = int(row["fundingTime"])
                oldest = ts if oldest is None else min(oldest, ts)
                if not (start_ms <= ts <= end_ms):
                    continue
                raw = row.get("realizedRate") or row.get("fundingRate") or "0"
                found[ts] = FundingRate(
                    symbol=symbol,
                    funding_ts=ts,
                    rate=float(raw),
                    source="okx_realized",
                )
            if oldest is None or oldest <= start_ms or oldest >= cursor:
                break
            cursor = oldest
        return [found[ts] for ts in sorted(found)]


def _now_ms() -> int:
    import time

    return int(time.time() * 1000)

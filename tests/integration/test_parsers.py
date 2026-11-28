from typing import Any

import pytest

from pares.domain.types import Market
from pares.venues.base import HttpClient
from pares.venues.gate import GateVenue
from pares.venues.okx import OKXVenue
from pares.venues.ratelimit import TokenBucket


def _okx_venue() -> OKXVenue:
    bucket = TokenBucket(1_000, 1.0)
    return OKXVenue(HttpClient.__new__(HttpClient), bucket, bucket, bucket)  # type: ignore[arg-type]


def _gate_venue() -> GateVenue:
    return GateVenue(HttpClient.__new__(HttpClient), TokenBucket(1_000, 1.0))  # type: ignore[arg-type]


def test_okx_spot_row_maps_base_and_quote_volume() -> None:
    row = ["1700000000000", "100", "110", "90", "105", "12.5", "1312.5", "1312.5", "1"]
    bar = OKXVenue._parse_bar(row, "BTC", Market.SPOT)
    assert bar.open_ts == 1700000000000
    assert bar.close == 105.0
    assert bar.volume_base == 12.5
    assert bar.volume_quote == 1312.5


def test_okx_perp_row_uses_contract_and_quote_fields() -> None:
    row = ["1700000000000", "100", "110", "90", "105", "500", "2.4", "252", "1"]
    bar = OKXVenue._parse_bar(row, "BTC", Market.PERP)
    assert bar.volume_base == 2.4
    assert bar.volume_quote == 252.0


def test_okx_candles_skip_unconfirmed_rows(monkeypatch: pytest.MonkeyPatch) -> None:
    venue = _okx_venue()
    start, end = 1_700_000_000_000, 1_700_000_000_000 + 3 * 3_600_000

    pages: list[list[list[str]]] = [
        [
            [str(end - 3_600_000), "1", "1", "1", "1", "1", "1", "1", "1"],
            [str(end - 2 * 3_600_000), "1", "1", "1", "2", "1", "1", "1", "0"],
        ],
        [],
    ]

    def fake_get(path: str, params: dict[str, str]) -> list[Any]:
        return pages.pop(0)

    monkeypatch.setattr(venue, "_get", fake_get)
    bars = venue.candles(
        inst_id="BTC-USDT",
        symbol="BTC",
        market=Market.SPOT,
        timeframe="1h",
        start_ms=start,
        end_ms=end,
    )
    assert len(bars) == 1
    assert bars[0].close == 1.0


def test_gate_spot_row_field_order() -> None:
    row = ["1700000000", "1312.5", "105", "110", "90", "100", "12.5", "true"]
    bar = GateVenue._parse_bar(row, "BTC", Market.SPOT)
    assert bar is not None
    assert bar.open_ts == 1700000000000
    assert bar.open == 100.0
    assert bar.close == 105.0
    assert bar.high == 110.0
    assert bar.low == 90.0
    assert bar.volume_base == 12.5


def test_gate_rejects_impossible_candle() -> None:
    row = ["1700000000", "1", "105", "90", "110", "100", "12.5", "true"]
    assert GateVenue._parse_bar(row, "BTC", Market.SPOT) is None


def test_gate_futures_row_uses_sum_as_quote_volume() -> None:
    # Live sample: v is contracts, sum is USDT quote volume.
    row = {"t": 1700000000, "v": 252.0, "c": "105", "h": "110", "l": "90", "o": "100", "sum": "2.4"}
    bar = GateVenue._parse_bar(row, "BTC", Market.PERP)
    assert bar is not None
    assert bar.volume_quote == 2.4
    assert bar.volume_base == pytest.approx(2.4 / 105.0)


def test_gate_spot_chunks_stay_under_the_point_limit(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    venue = _gate_venue()
    seen: list[tuple[int, int]] = []

    def fake_get(path: str, params: dict[str, str]) -> list:
        seen.append((int(params["from"]), int(params["to"])))
        return []

    monkeypatch.setattr(venue, "_get", fake_get)
    start = 1_700_000_000_000
    end = start + 60 * 24 * 3_600_000
    venue.candles(
        inst_id="BTC_USDT",
        symbol="BTC",
        market=Market.SPOT,
        timeframe="1h",
        start_ms=start,
        end_ms=end,
    )
    assert len(seen) >= 2, "a 60-day range must be split into several requests"
    for start_s, end_s in seen:
        assert (end_s - start_s) / 3600 <= 999, "Gate returns 400 at a full 1000-point span"


def test_gate_funding_chunks_stay_under_180_days(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    venue = _gate_venue()
    seen: list[tuple[int, int]] = []

    def fake_get(path: str, params: dict[str, str]) -> list:
        seen.append((int(params["from"]), int(params["to"])))
        return []

    monkeypatch.setattr(venue, "_get", fake_get)
    start = 1_700_000_000_000
    end = start + 400 * 24 * 3_600_000
    venue.funding(inst_id="BTC_USDT", symbol="BTC", start_ms=start, end_ms=end)
    assert len(seen) >= 3
    for start_s, end_s in seen:
        assert (end_s - start_s) < 180 * 86_400, "Gate rejects ranges of 180 days or more"


def test_gate_funding_terminates_on_an_inclusive_bound(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    venue = _gate_venue()
    calls = {"n": 0}

    def fake_get(path: str, params: dict[str, str]) -> list[dict[str, str]]:
        calls["n"] += 1
        assert calls["n"] < 5, "funding must not loop on the last chunk"
        end_s = int(params["to"])
        return [{"t": str(end_s - 3600), "r": "0.0001"}]

    monkeypatch.setattr(venue, "_get", fake_get)
    start = 1_700_000_000_000
    rates = venue.funding(
        inst_id="BTC_USDT", symbol="BTC", start_ms=start, end_ms=start + 3 * 3_600_000
    )
    assert calls["n"] == 1
    assert len(rates) == 1

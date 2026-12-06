from pathlib import Path

import pandas as pd

import math

from pares.domain.types import Bar, FundingRate, Market
from pares.lake.reader import LakeReader
from pares.lake.writer import LakeWriter

TF_MS = 60 * 60 * 1000


def _bar(ts: int, close: float = 100.0) -> Bar:
    return Bar(
        symbol="BTC",
        market=Market.SPOT,
        open_ts=ts,
        open=close,
        high=close,
        low=close,
        close=close,
        volume_base=1.0,
        volume_quote=close,
        trades=None,
        source="test",
    )


def test_append_is_idempotent(tmp_path: Path) -> None:
    writer = LakeWriter(tmp_path)
    bars = [_bar(0), _bar(TF_MS), _bar(2 * TF_MS)]
    first = writer.append_bars(
        venue="okx", market=Market.SPOT, symbol="BTC", timeframe="1h", bars=bars
    )
    second = writer.append_bars(
        venue="okx", market=Market.SPOT, symbol="BTC", timeframe="1h", bars=bars
    )
    assert first.added == 3 and first.total == 3
    assert second.added == 0 and second.total == 3


def test_dedupe_keeps_the_latest_version(tmp_path: Path) -> None:
    writer = LakeWriter(tmp_path)
    writer.append_bars(
        venue="okx", market=Market.SPOT, symbol="BTC", timeframe="1h", bars=[_bar(TF_MS, 100.0)]
    )
    writer.append_bars(
        venue="okx", market=Market.SPOT, symbol="BTC", timeframe="1h", bars=[_bar(TF_MS, 101.0)]
    )
    frame = pd.read_parquet(tmp_path / "okx" / "spot" / "BTC" / "1h.parquet")
    assert len(frame) == 1
    assert frame["close"].iloc[0] == 101.0


def test_invalid_prices_are_rejected_not_stored(tmp_path: Path) -> None:
    writer = LakeWriter(tmp_path)
    bad = Bar(
        symbol="BTC",
        market=Market.SPOT,
        open_ts=0,
        open=-1.0,
        high=1.0,
        low=1.0,
        close=1.0,
        volume_base=0.0,
        volume_quote=0.0,
        trades=None,
        source="test",
    )
    result = writer.append_bars(
        venue="okx", market=Market.SPOT, symbol="BTC", timeframe="1h", bars=[bad]
    )
    assert result.rejected == 1
    assert result.total == 0


def test_an_infinite_price_is_rejected_like_a_nan(tmp_path: Path) -> None:
    writer = LakeWriter(tmp_path)
    infinite = Bar(
        symbol="BTC",
        market=Market.SPOT,
        open_ts=TF_MS,
        open=float("inf"),
        high=float("inf"),
        low=1.0,
        close=100.0,
        volume_base=1.0,
        volume_quote=100.0,
        trades=None,
        source="test",
    )
    result = writer.append_bars(
        venue="okx",
        market=Market.SPOT,
        symbol="BTC",
        timeframe="1h",
        bars=[_bar(0), infinite],
    )
    assert result.rejected == 1
    assert result.added == 1 and result.total == 1
    frame = pd.read_parquet(result.path)
    assert frame["open_ts"].tolist() == [0]
    assert frame["open"].tolist() == [100.0]


def test_bars_whose_high_or_low_is_out_of_order_are_rejected(tmp_path: Path) -> None:
    writer = LakeWriter(tmp_path)
    good = _bar(0)
    above_high = Bar(
        symbol="BTC",
        market=Market.SPOT,
        open_ts=TF_MS,
        open=100.0,
        high=100.5,
        low=99.0,
        close=101.0,
        volume_base=1.0,
        volume_quote=100.0,
        trades=None,
        source="test",
    )
    below_low = Bar(
        symbol="BTC",
        market=Market.SPOT,
        open_ts=2 * TF_MS,
        open=100.0,
        high=101.0,
        low=99.5,
        close=98.0,
        volume_base=1.0,
        volume_quote=100.0,
        trades=None,
        source="test",
    )
    result = writer.append_bars(
        venue="okx",
        market=Market.SPOT,
        symbol="BTC",
        timeframe="1h",
        bars=[good, above_high, below_low],
    )
    assert result.rejected == 2
    assert result.total == 1
    reader = LakeReader(tmp_path)
    frame = reader.read_bars(
        venue="okx", market="spot", symbol="BTC", timeframe="1h"
    )
    assert frame["open_ts"].tolist() == [0]


def test_range_read_and_last_timestamp(tmp_path: Path) -> None:
    writer = LakeWriter(tmp_path)
    bars = [_bar(i * TF_MS) for i in range(10)]
    writer.append_bars(
        venue="okx", market=Market.SPOT, symbol="BTC", timeframe="1h", bars=bars
    )
    reader = LakeReader(tmp_path)
    frame = reader.read_bars(
        venue="okx", market="spot", symbol="BTC", timeframe="1h", start_ms=3 * TF_MS, end_ms=5 * TF_MS
    )
    assert frame["open_ts"].tolist() == [3 * TF_MS, 4 * TF_MS, 5 * TF_MS]
    assert reader.last_bar_ts(
        venue="okx", market="spot", symbol="BTC", timeframe="1h"
    ) == 9 * TF_MS


def test_nonfinite_funding_rates_are_rejected_not_stored(tmp_path: Path) -> None:
    writer = LakeWriter(tmp_path)
    rates = [
        FundingRate(symbol="BTC", funding_ts=0, rate=math.nan, source="test"),
        FundingRate(symbol="BTC", funding_ts=TF_MS, rate=math.inf, source="test"),
        FundingRate(symbol="BTC", funding_ts=2 * TF_MS, rate=0.0001, source="test"),
    ]
    result = writer.append_funding(venue="okx", symbol="BTC", rates=rates)
    assert result.rejected == 2
    assert result.added == 1
    assert result.total == 1
    frame = pd.read_parquet(tmp_path / "okx" / "perp" / "BTC" / "funding.parquet")
    assert len(frame) == 1
    assert frame["rate"].iloc[0] == 0.0001

import json
from pathlib import Path

import pandas as pd
import pytest

from pares.config.models import SymbolSpec, UniverseFilters
from pares.domain.types import Instrument, Market
from pares.universe import (
    ADV_LOW,
    ADV_UNMEASURED,
    INCLUDED,
    LISTED_SHORT,
    LISTED_UNKNOWN,
    NO_PERP,
    NO_SPOT,
    InstrumentRecord,
    InstrumentSnapshot,
    build_universe_report,
    load_latest_snapshot,
    load_snapshot,
    measure_adv,
    select_universe,
    snapshot_from_instruments,
    write_snapshot,
)

DAY_MS = 86_400_000
START = 1_672_531_200_000  # 2023-01-01 00:00 UTC
LISTED_OLD = START - 1_000 * DAY_MS


def _spec(symbol: str) -> SymbolSpec:
    return SymbolSpec(symbol=symbol, group="test")


def _record(
    symbol: str,
    market: str,
    *,
    listed_ts: int | None = LISTED_OLD,
) -> InstrumentRecord:
    inst_id = f"{symbol}-USDT" if market == "spot" else f"{symbol}-USDT-SWAP"
    return InstrumentRecord(
        venue="okx",
        market=market,
        symbol=symbol,
        inst_id=inst_id,
        tick_size=0.01,
        lot_size=0.1,
        listed_ts=listed_ts,
        funding_interval_h=8,
        contract_value=1.0 if market == "perp" else None,
    )


def _both(symbol: str, *, listed_ts: int | None = LISTED_OLD) -> list[InstrumentRecord]:
    return [
        _record(symbol, "spot", listed_ts=listed_ts),
        _record(symbol, "perp", listed_ts=listed_ts),
    ]


def _snapshot(records: list[InstrumentRecord], captured_ms: int = START) -> InstrumentSnapshot:
    return InstrumentSnapshot(
        venue="okx",
        captured_ms=captured_ms,
        valid_from=captured_ms,
        valid_to=None,
        instruments=tuple(records),
    )


def _bars(volume_per_day: float, *, days: int = 30, bars_per_day: int = 24) -> pd.DataFrame:
    rows = []
    for day in range(days):
        for hour in range(bars_per_day):
            rows.append(
                {
                    "open_ts": START + day * DAY_MS + hour * 3_600_000,
                    "volume_quote": volume_per_day / bars_per_day,
                }
            )
    return pd.DataFrame(rows)


class _Reader:
    def __init__(self, frames: dict[str, pd.DataFrame]) -> None:
        self.frames = frames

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
        frame = self.frames.get(symbol)
        if frame is None:
            return pd.DataFrame()
        if start_ms is not None:
            frame = frame[frame["open_ts"] >= start_ms]
        if end_ms is not None:
            frame = frame[frame["open_ts"] <= end_ms]
        return frame.reset_index(drop=True)


def _instrument(symbol: str, market: Market, listed_ts: int | None) -> Instrument:
    return Instrument(
        venue="okx",
        market=market,
        symbol=symbol,
        inst_id=f"{symbol}-USDT" if market is Market.SPOT else f"{symbol}-USDT-SWAP",
        tick_size=0.01,
        lot_size=0.1,
        listed_ts=listed_ts,
        contract_value=1.0 if market is Market.PERP else None,
    )


def test_listing_rule_uses_list_time_when_the_lake_starts_with_the_window() -> None:
    # Both symbols have full bars from the lake start. Only listTime can tell
    # that APT had 73 days of history on 2023-01-01.
    records = [
        *_both("APT", listed_ts=START - 73 * DAY_MS),
        *_both("BTC"),
    ]
    reader = _Reader({"APT": _bars(500_000_000), "BTC": _bars(100_000_000)})

    selection = select_universe(
        reader,  # type: ignore[arg-type]
        [_spec("APT"), _spec("BTC")],
        _snapshot(records),
        as_of_ms=START,
        filters=UniverseFilters(),
        venue="okx",
    )

    assert selection.symbols == ("BTC",)
    apt = next(row for row in selection.decisions if row.symbol == "APT")
    assert apt.included is False
    assert apt.reason == LISTED_SHORT
    assert apt.listed_days == pytest.approx(73.0)


def test_adv_floor_is_applied_to_the_perp_and_reports_the_measurement() -> None:
    records = [*_both("AAA"), *_both("BBB")]
    reader = _Reader({"AAA": _bars(26_000_000), "BBB": _bars(24_000_000)})

    selection = select_universe(
        reader,  # type: ignore[arg-type]
        [_spec("AAA"), _spec("BBB")],
        _snapshot(records),
        as_of_ms=START,
        filters=UniverseFilters(),
        venue="okx",
    )

    assert selection.symbols == ("AAA",)
    bbb = next(row for row in selection.decisions if row.symbol == "BBB")
    assert bbb.reason == ADV_LOW
    assert bbb.adv_usd == pytest.approx(24_000_000)
    assert bbb.adv_days == 30


def test_adv_is_unmeasured_without_enough_complete_days() -> None:
    records = [*_both("AAA")]
    reader = _Reader({"AAA": _bars(100_000_000, days=10)})

    selection = select_universe(
        reader,  # type: ignore[arg-type]
        [_spec("AAA")],
        _snapshot(records),
        as_of_ms=START,
        filters=UniverseFilters(),
        venue="okx",
    )

    decision = selection.decisions[0]
    assert decision.reason == ADV_UNMEASURED
    assert decision.adv_days == 10


def test_adv_ignores_the_bar_opening_at_the_end_of_the_window() -> None:
    reader = _Reader({"AAA": _bars(25_000_000, days=31)})

    adv = measure_adv(
        reader,  # type: ignore[arg-type]
        venue="okx",
        symbol="AAA",
        start_ms=START,
        days=30,
    )

    assert adv.days == 30
    assert adv.adv_usd == pytest.approx(25_000_000)


def test_missing_spot_is_excluded_only_when_spot_is_required() -> None:
    records = [_record("AAA", "perp")]
    reader = _Reader({"AAA": _bars(100_000_000)})

    strict = select_universe(
        reader,  # type: ignore[arg-type]
        [_spec("AAA")],
        _snapshot(records),
        as_of_ms=START,
        filters=UniverseFilters(),
        venue="okx",
    )
    assert strict.decisions[0].reason == NO_SPOT

    relaxed = select_universe(
        reader,  # type: ignore[arg-type]
        [_spec("AAA")],
        _snapshot(records),
        as_of_ms=START,
        filters=UniverseFilters(require_spot_and_perp=False),
        venue="okx",
    )
    assert relaxed.decisions[0].reason == INCLUDED
    assert relaxed.symbols == ("AAA",)


def test_missing_perp_is_excluded_even_when_spot_is_optional() -> None:
    records = [_record("AAA", "spot")]
    reader = _Reader({"AAA": _bars(100_000_000)})

    selection = select_universe(
        reader,  # type: ignore[arg-type]
        [_spec("AAA")],
        _snapshot(records),
        as_of_ms=START,
        filters=UniverseFilters(require_spot_and_perp=False),
        venue="okx",
    )

    assert selection.decisions[0].reason == NO_PERP


def test_unknown_list_time_is_not_assumed() -> None:
    records = [*_both("AAA", listed_ts=None)]
    reader = _Reader({"AAA": _bars(100_000_000)})

    selection = select_universe(
        reader,  # type: ignore[arg-type]
        [_spec("AAA")],
        _snapshot(records),
        as_of_ms=START,
        filters=UniverseFilters(),
        venue="okx",
    )

    decision = selection.decisions[0]
    assert decision.reason == LISTED_UNKNOWN
    assert decision.listed_days is None


def test_snapshot_round_trip_closes_the_previous_validity(tmp_path: Path) -> None:
    first = snapshot_from_instruments(
        [_instrument("BTC", Market.PERP, LISTED_OLD)],
        venue="okx",
        captured_ms=START,
    )
    first_path = write_snapshot(tmp_path, first)

    second = snapshot_from_instruments(
        [_instrument("BTC", Market.PERP, LISTED_OLD)],
        venue="okx",
        captured_ms=START + 1_000,
    )
    second_path = write_snapshot(tmp_path, second)

    old = load_snapshot(first_path)
    latest = load_latest_snapshot(tmp_path, "okx")
    assert old.valid_to == START + 1_000
    assert latest is not None
    assert latest.captured_ms == START + 1_000
    assert latest.valid_to is None
    assert second_path != first_path
    payload = json.loads(second_path.read_text(encoding="utf-8"))
    assert payload["version"] == 1
    assert payload["instruments"][0]["inst_id"] == "BTC-USDT-SWAP"
    assert payload["instruments"][0]["contract_value"] == 1.0


def test_snapshot_rejects_an_unknown_version(tmp_path: Path) -> None:
    path = tmp_path / "bad.json"
    path.write_text(
        '{"version": 99, "venue": "okx", "captured_ms": 1, '
        '"valid_from": 1, "valid_to": null, "instruments": []}',
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="version 99"):
        load_snapshot(path)


def test_snapshot_writer_rejects_a_capture_that_is_not_newer(tmp_path: Path) -> None:
    latest = snapshot_from_instruments(
        [_instrument("BTC", Market.PERP, LISTED_OLD)],
        venue="okx",
        captured_ms=START + 2_000,
    )
    write_snapshot(tmp_path, latest)

    older = snapshot_from_instruments(
        [_instrument("BTC", Market.PERP, LISTED_OLD)],
        venue="okx",
        captured_ms=START + 1_000,
    )
    with pytest.raises(ValueError, match="after the latest"):
        write_snapshot(tmp_path, older)


def test_selection_report_is_json_serializable_and_names_every_symbol() -> None:
    records = [
        *_both("AAA"),
        *_both("BBB", listed_ts=START - 10 * DAY_MS),
        *_both("CCC"),
    ]
    reader = _Reader(
        {
            "AAA": _bars(30_000_000),
            "BBB": _bars(30_000_000),
            "CCC": _bars(10_000_000),
        }
    )
    selection = select_universe(
        reader,  # type: ignore[arg-type]
        [_spec("AAA"), _spec("BBB"), _spec("CCC")],
        _snapshot(records),
        as_of_ms=START,
        filters=UniverseFilters(),
        venue="okx",
    )

    payload = selection.as_dict()
    text = json.dumps(payload, allow_nan=False)
    assert payload["enabled"] is True
    assert payload["included"] == ["AAA"]
    assert payload["declared"] == 3
    assert payload["declared_symbols"] == ["AAA", "BBB", "CCC"]
    assert payload["reason_counts"] == {INCLUDED: 1, LISTED_SHORT: 1, ADV_LOW: 1}
    assert [row["symbol"] for row in payload["excluded"]] == ["BBB", "CCC"]
    assert payload["snapshot"]["captured_ms"] == START
    assert "adv_window" in payload
    assert '"AAA"' in text


def test_disabled_universe_report_keeps_the_same_schema() -> None:
    specs = [_spec("AAA"), _spec("BBB")]
    payload = build_universe_report(
        None,
        declared=specs,
        included=["AAA"],
        requested=["AAA", "BBB"],
        excluded=["BBB"],
    )

    assert payload["enabled"] is False
    assert payload["declared"] == 2
    assert payload["declared_symbols"] == ["AAA", "BBB"]
    assert payload["included_count"] == 1
    assert payload["included"] == ["AAA"]
    assert payload["requested_symbols"] == ["AAA", "BBB"]
    assert payload["excluded_symbols"] == ["BBB"]
    assert "declared_symbols" in payload
    json.dumps(payload, allow_nan=False)


def test_listing_rule_is_evaluated_per_window() -> None:
    # APT and OP are too young on 2023-01-01 but old enough on 2024-01-01.
    records = [
        *_both("APT", listed_ts=1_666_142_328_522),
        *_both("OP", listed_ts=1_654_055_717_137),
        *_both("BTC"),
        *_both("ETH"),
    ]
    reader = _Reader(
        {
            symbol: _bars(30_000_000, days=800)
            for symbol in ("APT", "OP", "BTC", "ETH")
        }
    )
    specs = [_spec(symbol) for symbol in ("APT", "OP", "BTC", "ETH")]
    snapshot = _snapshot(records)

    first = select_universe(
        reader,  # type: ignore[arg-type]
        specs,
        snapshot,
        as_of_ms=START,
        filters=UniverseFilters(),
        venue="okx",
    )
    second = select_universe(
        reader,  # type: ignore[arg-type]
        specs,
        snapshot,
        as_of_ms=START + 365 * DAY_MS,
        filters=UniverseFilters(),
        venue="okx",
    )

    assert first.symbols == ("BTC", "ETH")
    assert second.symbols == ("APT", "OP", "BTC", "ETH")
    apt = next(d for d in second.decisions if d.symbol == "APT")
    op = next(d for d in second.decisions if d.symbol == "OP")
    assert apt.reason == INCLUDED
    assert apt.listed_days is not None and apt.listed_days > 365
    assert op.reason == INCLUDED
    assert op.listed_days is not None and op.listed_days > 365


def test_enabled_universe_report_records_manual_overrides() -> None:
    reader = _Reader({"AAA": _bars(30_000_000)})
    selection = select_universe(
        reader,  # type: ignore[arg-type]
        [_spec("AAA")],
        _snapshot(_both("AAA")),
        as_of_ms=START,
        filters=UniverseFilters(),
        venue="okx",
    )
    payload = build_universe_report(
        selection,
        declared=[_spec("AAA")],
        included=["AAA"],
        requested=["AAA"],
    )

    assert payload["enabled"] is True
    assert payload["declared"] == 1
    assert payload["declared_symbols"] == ["AAA"]
    assert payload["requested_symbols"] == ["AAA"]
    assert payload["excluded_symbols"] == []

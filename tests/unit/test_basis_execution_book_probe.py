from __future__ import annotations

import importlib.util
import io
import json
import sys
import tarfile
from pathlib import Path

import pandas as pd
import pytest


def _load_probe():
    path = Path(__file__).parents[2] / "tools" / "basis_execution_book_probe.py"
    spec = importlib.util.spec_from_file_location("basis_execution_book_probe", path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def _line(payload: dict) -> bytes:
    return json.dumps(payload, separators=(",", ":")).encode()


def _snapshot(ts: int, bids: list, asks: list) -> bytes:
    return _line(
        {
            "instId": "BTC-USDT",
            "action": "snapshot",
            "ts": str(ts),
            "bids": [[str(price), str(size), 1] for price, size in bids],
            "asks": [[str(price), str(size), 1] for price, size in asks],
        }
    )


def _update(ts: int, bids: list | None = None, asks: list | None = None) -> bytes:
    payload = {"instId": "BTC-USDT", "action": "update", "ts": str(ts)}
    if bids is not None:
        payload["bids"] = [[str(price), str(size), 1] for price, size in bids]
    if asks is not None:
        payload["asks"] = [[str(price), str(size), 1] for price, size in asks]
    return _line(payload)


def _tar_gz(lines: list[bytes]) -> bytes:
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w:gz") as tar:
        data = b"\n".join(lines) + b"\n"
        info = tarfile.TarInfo("BTC-USDT.data")
        info.size = len(data)
        tar.addfile(info, io.BytesIO(data))
    return buffer.getvalue()


def _book(ts: int, bids: dict, asks: dict) -> object:
    probe = _load_probe()
    return probe.BookAtTime(
        book=probe.Book(bids, asks),
        snapshot_ts=ts,
        last_ts=ts,
        updates=0,
        stale=False,
        after_target=False,
    )


def test_book_applies_snapshot_and_updates() -> None:
    probe = _load_probe()
    lines = [
        _snapshot(0, bids=[(99, 1), (98, 1)], asks=[(101, 1), (102, 1)]),
        _update(10, bids=[(99, 0)], asks=[(100.5, 2)]),
    ]

    result = probe.book_at(lines, 10)

    assert result.book.bids == {98.0: 1.0}
    assert result.book.asks == {101.0: 1.0, 102.0: 1.0, 100.5: 2.0}
    assert result.snapshot_ts == 0
    assert result.last_ts == 10
    assert result.updates == 1


def test_book_at_skips_updates_outside_the_replay_window() -> None:
    probe = _load_probe()
    early_invalid = b'{"action":"update","ts":"30000","bids": INVALID}'
    lines = [
        _snapshot(0, bids=[(99, 1)], asks=[(101, 1)]),
        early_invalid,
        _snapshot(900_000, bids=[(99.5, 1)], asks=[(100.5, 1)]),
        _update(900_500, bids=[(99.4, 1)]),
    ]

    result = probe.book_at(lines, 1_000_000)

    assert result.snapshot_ts == 900_000
    assert result.updates == 1
    assert result.book.bids == {99.5: 1.0, 99.4: 1.0}


def test_book_at_uses_the_latest_snapshot_inside_the_window() -> None:
    probe = _load_probe()
    lines = [
        _snapshot(0, bids=[(50, 1)], asks=[(51, 1)]),
        _snapshot(60_000, bids=[(99, 1)], asks=[(101, 1)]),
    ]

    result = probe.book_at(lines, 61_000)

    assert result.snapshot_ts == 60_000
    assert result.updates == 0
    assert result.book.bids == {99.0: 1.0}


def test_book_at_falls_back_to_the_last_snapshot_when_there_is_a_gap() -> None:
    probe = _load_probe()
    lines = [
        _snapshot(0, bids=[(99, 1)], asks=[(101, 1)]),
        _snapshot(1_800_000, bids=[(100, 1)], asks=[(102, 1)]),
    ]

    result = probe.book_at(lines, 1_200_000)

    assert result.snapshot_ts == 0
    assert result.updates == 0
    assert result.stale is True
    assert result.book.bids == {99.0: 1.0}


def test_book_at_uses_an_after_target_snapshot_when_no_earlier_one_exists() -> None:
    probe = _load_probe()
    lines = [_snapshot(10_000, bids=[(99, 1)], asks=[(101, 1)])]

    result = probe.book_at(lines, 0)

    assert result.snapshot_ts == 10_000
    assert result.after_target is True
    assert result.stale is True


def test_book_at_replays_fifteen_minutes_of_updates() -> None:
    probe = _load_probe()
    lines = [
        _snapshot(0, bids=[(99, 1)], asks=[(101, 1)]),
        _update(899_999, bids=[(99.7, 1)]),
    ]

    result = probe.book_at(lines, 900_000)

    assert result.snapshot_ts == 0
    assert result.updates == 1
    assert result.stale is False
    assert result.book.bids == {99.0: 1.0, 99.7: 1.0}


def test_book_at_accepts_a_snapshot_just_after_target() -> None:
    probe = _load_probe()
    lines = [_snapshot(4, bids=[(99, 1)], asks=[(101, 1)])]

    result = probe.book_at(lines, 0)
    metrics = probe.leg_metrics(result, 0, "buy", (2000.0,))

    assert result.after_target is True
    assert result.stale is False
    assert metrics["after_target_ms"] == 4
    assert metrics["quality"] == "ok"
    assert metrics["usable"] is True


def test_book_at_rejects_an_archive_without_snapshots() -> None:
    probe = _load_probe()

    with pytest.raises(probe.BookError):
        probe.book_at([], 0)


def test_iter_tar_lines_reads_the_first_member() -> None:
    probe = _load_probe()
    lines = [
        _snapshot(0, bids=[(99, 1)], asks=[(101, 1)]),
        _update(10, bids=[(99.5, 1)]),
    ]

    parsed = list(probe.iter_tar_lines(io.BytesIO(_tar_gz(lines))))

    assert parsed == lines


def test_book_at_can_read_a_tar_gz_stream() -> None:
    probe = _load_probe()
    lines = [
        _snapshot(0, bids=[(99, 1)], asks=[(101, 1)]),
        _update(10, bids=[(99.5, 1)]),
    ]

    result = probe.book_at(
        probe.iter_tar_lines(io.BytesIO(_tar_gz(lines))), 10
    )

    assert result.book.bids == {99.0: 1.0, 99.5: 1.0}


def test_leg_metrics_measure_spread_depth_and_book_walk() -> None:
    probe = _load_probe()
    snapshot = _book(
        0,
        bids={99.9: 10.0, 99.8: 10.0},
        asks={100.1: 10.0, 100.2: 10.0},
    )

    metrics = probe.leg_metrics(snapshot, 1000, "buy", (500.0, 1500.0, 5000.0))

    assert metrics["mid"] == pytest.approx(100.0)
    assert metrics["spread_bp"] == pytest.approx(20.0)
    assert metrics["depth"]["5"]["entry_usd"] == pytest.approx(0.0)
    assert metrics["depth"]["5"]["entry_has_depth"] is False
    assert metrics["depth"]["5"]["bid_has_depth"] is False
    assert metrics["depth"]["10"]["entry_usd"] == pytest.approx(1001.0)
    assert metrics["walk"]["500"]["buy"]["slippage_bp"] == pytest.approx(10.0)
    assert metrics["walk"]["500"]["sell"]["slippage_bp"] == pytest.approx(10.0)
    assert metrics["round_trip_bp"]["500"] == pytest.approx(20.0)
    assert metrics["walk"]["1500"]["buy"]["complete"] is True
    assert metrics["walk"]["5000"]["buy"]["complete"] is False
    assert metrics["walk"]["5000"]["buy"]["filled_usd"] == pytest.approx(2003.0)
    assert metrics["round_trip_bp"]["5000"] is None
    assert metrics["usable"] is True


def test_leg_metrics_flags_a_crossed_book() -> None:
    probe = _load_probe()
    snapshot = _book(0, bids={101.0: 1.0}, asks={100.0: 1.0})

    metrics = probe.leg_metrics(snapshot, 1000, "buy", (2000.0,))

    assert metrics["spread_bp"] < 0
    assert metrics["quality"] == "crossed"
    assert metrics["usable"] is False


def test_depth_has_depth_is_false_below_the_best_quote() -> None:
    probe = _load_probe()
    snapshot = _book(0, bids={99.9: 1.0}, asks={100.1: 1.0})

    metrics = probe.leg_metrics(snapshot, 1000, "buy", (2000.0,))

    assert metrics["depth"]["5"]["ask_has_depth"] is False
    assert metrics["depth"]["5"]["bid_has_depth"] is False
    assert metrics["depth"]["25"]["ask_has_depth"] is True
    assert metrics["depth"]["25"]["bid_has_depth"] is True


def test_leg_metrics_applies_a_contract_size_multiplier() -> None:
    probe = _load_probe()
    snapshot = _book(0, bids={99.9: 1.0}, asks={100.1: 1.0})

    raw = probe.leg_metrics(snapshot, 1000, "buy", (2000.0,))
    scaled = probe.leg_metrics(
        snapshot, 1000, "buy", (2000.0,), size_multiplier=1000.0
    )

    assert raw["depth"]["10"]["entry_usd"] == pytest.approx(100.1)
    assert scaled["depth"]["10"]["entry_usd"] == pytest.approx(100_100.0)
    assert raw["walk"]["2000"]["buy"]["complete"] is False
    assert scaled["walk"]["2000"]["buy"]["complete"] is True
    assert scaled["size_multiplier"] == pytest.approx(1000.0)


def test_entry_sides_follow_the_basis_direction() -> None:
    probe = _load_probe()

    assert probe.entry_sides("short_basis") == {"spot": "buy", "perp": "sell"}
    assert probe.entry_sides("long_basis") == {"spot": "sell", "perp": "buy"}
    with pytest.raises(ValueError):
        probe.entry_sides("flat")


def test_archive_query_url_uses_the_spot_id_and_the_swap_family() -> None:
    probe = _load_probe()

    spot = probe.archive_query_url("SOL", "2023-01-03", "SPOT")
    swap = probe.archive_query_url("SOL", "2023-01-03", "SWAP")
    spot_query = probe.urllib.parse.parse_qs(probe.urllib.parse.urlparse(spot).query)
    swap_query = probe.urllib.parse.parse_qs(probe.urllib.parse.urlparse(swap).query)

    assert spot_query["instIdList"] == ["SOL-USDT"]
    assert swap_query["instFamilyList"] == ["SOL-USDT"]
    assert spot_query["module"] == ["4"]
    assert spot_query["begin"] == ["1672704000000"]
    assert spot_query["end"] == ["1672790399999"]


def test_parse_archive_reads_nested_group_details() -> None:
    probe = _load_probe()
    payload = {
        "code": "0",
        "data": [
            {
                "details": [
                    {
                        "groupDetails": [
                            {
                                "filename": "SOL-USDT-L2orderbook-400lv-2023-01-03.tar.gz",
                                "sizeMB": "52.21",
                                "url": "https://static.okx.com/cdn/okx/match/orderbook/L2/400lv/daily/20230103/SOL-USDT-L2orderbook-400lv-2023-01-03.tar.gz",
                            }
                        ]
                    }
                ]
            }
        ],
    }

    archive = probe.parse_archive(payload, "SOL", "2023-01-03", "SPOT")

    assert archive.filename.endswith("2023-01-03.tar.gz")
    assert archive.size_mb == pytest.approx(52.21)
    assert archive.inst_type == "SPOT"


def test_parse_archive_rejects_missing_data_and_foreign_hosts() -> None:
    probe = _load_probe()
    empty = {"code": "0", "data": []}
    foreign = {
        "code": "0",
        "data": [
            {
                "details": [
                    {
                        "groupDetails": [
                            {
                                "filename": "SOL-USDT-L2orderbook-400lv-2023-01-03.tar.gz",
                                "sizeMB": "1",
                                "url": "https://evil.example/book.tar.gz",
                            }
                        ]
                    }
                ]
            }
        ],
    }

    with pytest.raises(probe.ArchiveError):
        probe.parse_archive(empty, "SOL", "2023-01-03", "SPOT")
    with pytest.raises(probe.ArchiveError):
        probe.parse_archive(foreign, "SOL", "2023-01-03", "SPOT")


def test_build_event_row_joins_legs_depth_and_model() -> None:
    probe = _load_probe()
    timestamp = pd.Timestamp("2024-01-01 12:00:00", tz="UTC")
    target_ms = int(timestamp.value // 1_000_000)
    spot = probe.BookAtTime(
        book=probe.Book({99.9: 20.0, 99.7: 1.0}, {100.1: 20.0, 100.3: 1.0}),
        snapshot_ts=target_ms - 1000,
        last_ts=target_ms - 100,
        updates=10,
        stale=False,
        after_target=False,
    )
    perp = probe.BookAtTime(
        book=probe.Book({100.9: 20.0, 100.7: 1.0}, {101.1: 20.0, 101.3: 1.0}),
        snapshot_ts=target_ms - 1000,
        last_ts=target_ms - 100,
        updates=10,
        stale=False,
        after_target=False,
    )
    bars = {
        ("spot", "BTC"): pd.DataFrame({"ts": [timestamp], "open": [100.0]}),
        ("perp", "BTC"): pd.DataFrame({"ts": [timestamp], "open": [101.0]}),
    }
    spot_archive = probe.Archive(
        symbol="BTC",
        day="2024-01-01",
        inst_type="SPOT",
        filename="BTC-USDT-L2orderbook-400lv-2024-01-01.tar.gz",
        size_mb=10.0,
        url="https://static.okx.com/book.tar.gz",
    )
    perp_archive = probe.Archive(
        symbol="BTC",
        day="2024-01-01",
        inst_type="SWAP",
        filename="BTC-USDT-SWAP-L2orderbook-400lv-2024-01-01.tar.gz",
        size_mb=20.0,
        url="https://static.okx.com/book-swap.tar.gz",
    )
    event = {
        "symbol": "BTC",
        "entry": str(timestamp),
        "exit": "2024-01-01 20:00:00+00:00",
        "entry_basis_bp": 60.0,
        "gross_bp": 50.0,
        "direction": "short_basis",
    }

    row = probe.build_event_row(
        event,
        spot,
        perp,
        spot_archive,
        perp_archive,
        notionals=(2000.0,),
        fees_bp=30.0,
        bars=bars,
        model_slippage={"2000": 4.0},
    )

    assert row["usable"] is True
    assert row["quality"] == "ok"
    assert row["spread_total_bp"] == pytest.approx(39.802, abs=0.01)
    assert row["entry_total_bp"]["2000"] == pytest.approx(19.9, abs=0.01)
    assert row["entry_depth_usd"]["10"] == pytest.approx(2002.0)
    assert row["entry_depth_has_depth"]["10"] is True
    assert row["model_slippage_total_bp"]["2000"] == pytest.approx(4.0)
    assert row["book_minus_model_bp"]["2000"] == pytest.approx(
        row["round_trip_proxy_bp"]["2000"] - 4.0
    )
    assert row["net_round_trip_proxy_bp"]["2000"] == pytest.approx(
        50.0 - 30.0 - row["round_trip_proxy_bp"]["2000"]
    )
    assert row["mid_vs_open_bp"] == {"spot": 0.0, "perp": 0.0}


def test_build_event_row_propagates_the_perp_size_multiplier() -> None:
    probe = _load_probe()
    timestamp = pd.Timestamp("2024-01-01 12:00:00", tz="UTC")
    target_ms = int(timestamp.value // 1_000_000)
    spot = probe.BookAtTime(
        book=probe.Book({99.9: 20.0}, {100.1: 20.0}),
        snapshot_ts=target_ms - 1000,
        last_ts=target_ms - 100,
        updates=10,
        stale=False,
        after_target=False,
    )
    perp = probe.BookAtTime(
        book=probe.Book({100.9: 20.0}, {101.1: 20.0}),
        snapshot_ts=target_ms - 1000,
        last_ts=target_ms - 100,
        updates=10,
        stale=False,
        after_target=False,
    )
    bars = {
        ("spot", "BTC"): pd.DataFrame({"ts": [timestamp], "open": [100.0]}),
        ("perp", "BTC"): pd.DataFrame({"ts": [timestamp], "open": [101.0]}),
    }
    event = {
        "symbol": "BTC",
        "entry": str(timestamp),
        "exit": str(timestamp),
        "entry_basis_bp": 60.0,
        "gross_bp": 50.0,
        "direction": "short_basis",
    }
    args = (
        event,
        spot,
        perp,
        probe.Archive("BTC", "2024-01-01", "SPOT", "spot.tar.gz", 10.0, "u"),
        probe.Archive("BTC", "2024-01-01", "SWAP", "perp.tar.gz", 20.0, "u"),
    )

    base = probe.build_event_row(
        *args, notionals=(2000.0,), fees_bp=30.0, bars=bars
    )
    scaled = probe.build_event_row(
        *args,
        notionals=(2000.0,),
        fees_bp=30.0,
        bars=bars,
        perp_size_multiplier=10.0,
    )

    assert scaled["perp"]["size_multiplier"] == pytest.approx(10.0)
    assert scaled["perp"]["depth"]["10"]["entry_usd"] == pytest.approx(
        10.0 * base["perp"]["depth"]["10"]["entry_usd"]
    )
    assert scaled["spot"]["size_multiplier"] == pytest.approx(1.0)


def test_summary_counts_invalid_rows_and_quality() -> None:
    probe = _load_probe()
    timestamp = pd.Timestamp("2024-01-01 12:00:00", tz="UTC")
    target_ms = int(timestamp.value // 1_000_000)
    snapshot = probe.BookAtTime(
        book=probe.Book({99.9: 10.0}, {100.1: 10.0}),
        snapshot_ts=target_ms - 1000,
        last_ts=target_ms - 100,
        updates=10,
        stale=False,
        after_target=False,
    )
    row = probe.build_event_row(
        {
            "symbol": "BTC",
            "entry": str(timestamp),
            "exit": str(timestamp),
            "entry_basis_bp": 60.0,
            "gross_bp": 50.0,
            "direction": "short_basis",
        },
        snapshot,
        snapshot,
        probe.Archive("BTC", "2024-01-01", "SPOT", "a", 1.0, "https://static.okx.com/a"),
        probe.Archive("BTC", "2024-01-01", "SWAP", "b", 1.0, "https://static.okx.com/b"),
        notionals=(2000.0,),
        fees_bp=30.0,
        bars={},
    )
    error = {
        "symbol": "ETH",
        "entry": str(timestamp),
        "error": "timeout",
        "usable": False,
        "side": None,
    }

    summary = probe.summarize([row, error], (2000.0,))

    assert summary["all"]["events"] == 2
    assert summary["all"]["usable"] == 1
    assert summary["all"]["quality"]["invalid"] == 1
    assert summary["all"]["entry_total_bp"]["2000"]["n"] == 1
    assert summary["all"]["depth"]["10"]["entry_bottleneck_usd"]["median"] == pytest.approx(
        999.0
    )


def test_complete_round_trip_share_keeps_incomplete_rows_in_the_denominator() -> None:
    probe = _load_probe()
    rows = [
        {"round_trip_proxy_bp": {"2000": 1.0, "25000": None}},
        {"round_trip_proxy_bp": {"2000": 2.0, "25000": 3.0}},
    ]

    assert probe.complete_round_trip_share(rows, "2000") == pytest.approx(1.0)
    assert probe.complete_round_trip_share(rows, "25000") == pytest.approx(0.5)
    assert probe.complete_round_trip_share([], "2000") is None


def test_summary_round_trip_complete_share_keeps_partial_rows() -> None:
    probe = _load_probe()
    timestamp = pd.Timestamp("2024-01-01 12:00:00", tz="UTC")
    target_ms = int(timestamp.value // 1_000_000)

    def row(size: float) -> dict:
        snapshot = probe.BookAtTime(
            book=probe.Book({99.9: size}, {100.1: size}),
            snapshot_ts=target_ms - 1000,
            last_ts=target_ms - 100,
            updates=10,
            stale=False,
            after_target=False,
        )
        return probe.build_event_row(
            {
                "symbol": "BTC",
                "entry": str(timestamp),
                "exit": str(timestamp),
                "entry_basis_bp": 60.0,
                "gross_bp": 50.0,
                "direction": "short_basis",
            },
            snapshot,
            snapshot,
            probe.Archive("BTC", "2024-01-01", "SPOT", "a", 1.0, "u"),
            probe.Archive("BTC", "2024-01-01", "SWAP", "b", 1.0, "u"),
            notionals=(100_000.0,),
            fees_bp=30.0,
            bars={},
        )

    deep = row(1_000_000.0)
    summary = probe.summarize([deep, row(10.0)], (100_000.0,))

    assert summary["all"]["round_trip_complete_share"]["100000"] == pytest.approx(
        0.5
    )
    assert summary["all"]["entry_total_complete_bp"]["100000"]["n"] == 1
    assert summary["all"]["entry_total_complete_bp"]["100000"][
        "median"
    ] == pytest.approx(deep["entry_total_bp"]["100000"])


def test_load_contract_values_reads_the_latest_instrument_snapshot(
    tmp_path: Path,
) -> None:
    probe = _load_probe()
    older = tmp_path / "okx_instruments_1.json"
    newer = tmp_path / "okx_instruments_2.json"
    older.write_text(
        json.dumps({"captured_ms": 1, "instruments": []}), encoding="utf-8"
    )
    newer.write_text(
        json.dumps(
            {
                "captured_ms": 2,
                "instruments": [
                    {
                        "market": "perp",
                        "symbol": "TRX",
                        "inst_id": "TRX-USDT-SWAP",
                        "contract_value": 1000.0,
                    },
                    {
                        "market": "perp",
                        "symbol": "SOL",
                        "inst_id": "SOL-USDT-SWAP",
                        "contract_value": 1.0,
                    },
                    {
                        "market": "spot",
                        "symbol": "TRX",
                        "inst_id": "TRX-USDT",
                        "contract_value": 1000.0,
                    },
                ],
            }
        ),
        encoding="utf-8",
    )

    values, path = probe.load_contract_values(tmp_path)

    assert path == newer
    assert values == {"TRX": 1000.0, "SOL": 1.0}


def test_load_model_slippage_joins_by_event_millisecond(tmp_path: Path) -> None:
    probe = _load_probe()
    path = tmp_path / "exec.json"
    path.write_text(
        json.dumps(
            {
                "mode": "paper",
                "live_enabled": False,
                "events_detail": [
                    {
                        "symbol": "BTC",
                        "entry": "2024-01-01 12:00:00+00:00",
                        "model": {"2000": {"slip_total_bp": 4.5}},
                    }
                ],
            }
        ),
        encoding="utf-8",
    )

    model = probe.load_model_slippage(path, (2000.0,))
    key = ("BTC", int(pd.Timestamp("2024-01-01 12:00:00", tz="UTC").value // 1_000_000))

    assert model[key]["2000"] == pytest.approx(4.5)

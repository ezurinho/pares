from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import pandas as pd
import pytest

from pares.carry import (
    CarryError,
    CarryPaths,
    activation_series,
    append_marks,
    build_daily_marks,
    collect,
    git_state,
    read_marks,
    status_payload,
    write_activation,
)
from pares.lake.reader import LakeReader

DAY_MS = 86_400_000
HOUR_MS = 3_600_000


def _ms(value: str) -> int:
    return int(pd.Timestamp(value).timestamp() * 1000)


def _bars(root: Path, market: str, symbol: str, *, mark_ts: int, price: float) -> None:
    path = root / "okx" / market / symbol / "1h.parquet"
    path.parent.mkdir(parents=True, exist_ok=True)
    bar_open = (mark_ts // HOUR_MS) * HOUR_MS - HOUR_MS
    pd.DataFrame(
        {"open_ts": [bar_open], "close": [price]}
    ).to_parquet(path, index=False)


def _funding(
    root: Path, symbol: str, *, mark_ts: int, interval_h: int, days: int = 30
) -> None:
    path = root / "okx" / "perp" / symbol / "funding.parquet"
    path.parent.mkdir(parents=True, exist_ok=True)
    step = interval_h * HOUR_MS
    start = mark_ts - days * DAY_MS + step
    stamps = list(range(start, mark_ts + 1, step))
    pd.DataFrame(
        {"funding_ts": stamps, "rate": [0.0001] * len(stamps)}
    ).to_parquet(path, index=False)


def _paths(tmp_path: Path) -> CarryPaths:
    root = tmp_path
    prereg = root / "docs" / "preregistration-basis-carry.md"
    prereg.parent.mkdir(parents=True, exist_ok=True)
    prereg.write_text("# carry test\n", encoding="utf-8")
    config = root / "config"
    config.mkdir(parents=True, exist_ok=True)
    for name in ("settings.yaml", "universe.yaml", "costs.yaml", "strategy.yaml"):
        (config / name).write_text(f"# {name}\n", encoding="utf-8")
    return CarryPaths(
        root=root,
        lake_dir=root / "lake",
        data_dir=root / "carry",
        evidence_dir=root / "evidence",
        prereg_path=prereg,
    )


def test_daily_mark_has_prices_funding_and_full_coverage(tmp_path: Path) -> None:
    mark = _ms("2026-09-01T00:00:00Z")
    _bars(tmp_path, "spot", "BTC", mark_ts=mark, price=100.0)
    _bars(tmp_path, "perp", "BTC", mark_ts=mark, price=101.0)
    _funding(tmp_path, "BTC", mark_ts=mark, interval_h=8)

    marks = build_daily_marks(
        LakeReader(tmp_path), ["BTC"], mark_ts=mark, phase="preflight", run_id="run-test"
    )

    assert len(marks) == 1
    mark = marks[0]
    assert mark["coverage_ok"] is True
    assert mark["event"] == "mark"
    assert mark["funding_expected"] == 3
    assert mark["funding_actual"] == 3
    assert mark["coverage_30d"] == 1.0
    assert mark["basis_bp"] == pytest.approx(100.0)


def test_missing_price_is_a_coverage_gap_not_interpolated(tmp_path: Path) -> None:
    mark = _ms("2026-09-01T00:00:00Z")
    _bars(tmp_path, "spot", "BTC", mark_ts=mark, price=100.0)
    _funding(tmp_path, "BTC", mark_ts=mark, interval_h=4)

    mark_row = build_daily_marks(
        LakeReader(tmp_path), ["BTC"], mark_ts=mark, phase="preflight", run_id="run-test"
    )[0]

    assert mark_row["coverage_ok"] is False
    assert mark_row["event"] == "coverage_gap"
    assert mark_row["perp_close"] is None
    assert mark_row["basis_bp"] is None
    assert mark_row["funding_expected"] == 6


def test_preflight_collect_is_idempotent_and_does_not_activate(tmp_path: Path) -> None:
    paths = _paths(tmp_path)
    mark = _ms("2026-09-01T00:00:00Z")
    _bars(paths.lake_dir, "spot", "BTC", mark_ts=mark, price=100.0)
    _bars(paths.lake_dir, "perp", "BTC", mark_ts=mark, price=101.0)
    _funding(paths.lake_dir, "BTC", mark_ts=mark, interval_h=8)

    first = collect(
        paths, ["BTC"], as_of_ms=mark, phase="preflight", run_id="run-test"
    )
    second = collect(
        paths, ["BTC"], as_of_ms=mark, phase="preflight", run_id="run-test"
    )

    assert first["added"] == 1 and second["added"] == 0
    assert second["total"] == 1
    assert len(read_marks(first["path"])) == 1
    saved = read_marks(first["path"])[0]
    assert saved["config_sha256"]
    assert saved["data_sha256"]
    assert saved["run_id"] == "run-test"
    assert not paths.activation_path.exists()
    assert first["run_manifest"] and Path(first["run_manifest"]).is_file()
    registry = [
        json.loads(line)
        for line in (paths.evidence_dir / "runs.jsonl").read_text(encoding="utf-8").splitlines()
    ]
    assert registry[0]["pre_registered"] is False
    assert status_payload(paths)["state"] == "preregistered"


def test_cohort_collect_requires_activation(tmp_path: Path) -> None:
    paths = _paths(tmp_path)
    mark = _ms("2026-09-01T00:00:00Z")

    with pytest.raises(CarryError, match="without an activation"):
        collect(paths, ["BTC"], as_of_ms=mark, phase="cohort")


def test_activation_requires_monday_and_writes_required_fields(tmp_path: Path) -> None:
    paths = _paths(tmp_path)
    mark = _ms("2026-09-01T00:00:00Z")
    _bars(paths.lake_dir, "spot", "BTC", mark_ts=mark, price=100.0)
    _bars(paths.lake_dir, "perp", "BTC", mark_ts=mark, price=101.0)
    _funding(paths.lake_dir, "BTC", mark_ts=mark, interval_h=8)
    reader = LakeReader(paths.lake_dir)
    with pytest.raises(CarryError, match="Monday"):
        write_activation(
            paths,
            first_data_ts=_ms("2026-09-01T00:00:00Z"),
            commit="abc123",
            reader=reader,
            symbols=["BTC"],
            now_ms=mark,
        )

    first_monday = _ms("2026-09-07T00:00:00Z")
    payload = write_activation(
        paths,
        first_data_ts=first_monday,
        commit="abc123",
        reader=reader,
        symbols=["BTC"],
        now_ms=mark,
    )
    assert paths.activation_path.is_file()
    saved = json.loads(paths.activation_path.read_text(encoding="utf-8"))
    assert saved["active"] is True
    assert saved["state"] == "active"
    assert saved["preregistration_sha256"] == payload["preregistration_sha256"]
    assert saved["observations_before_activation"] == 0
    assert saved["series"][0]["eligible"] is True
    assert saved["config_sha256"]
    assert saved["source_sha256"]
    assert saved["data_sha256"]
    assert "okx/spot/BTC/1h.parquet" in saved["data_files"]
    assert "okx/perp/BTC/funding.parquet" in saved["data_files"]
    assert (paths.evidence_dir / "runs.jsonl").is_file()
    assert status_payload(paths)["state"] == "active"


def test_activation_rejects_a_changed_preregistration(tmp_path: Path) -> None:
    paths = _paths(tmp_path)
    mark = _ms("2026-09-01T00:00:00Z")
    _bars(paths.lake_dir, "spot", "BTC", mark_ts=mark, price=100.0)
    _bars(paths.lake_dir, "perp", "BTC", mark_ts=mark, price=101.0)
    _funding(paths.lake_dir, "BTC", mark_ts=mark, interval_h=8)
    write_activation(
        paths,
        first_data_ts=_ms("2026-09-07T00:00:00Z"),
        commit="abc123",
        reader=LakeReader(paths.lake_dir),
        symbols=["BTC"],
        now_ms=mark,
    )
    paths.prereg_path.write_text("# changed\n", encoding="utf-8")

    with pytest.raises(CarryError, match="changed"):
        status_payload(paths)


def test_activation_cutoff_uses_the_last_closed_bar(tmp_path: Path) -> None:
    paths = _paths(tmp_path)
    cutoff = _ms("2026-09-06T14:37:00Z")
    _bars(paths.lake_dir, "spot", "BTC", mark_ts=cutoff, price=100.0)
    _bars(paths.lake_dir, "perp", "BTC", mark_ts=cutoff, price=101.0)
    _funding(paths.lake_dir, "BTC", mark_ts=cutoff, interval_h=8)

    rows = activation_series(LakeReader(paths.lake_dir), ["BTC"], cutoff_ts=cutoff)

    assert rows[0]["eligible"] is True


def test_cohort_collect_has_provenance_and_a_run_entry(tmp_path: Path) -> None:
    paths = _paths(tmp_path)
    activation_ts = _ms("2026-09-01T00:00:00Z")
    first_monday = _ms("2026-09-07T00:00:00Z")
    _bars(paths.lake_dir, "spot", "BTC", mark_ts=activation_ts, price=100.0)
    _bars(paths.lake_dir, "perp", "BTC", mark_ts=activation_ts, price=101.0)
    _funding(paths.lake_dir, "BTC", mark_ts=activation_ts, interval_h=8)
    write_activation(
        paths,
        first_data_ts=first_monday,
        commit="abc123",
        reader=LakeReader(paths.lake_dir),
        symbols=["BTC"],
        now_ms=activation_ts,
    )

    _bars(paths.lake_dir, "spot", "BTC", mark_ts=first_monday, price=100.0)
    _bars(paths.lake_dir, "perp", "BTC", mark_ts=first_monday, price=101.0)
    _funding(paths.lake_dir, "BTC", mark_ts=first_monday, interval_h=8)
    result = collect(
        paths,
        ["BTC"],
        as_of_ms=first_monday,
        phase="cohort",
        run_id="run-cohort",
        now_ms=first_monday + HOUR_MS,
    )

    saved = read_marks(result["path"])[0]
    assert saved["coverage_ok"] is True
    assert saved["commit"] == "abc123"
    assert saved["activation_id"]
    assert saved["config_sha256"]
    assert saved["data_sha256"]
    assert result["run_manifest"] and Path(result["run_manifest"]).is_file()
    registry = [
        json.loads(line)
        for line in (paths.evidence_dir / "runs.jsonl").read_text(encoding="utf-8").splitlines()
    ]
    assert any(row.get("run_id") == "run-cohort" for row in registry)


def test_collect_rejects_a_future_mark(tmp_path: Path) -> None:
    paths = _paths(tmp_path)
    now = _ms("2026-09-01T12:00:00Z")
    tomorrow = _ms("2026-09-02T00:00:00Z")

    with pytest.raises(CarryError, match="future"):
        collect(
            paths,
            ["BTC"],
            as_of_ms=tomorrow,
            phase="preflight",
            now_ms=now,
        )


def test_activation_rejects_duplicate_and_empty_series(tmp_path: Path) -> None:
    paths = _paths(tmp_path)
    mark = _ms("2026-09-01T00:00:00Z")
    first = _ms("2026-09-07T00:00:00Z")
    _bars(paths.lake_dir, "spot", "BTC", mark_ts=mark, price=100.0)
    _bars(paths.lake_dir, "perp", "BTC", mark_ts=mark, price=101.0)
    _funding(paths.lake_dir, "BTC", mark_ts=mark, interval_h=8)
    reader = LakeReader(paths.lake_dir)
    write_activation(
        paths,
        first_data_ts=first,
        commit="abc123",
        reader=reader,
        symbols=["BTC"],
        now_ms=mark,
    )

    with pytest.raises(CarryError, match="already exists"):
        write_activation(
            paths,
            first_data_ts=first,
            commit="abc123",
            reader=reader,
            symbols=["BTC"],
            now_ms=mark,
        )

    empty = _paths(tmp_path / "empty")
    with pytest.raises(CarryError, match="eligible"):
        write_activation(
            empty,
            first_data_ts=first,
            commit="abc123",
            reader=LakeReader(empty.lake_dir),
            symbols=["BTC"],
            now_ms=mark,
        )


def test_git_state_counts_untracked_files(tmp_path: Path) -> None:
    if shutil.which("git") is None:
        pytest.skip("git no está disponible")
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    (tmp_path / "tracked.txt").write_text("one\n", encoding="utf-8")
    subprocess.run(["git", "-C", str(tmp_path), "add", "tracked.txt"], check=True)
    subprocess.run(
        [
            "git",
            "-C",
            str(tmp_path),
            "-c",
            "user.name=Test",
            "-c",
            "user.email=test@example.com",
            "commit",
            "-q",
            "-m",
            "initial",
        ],
        check=True,
    )
    assert git_state(tmp_path)["dirty"] is False
    (tmp_path / "untracked.txt").write_text("two\n", encoding="utf-8")
    assert git_state(tmp_path)["dirty"] is True


def test_activation_rolls_back_if_registry_fails(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    paths = _paths(tmp_path)
    mark = _ms("2026-09-01T00:00:00Z")
    _bars(paths.lake_dir, "spot", "BTC", mark_ts=mark, price=100.0)
    _bars(paths.lake_dir, "perp", "BTC", mark_ts=mark, price=101.0)
    _funding(paths.lake_dir, "BTC", mark_ts=mark, interval_h=8)

    def boom(*args: object, **kwargs: object) -> None:
        raise RuntimeError("registry down")

    monkeypatch.setattr("pares.carry.record_run", boom)
    with pytest.raises(CarryError, match="record"):
        write_activation(
            paths,
            first_data_ts=_ms("2026-09-07T00:00:00Z"),
            commit="abc123",
            reader=LakeReader(paths.lake_dir),
            symbols=["BTC"],
            now_ms=mark,
        )
    assert not paths.activation_path.exists()


def test_activation_removes_a_registry_entry_written_before_failure(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    paths = _paths(tmp_path)
    mark = _ms("2026-09-01T00:00:00Z")
    _bars(paths.lake_dir, "spot", "BTC", mark_ts=mark, price=100.0)
    _bars(paths.lake_dir, "perp", "BTC", mark_ts=mark, price=101.0)
    _funding(paths.lake_dir, "BTC", mark_ts=mark, interval_h=8)

    def append_then_boom(meta: dict[str, object], *args: object, **kwargs: object) -> None:
        registry = paths.evidence_dir / "runs.jsonl"
        registry.parent.mkdir(parents=True, exist_ok=True)
        registry.write_text('{"run_id": "orphan"}\n', encoding="utf-8")
        raise RuntimeError("fsync failed")

    monkeypatch.setattr("pares.carry.record_run", append_then_boom)
    with pytest.raises(CarryError, match="record"):
        write_activation(
            paths,
            first_data_ts=_ms("2026-09-07T00:00:00Z"),
            commit="abc123",
            reader=LakeReader(paths.lake_dir),
            symbols=["BTC"],
            now_ms=mark,
        )
    assert not paths.activation_path.exists()
    assert not (paths.evidence_dir / "runs.jsonl").exists()


def test_partial_tail_is_repaired_and_coverage_gap_can_be_completed(
    tmp_path: Path,
) -> None:
    paths = _paths(tmp_path)
    mark = _ms("2026-09-01T00:00:00Z")
    _bars(paths.lake_dir, "spot", "BTC", mark_ts=mark, price=100.0)
    _funding(paths.lake_dir, "BTC", mark_ts=mark, interval_h=8)
    first = collect(paths, ["BTC"], as_of_ms=mark, phase="preflight", run_id="run-1")
    assert first["marks"][0]["coverage_ok"] is False

    with Path(first["path"]).open("a", encoding="utf-8") as handle:
        handle.write('{"symbol": "BTC"')

    assert status_payload(paths)["preflight_marks"] == 1

    _bars(paths.lake_dir, "perp", "BTC", mark_ts=mark, price=101.0)
    second = collect(paths, ["BTC"], as_of_ms=mark, phase="preflight", run_id="run-2")

    saved = read_marks(second["path"])
    assert second["added"] == 1
    assert len(saved) == 1
    assert saved[0]["coverage_ok"] is True
    assert saved[0]["revision"] == 2


def test_duplicate_marks_in_one_batch_keep_one_and_complete_it(tmp_path: Path) -> None:
    book = tmp_path / "marks.jsonl"
    gap = {"phase": "preflight", "ts_ms": 1, "symbol": "BTC", "coverage_ok": False}
    done = {"phase": "preflight", "ts_ms": 1, "symbol": "BTC", "coverage_ok": True}
    added, total = append_marks(book, [gap, done])
    assert (added, total) == (1, 1)
    marks = read_marks(book)
    assert len(marks) == 1
    assert marks[0]["coverage_ok"] is True


def test_activation_wraps_missing_config_as_carry_error(tmp_path: Path) -> None:
    paths = _paths(tmp_path)
    mark = _ms("2026-09-01T00:00:00Z")
    _bars(paths.lake_dir, "spot", "BTC", mark_ts=mark, price=100.0)
    _bars(paths.lake_dir, "perp", "BTC", mark_ts=mark, price=101.0)
    _funding(paths.lake_dir, "BTC", mark_ts=mark, interval_h=8)
    (paths.root / "config" / "strategy.yaml").unlink()

    with pytest.raises(CarryError, match="configuration"):
        write_activation(
            paths,
            first_data_ts=_ms("2026-09-07T00:00:00Z"),
            commit="abc123",
            reader=LakeReader(paths.lake_dir),
            symbols=["BTC"],
            now_ms=mark,
        )


def test_activation_accepts_a_clean_git_checkout(tmp_path: Path) -> None:
    if shutil.which("git") is None:
        pytest.skip("git no está disponible")
    paths = _paths(tmp_path)
    mark = _ms("2026-09-01T00:00:00Z")
    _bars(paths.lake_dir, "spot", "BTC", mark_ts=mark, price=100.0)
    _bars(paths.lake_dir, "perp", "BTC", mark_ts=mark, price=101.0)
    _funding(paths.lake_dir, "BTC", mark_ts=mark, interval_h=8)
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    subprocess.run(["git", "-C", str(tmp_path), "add", "-A"], check=True)
    subprocess.run(
        [
            "git",
            "-C",
            str(tmp_path),
            "-c",
            "user.name=Test",
            "-c",
            "user.email=test@example.com",
            "commit",
            "-q",
            "-m",
            "fixture",
        ],
        check=True,
    )
    state = git_state(tmp_path)
    assert state["dirty"] is False and state["commit"]

    write_activation(
        paths,
        first_data_ts=_ms("2026-09-07T00:00:00Z"),
        commit=str(state["commit"]),
        reader=LakeReader(paths.lake_dir),
        symbols=["BTC"],
        now_ms=mark,
    )

    assert paths.activation_path.is_file()
from __future__ import annotations

import importlib.util
import json
from pathlib import Path

import pytest


def _load_compare():
    path = Path(__file__).parents[2] / "tools" / "basis_execution_compare.py"
    spec = importlib.util.spec_from_file_location("basis_execution_compare", path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _tail(event: dict) -> dict:
    return {
        "mode": "paper",
        "live_enabled": False,
        "kind": "basis_tail_diagnostic",
        "run_id": "tail-1",
        "source_sha256": "tail-source",
        "data": {"hourly_rows": 10, "daily_rows": 2},
        "quality": {"min_coverage": 1.0, "series_checked": 2, "series_passed": 2},
        "primary": {"hourly": {"both": {"full": {"n": 1}}}},
        "band_selection": {"selected": "x"},
        "hourly_selection": {"selected": "x"},
        "sensitivity": {"daily": {"a": 1}, "hourly": {"b": 2}},
        "band_threshold_sensitivity": {"bp50": {"full": {"n": 1}}},
        "events": {"hourly_both": [event]},
    }


def _execution(event: dict) -> dict:
    return {
        "mode": "paper",
        "live_enabled": False,
        "kind": "basis_execution_diagnostic",
        "run_id": "exec-1",
        "source_sha256": "exec-source",
        "events": {"n": 1, "high": 1, "low": 0, "source": "tails.json"},
        "events_detail": [event],
        "liquidity": {"all": {"median_spot_volume_quote": 10}},
        "model": {
            "all": {
                "2000": {
                    "slippage_total_bp": {"median": 1.0},
                    "net_bp": {"median": 2.0},
                },
                "25000": {
                    "slippage_total_bp": {"median": 3.0},
                    "net_bp": {"median": 4.0},
                },
                "100000": {
                    "slippage_total_bp": {"median": 5.0},
                    "net_bp": {"median": 6.0},
                },
            }
        },
        "data_gaps": {"bars": 10},
    }


def _event() -> dict:
    return {
        "symbol": "BTC",
        "entry": "2024-01-01T00:00:00+00:00",
        "entry_basis_bp": 60.0,
        "gross_bp": 50.0,
        "direction": "short_basis",
        "model": {"2000": {"slip_total_bp": 1.0}},
        "participation": {"2000": {"bottleneck": 0.01}},
    }


def _write(path: Path, payload: dict) -> Path:
    path.write_text(json.dumps(payload), encoding="utf-8")
    return path


def _paths(tmp_path: Path):
    event = _event()
    return (
        _write(tmp_path / "tail-canonical.json", _tail(event)),
        _write(tmp_path / "tail-current.json", _tail(event)),
        _write(tmp_path / "exec-canonical.json", _execution(event)),
        _write(tmp_path / "exec-current.json", _execution(event)),
    )


def test_compare_identical_samples_is_a_reproduction(tmp_path: Path) -> None:
    compare = _load_compare()
    paths = _paths(tmp_path)

    report = compare.compare(*paths)

    assert report["sample"]["tail"]["same_event_details"] is True
    assert report["sample"]["execution"]["same_event_details"] is True
    assert report["sample"]["execution"]["event_field_diffs"] == 0
    assert report["execution"]["liquidity_equal"] is True
    assert report["execution"]["model_equal"] is True
    assert report["execution"]["equal"] is True
    assert report["tail"]["primary_equal"] is True
    assert report["decision"]["numbers_identical"] is True
    assert report["decision"]["requires_review"] is False
    assert report["decision"]["canonical_preserved"] is True
    assert report["decision"]["update_policy"].startswith("read-only")


def test_compare_marks_a_changed_primary_table_for_review(tmp_path: Path) -> None:
    compare = _load_compare()
    paths = list(_paths(tmp_path))
    current_tail = json.loads(paths[1].read_text())
    current_tail["primary"] = {"hourly": {"both": {"full": {"n": 2}}}}
    _write(paths[1], current_tail)

    report = compare.compare(*paths)

    assert report["sample"]["tail"]["same_event_details"] is True
    assert report["tail"]["primary_equal"] is False
    assert report["decision"]["numbers_identical"] is False
    assert report["decision"]["requires_review"] is True


def test_compare_detects_a_changed_field_and_a_new_event(tmp_path: Path) -> None:
    compare = _load_compare()
    paths = list(_paths(tmp_path))
    current_tail = json.loads(paths[1].read_text())
    current_tail["events"]["hourly_both"][0]["gross_bp"] = 49.0
    current_tail["events"]["hourly_both"].append(
        {"symbol": "ETH", "entry": "2024-01-02T00:00:00+00:00"}
    )
    _write(paths[1], current_tail)

    report = compare.compare(*paths)

    assert report["sample"]["tail"]["event_field_diffs"] == 1
    assert report["sample"]["tail"]["added_keys"] == [
        ["ETH", "2024-01-02T00:00:00+00:00"]
    ]
    assert report["sample"]["tail"]["same_event_details"] is False
    assert report["decision"]["numbers_identical"] is False
    assert report["decision"]["requires_review"] is True


def test_cli_writes_a_report(tmp_path: Path) -> None:
    compare = _load_compare()
    paths = _paths(tmp_path)
    out = tmp_path / "report.json"

    assert compare.main(
        [
            "--canonical-tail",
            str(paths[0]),
            "--current-tail",
            str(paths[1]),
            "--canonical-execution",
            str(paths[2]),
            "--current-execution",
            str(paths[3]),
            "--json",
            str(out),
        ]
    ) == 0

    report = json.loads(out.read_text(encoding="utf-8"))
    assert report["sample"]["tail"]["same_event_details"] is True
    assert report["execution"]["equal"] is True
    assert report["decision"]["numbers_identical"] is True
    assert str(paths[1]) in report["commands"]["tail_current"]
    assert str(paths[1]) in report["commands"]["execution_current"]


def test_compare_rejects_live_evidence(tmp_path: Path) -> None:
    compare = _load_compare()
    paths = list(_paths(tmp_path))
    current = json.loads(paths[3].read_text())
    current["live_enabled"] = True
    _write(paths[3], current)

    with pytest.raises(SystemExit, match="paper-only"):
        compare.compare(*paths)

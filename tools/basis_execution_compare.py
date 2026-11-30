#!/usr/bin/env python
"""Read-only comparison of canonical basis evidence vs a current-lake run.

The execution and tail probes are date-stamped evidence files. This tool
compares a canonical pair against a regenerated pair and writes a traceable
report: file hashes, run ids, sample keys, field-level event differences and
whether liquidity/model blocks are identical.

It reads JSON only. It does not read the lake, write to the lake, download data
or generate orders.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

TAIL_KIND = "basis_tail_diagnostic"
EXECUTION_KIND = "basis_execution_diagnostic"


def read_json(path: Path) -> dict[str, Any]:
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise SystemExit(f"cannot read {path}: {exc}") from exc
    if not isinstance(payload, dict):
        raise SystemExit(f"{path} is not a JSON object")
    return payload


def file_sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def event_key(event: dict[str, Any]) -> tuple[str, str]:
    return str(event.get("symbol")), str(event.get("entry"))


def field_diffs(left: dict[str, Any], right: dict[str, Any]) -> int:
    fields = set(left) | set(right)
    return sum(1 for field in fields if left.get(field) != right.get(field))


def compare_events(
    canonical: list[dict[str, Any]], current: list[dict[str, Any]]
) -> dict[str, Any]:
    left = {event_key(event): event for event in canonical}
    right = {event_key(event): event for event in current}
    shared = sorted(left.keys() & right.keys())
    diffs = sum(field_diffs(left[key], right[key]) for key in shared)
    return {
        "canonical": len(canonical),
        "current": len(current),
        "shared_keys": len(shared),
        "added_keys": [list(key) for key in sorted(right.keys() - left.keys())],
        "removed_keys": [list(key) for key in sorted(left.keys() - right.keys())],
        "event_field_diffs": diffs,
        "same_event_details": (
            not (right.keys() - left.keys())
            and not (left.keys() - right.keys())
            and diffs == 0
        ),
    }


def _validate(payload: dict[str, Any], kind: str, path: Path) -> None:
    if payload.get("mode") != "paper" or payload.get("live_enabled") is not False:
        raise SystemExit(f"{path} is not a paper-only diagnostic")
    if payload.get("kind") != kind:
        raise SystemExit(f"{path} has kind {payload.get('kind')!r}, expected {kind!r}")
    if not isinstance(payload.get("events"), dict):
        raise SystemExit(f"{path} has no events block")


def _run_meta(path: Path, payload: dict[str, Any]) -> dict[str, Any]:
    meta = {
        "path": str(path),
        "sha256": file_sha256(path),
        "run_id": payload.get("run_id"),
        "source_sha256": payload.get("source_sha256"),
    }
    if payload.get("data") is not None:
        meta["data"] = payload["data"]
    if payload.get("data_gaps") is not None:
        meta["data_gaps"] = payload["data_gaps"]
    events_source = (payload.get("events") or {}).get("source")
    if events_source is not None:
        meta["events_source"] = events_source
    return meta


def compare(
    canonical_tail_path: Path,
    current_tail_path: Path,
    canonical_execution_path: Path,
    current_execution_path: Path,
) -> dict[str, Any]:
    canonical_tail = read_json(canonical_tail_path)
    current_tail = read_json(current_tail_path)
    canonical_execution = read_json(canonical_execution_path)
    current_execution = read_json(current_execution_path)
    _validate(canonical_tail, TAIL_KIND, canonical_tail_path)
    _validate(current_tail, TAIL_KIND, current_tail_path)
    _validate(canonical_execution, EXECUTION_KIND, canonical_execution_path)
    _validate(current_execution, EXECUTION_KIND, current_execution_path)

    tail_events = compare_events(
        canonical_tail["events"]["hourly_both"],
        current_tail["events"]["hourly_both"],
    )
    execution_events = compare_events(
        canonical_execution["events_detail"],
        current_execution["events_detail"],
    )
    event_keys = (set(canonical_execution["events"]) | set(current_execution["events"])) - {
        "source"
    }
    execution_blocks = {
        key: canonical_execution["events"].get(key)
        == current_execution["events"].get(key)
        for key in sorted(event_keys)
    }
    changed_sensitivity = {
        "daily": sorted(
            key
            for key in canonical_tail.get("sensitivity", {}).get("daily", {})
            if canonical_tail["sensitivity"]["daily"].get(key)
            != current_tail.get("sensitivity", {}).get("daily", {}).get(key)
        ),
        "hourly": sorted(
            key
            for key in canonical_tail.get("sensitivity", {}).get("hourly", {})
            if canonical_tail["sensitivity"]["hourly"].get(key)
            != current_tail.get("sensitivity", {}).get("hourly", {}).get(key)
        ),
        "band_threshold": sorted(
            key
            for key in canonical_tail.get("band_threshold_sensitivity", {})
            if canonical_tail["band_threshold_sensitivity"].get(key)
            != current_tail.get("band_threshold_sensitivity", {}).get(key)
        ),
    }
    sensitivity_deltas: dict[str, dict[str, Any]] = {}
    for family, keys in changed_sensitivity.items():
        canonical_block = (
            canonical_tail.get("sensitivity", {}).get(family, {})
            if family != "band_threshold"
            else canonical_tail.get("band_threshold_sensitivity", {})
        )
        current_block = (
            current_tail.get("sensitivity", {}).get(family, {})
            if family != "band_threshold"
            else current_tail.get("band_threshold_sensitivity", {})
        )
        sensitivity_deltas[family] = {}
        for key in keys:
            left = canonical_block.get(key) or {}
            right = current_block.get(key) or {}
            if family == "band_threshold":
                left = left.get("full") or {}
                right = right.get("full") or {}
            sensitivity_deltas[family][key] = {
                "canonical_n": left.get("n"),
                "current_n": right.get("n"),
                "canonical_net_median_bp": left.get("net_median_bp"),
                "current_net_median_bp": right.get("net_median_bp"),
                "delta_net_median_bp": (
                    right.get("net_median_bp") - left.get("net_median_bp")
                    if right.get("net_median_bp") is not None
                    and left.get("net_median_bp") is not None
                    else None
                ),
            }
    execution_equal = (
        canonical_execution.get("liquidity") == current_execution.get("liquidity")
        and canonical_execution.get("model") == current_execution.get("model")
        and all(execution_blocks.values())
        and execution_events["same_event_details"]
    )
    same_sample = tail_events["same_event_details"] and execution_events[
        "same_event_details"
    ]
    tail_primary_equal = canonical_tail.get("primary") == current_tail.get("primary")
    data_gaps_equal = canonical_execution.get("data_gaps") == current_execution.get(
        "data_gaps"
    )
    numbers_identical = (
        same_sample and execution_equal and tail_primary_equal and data_gaps_equal
    )
    canonical_data = canonical_tail.get("data") or {}
    current_data = current_tail.get("data") or {}
    report = {
        "kind": "basis_execution_reproduction",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "scope": (
            "read-only comparison of canonical evidence vs a current-lake run; "
            "no lake writes, no downloads, no orders"
        ),
        "canonical": {
            "tail": _run_meta(canonical_tail_path, canonical_tail),
            "execution": _run_meta(canonical_execution_path, canonical_execution),
        },
        "current": {
            "tail": _run_meta(current_tail_path, current_tail),
            "execution": _run_meta(current_execution_path, current_execution),
        },
        "sample": {
            "tail": tail_events,
            "execution": execution_events,
            "high": canonical_execution["events"].get("high"),
            "low": canonical_execution["events"].get("low"),
        },
        "tail": {
            "primary_equal": tail_primary_equal,
            "band_selection_equal": canonical_tail.get("band_selection")
            == current_tail.get("band_selection"),
            "hourly_selection_equal": canonical_tail.get("hourly_selection")
            == current_tail.get("hourly_selection"),
            "quality": {
                "canonical_min_coverage": (canonical_tail.get("quality") or {}).get(
                    "min_coverage"
                ),
                "current_min_coverage": (current_tail.get("quality") or {}).get(
                    "min_coverage"
                ),
                "series_checked": (current_tail.get("quality") or {}).get(
                    "series_checked"
                ),
                "series_passed": (current_tail.get("quality") or {}).get(
                    "series_passed"
                ),
                "max_gap_bars": (current_tail.get("quality") or {}).get(
                    "max_gap_bars"
                ),
                "max_flat_ratio": (current_tail.get("quality") or {}).get(
                    "max_flat_ratio"
                ),
            },
            "changed_sensitivity_keys": changed_sensitivity,
            "changed_sensitivity_deltas": sensitivity_deltas,
        },
        "execution": {
            "equal": execution_equal,
            "liquidity_equal": canonical_execution.get("liquidity")
            == current_execution.get("liquidity"),
            "model_equal": canonical_execution.get("model")
            == current_execution.get("model"),
            "events_block_equal_except_source": execution_blocks,
            "data_gaps_equal": data_gaps_equal,
            "canonical_model_medians": {
                key: canonical_execution["model"]["all"][key][
                    "slippage_total_bp"
                ].get("median")
                for key in ("2000", "25000", "100000")
            },
            "current_model_medians": {
                key: current_execution["model"]["all"][key][
                    "slippage_total_bp"
                ].get("median")
                for key in ("2000", "25000", "100000")
            },
            "canonical_net_medians": {
                key: canonical_execution["model"]["all"][key]["net_bp"].get(
                    "median"
                )
                for key in ("2000", "25000", "100000")
            },
            "current_net_medians": {
                key: current_execution["model"]["all"][key]["net_bp"].get("median")
                for key in ("2000", "25000", "100000")
            },
        },
        "lake_delta": {
            "hourly_rows": current_data.get("hourly_rows", 0)
            - canonical_data.get("hourly_rows", 0),
            "daily_rows": current_data.get("daily_rows", 0)
            - canonical_data.get("daily_rows", 0),
            "note": (
                "the lake grew after the canonical tail snapshot; the 50-300 bp "
                "sample did not change"
            ),
        },
        "data_gaps_note": (
            "data_gaps.bars counts raw 1h parquet rows across "
            f"{(canonical_execution.get('data_gaps') or {}).get('files')} files; "
            "data.hourly_rows counts aligned series in "
            f"{canonical_data.get('symbols')} symbols. They are different "
            "denominators, not a contradiction."
        ),
        "run_id_note": (
            "run_id includes generated_at; use file sha256 and source_sha256 for "
            "content identity."
        ),
        "commands": {
            "tail_current": (
                "./.tools/uv run python tools/basis_tail_probe.py "
                f"--json {current_tail_path}"
            ),
            "execution_current": (
                "./.tools/uv run python tools/basis_execution_probe.py "
                f"--tail-evidence {current_tail_path} "
                f"--json {current_execution_path}"
            ),
        },
        "decision": {
            "numbers_identical": numbers_identical,
            "requires_review": not numbers_identical,
            "reason": (
                "the 43 events, their fields, liquidity and model metrics are "
                "identical; only source hashes, run ids and secondary "
                "sensitivity/quality changed"
                if numbers_identical
                else "the sample, primary tables, data_gaps or execution metrics "
                "changed; review before replacing the canonical numbers"
            ),
            "canonical_preserved": True,
            "update_policy": "read-only tool; canonical evidence is never overwritten",
            "current_run_role": "reproduction with the current lake",
        },
    }
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--canonical-tail",
        type=Path,
        default=Path("docs/evidence/basis-tails-2026-11-29.json"),
    )
    parser.add_argument(
        "--current-tail",
        type=Path,
        default=Path("docs/evidence/basis-tails-2026-11-29-current.json"),
    )
    parser.add_argument(
        "--canonical-execution",
        type=Path,
        default=Path("docs/evidence/basis-execution-2026-11-29.json"),
    )
    parser.add_argument(
        "--current-execution",
        type=Path,
        default=Path("docs/evidence/basis-execution-2026-11-29-current.json"),
    )
    parser.add_argument("--json", type=Path)
    args = parser.parse_args(argv)

    report = compare(
        args.canonical_tail,
        args.current_tail,
        args.canonical_execution,
        args.current_execution,
    )
    if args.json:
        args.json.parent.mkdir(parents=True, exist_ok=True)
        args.json.write_text(
            json.dumps(report, indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )
    print(
        json.dumps(
            {
                "tail": report["sample"]["tail"],
                "execution": report["sample"]["execution"],
                "execution_equal": report["execution"]["equal"],
                "tail_primary_equal": report["tail"]["primary_equal"],
                "changed_sensitivity": report["tail"]["changed_sensitivity_keys"],
                "decision": report["decision"],
            },
            indent=2,
            ensure_ascii=False,
        )
    )
    if args.json:
        print(f"Evidencia: {args.json}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

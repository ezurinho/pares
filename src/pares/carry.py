"""Paper collector for the prospectively frozen carry line.

This module has no network, order or credential path. It reads the local lake,
emits one daily mark per declared symbol and appends it to a JSONL. A mark with
``coverage_ok=false`` may be completed once by a later run from actual lake
data; a complete mark is never overwritten.
It is deliberately separate from the pair walk-forward: carry is its own line
with its own pre-registration and activation record.

Lifecycle
---------
* without ``docs/evidence/carry-activation.json`` the collector writes only to
  ``data/carry/preflight/marks.jsonl``; those marks are diagnostics and are not
  observations of the cohort;
* ``write_activation`` is the only function that creates the activation file,
  and the CLI requires ``--confirm``; it is never called by the collector;
* with a valid activation, marks go to ``data/carry/cohort/marks.jsonl`` and
  must be at or after ``first_data_ts``.

Mark fields follow the pre-registration contract. ``funding_expected`` and
``funding_actual`` are counts of payments in the daily window; the realized rate
is ``funding_rate_sum``. ``coverage_30d`` is the fraction of expected payments
present in the last 30 days. Missing prices or funding never get interpolated:
the mark is emitted with ``coverage_ok=false`` and ``event=coverage_gap``.
"""

from __future__ import annotations

import json
import math
import os
import subprocess
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable

import pandas as pd

from pares.config.loaders import AppConfig
from pares.evidence import (
    REGISTRY_NAME,
    collect_config_hashes,
    collect_source_hashes,
    combined_config_hash,
    combined_source_hash,
    lake_file_hashes,
    record_run,
    sha256_bytes,
    sha256_file,
)
from pares.lake.reader import LakeReader

CARRY_VERSION = 1
DAY_MS = 86_400_000
HOUR_MS = 3_600_000
PREREG_NAME = "preregistration-basis-carry.md"
ACTIVATION_NAME = "carry-activation.json"
LINE_ID = "carry-spot-perp-okx-2026-11-29"
MIN_COVERAGE = 0.95


class CarryError(RuntimeError):
    pass


def git_state(root: Path) -> dict[str, object]:
    """Return commit and a conservative dirty flag, including untracked files.

    The collector is new code; an activation must not point at a commit that
    does not contain it. Therefore ``??`` files count as dirty here, unlike the
    general evidence helper that only cares about tracked edits.
    """

    def run(*args: str) -> str:
        completed = subprocess.run(
            ["git", "-C", str(root), *args],
            capture_output=True,
            text=True,
            check=False,
        )
        return completed.stdout.strip() if completed.returncode == 0 else ""

    commit = run("rev-parse", "--short", "HEAD")
    status = run("status", "--porcelain", "--untracked-files=all")
    return {
        "commit": commit or None,
        "dirty": bool(status) if commit else None,
    }


@dataclass(frozen=True, slots=True)
class CarryPaths:
    root: Path
    lake_dir: Path
    data_dir: Path
    evidence_dir: Path
    prereg_path: Path

    @classmethod
    def from_config(cls, cfg: AppConfig) -> "CarryPaths":
        return cls(
            root=cfg.root,
            lake_dir=cfg.lake_dir,
            data_dir=cfg.root / "data" / "carry",
            evidence_dir=cfg.evidence_dir,
            prereg_path=cfg.root / "docs" / PREREG_NAME,
        )

    @property
    def activation_path(self) -> Path:
        return self.evidence_dir / ACTIVATION_NAME

    def marks_path(self, phase: str) -> Path:
        _check_phase(phase)
        return self.data_dir / phase / "marks.jsonl"

    @property
    def config_path(self) -> Path:
        return self.root / "config" / "costs.yaml"


def parse_ts(value: str) -> int:
    """Parse a date or ISO timestamp as UTC milliseconds."""
    text = value.strip()
    try:
        parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError as exc:
        raise CarryError(f"invalid date: {value}; use YYYY-MM-DD or an ISO UTC timestamp") from exc
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return int(parsed.timestamp() * 1000)


def iso_ts(ts: int) -> str:
    return datetime.fromtimestamp(ts / 1000, timezone.utc).replace(
        microsecond=0
    ).isoformat()


def floor_day(ts: int) -> int:
    return (ts // DAY_MS) * DAY_MS


def is_monday_midnight(ts: int) -> bool:
    moment = datetime.fromtimestamp(ts / 1000, timezone.utc)
    return (
        moment.weekday() == 0
        and moment.hour == 0
        and moment.minute == 0
        and moment.second == 0
        and moment.microsecond == 0
    )


def _check_phase(phase: str) -> None:
    if phase not in {"preflight", "cohort"}:
        raise CarryError(f"invalid phase: {phase}; use auto, preflight or cohort")


def _finite(value: object) -> float | None:
    if isinstance(value, (int, float)) and math.isfinite(float(value)):
        return float(value)
    return None


def _json_text(payload: object) -> str:
    return json.dumps(payload, ensure_ascii=False, sort_keys=False, allow_nan=False) + "\n"


def _atomic_json(path: Path, payload: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.tmp")
    temporary.write_text(_json_text(payload), encoding="utf-8")
    os.replace(temporary, path)


def _atomic_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.tmp")
    temporary.write_text(text, encoding="utf-8")
    os.replace(temporary, path)


def _funding_frame(reader: LakeReader, symbol: str) -> pd.DataFrame:
    frame = reader.read_funding(venue="okx", symbol=symbol)
    if frame.empty or "funding_ts" not in frame or "rate" not in frame:
        return pd.DataFrame(columns=["funding_ts", "rate"])
    out = frame[["funding_ts", "rate"]].copy()
    out["funding_ts"] = pd.to_numeric(out["funding_ts"], errors="coerce")
    out["rate"] = pd.to_numeric(out["rate"], errors="coerce")
    out = out.dropna(subset=["funding_ts", "rate"]).copy()
    out["funding_ts"] = out["funding_ts"].astype("int64")
    out = out.sort_values("funding_ts").drop_duplicates("funding_ts", keep="last")
    return out.reset_index(drop=True)


def _provenance(paths: CarryPaths, symbols: Iterable[str]) -> dict[str, Any]:
    """Config and lake hashes for one daily collection."""
    chosen = [str(symbol) for symbol in symbols]
    config_hashes = _config_hashes(paths)
    data_files = lake_file_hashes(
        paths.lake_dir, venue="okx", market="spot", symbols=chosen
    )
    data_files.update(
        lake_file_hashes(paths.lake_dir, venue="okx", market="perp", symbols=chosen)
    )
    config_sha = combined_config_hash(config_hashes)
    data_sha = sha256_bytes(
        "\n".join(f"{name}:{data_files[name]}" for name in sorted(data_files)).encode(
            "utf-8"
        )
    )
    state = git_state(paths.root)
    return {
        "commit": state.get("commit"),
        "git_dirty": state.get("dirty"),
        "config_sha256": config_sha,
        "data_sha256": data_sha,
    }


def _config_hashes(paths: CarryPaths) -> dict[str, str]:
    try:
        return collect_config_hashes(paths.root / "config")
    except Exception as exc:
        raise CarryError(f"cannot hash the configuration: {exc}") from exc


def infer_interval_h(funding: pd.DataFrame) -> int:
    """Infer 4 h or 8 h from observed payments, never from a default."""
    if len(funding) < 2:
        return 0
    deltas = funding["funding_ts"].diff().dropna() / HOUR_MS
    if deltas.empty:
        return 0
    median = float(deltas.median())
    if 3.0 <= median <= 5.0:
        return 4
    if 6.0 <= median <= 10.0:
        return 8
    return 0


def funding_window(
    funding: pd.DataFrame, *, end_ts: int, interval_h: int, days: int
) -> dict[str, float | int]:
    if interval_h <= 0 or days <= 0:
        return {"expected": 0, "actual": 0, "coverage": 0.0, "rate_sum": 0.0}
    start_ts = end_ts - days * DAY_MS
    expected = (days * 24) // interval_h
    window = funding[
        (funding["funding_ts"] > start_ts) & (funding["funding_ts"] <= end_ts)
    ]
    actual = int(len(window))
    return {
        "expected": expected,
        "actual": actual,
        "coverage": min(1.0, actual / expected) if expected else 0.0,
        "rate_sum": float(window["rate"].sum()),
    }


def _price_close(reader: LakeReader, *, market: str, symbol: str, mark_ts: int) -> float | None:
    # Use the newest 1 h bar fully closed at the cutoff. At 00:00 this is the
    # 23:00-00:00 bar; at 14:37 it is 13:00-14:00, never the still-open 14:00
    # bar. A missing bar stays missing; it is never filled from another day.
    bar_open = (mark_ts // HOUR_MS) * HOUR_MS - HOUR_MS
    frame = reader.read_bars(
        venue="okx",
        market=market,
        symbol=symbol,
        timeframe="1h",
        start_ms=bar_open,
        end_ms=bar_open,
    )
    if frame.empty:
        return None
    value = _finite(frame["close"].iloc[-1])
    return value if value is not None and value > 0 else None


def _mark(
    reader: LakeReader,
    *,
    symbol: str,
    mark_ts: int,
    phase: str,
    run_id: str,
) -> dict[str, Any]:
    funding = _funding_frame(reader, symbol)
    interval_h = infer_interval_h(funding)
    month = funding_window(funding, end_ts=mark_ts, interval_h=interval_h, days=30)
    day = funding_window(funding, end_ts=mark_ts, interval_h=interval_h, days=1)
    spot = _price_close(reader, market="spot", symbol=symbol, mark_ts=mark_ts)
    perp = _price_close(reader, market="perp", symbol=symbol, mark_ts=mark_ts)
    bar_ok = spot is not None and perp is not None
    basis_bp = ((perp / spot - 1.0) * 1e4) if bar_ok and spot and perp else None
    coverage_ok = bool(
        bar_ok
        and interval_h in {4, 8}
        and float(month["coverage"]) >= MIN_COVERAGE
        and int(day["actual"]) == int(day["expected"])
        and int(day["expected"]) > 0
    )
    return {
        "version": CARRY_VERSION,
        "phase": phase,
        "run_id": run_id,
        "ts": iso_ts(mark_ts),
        "ts_ms": mark_ts,
        "symbol": symbol,
        "spot_close": spot,
        "perp_close": perp,
        "basis_bp": _finite(basis_bp),
        "funding_expected": int(day["expected"]),
        "funding_actual": int(day["actual"]),
        "funding_rate_sum": _finite(day["rate_sum"]),
        "coverage_30d": _finite(month["coverage"]),
        "coverage_ok": coverage_ok,
        "position_id": None,
        "event": "mark" if coverage_ok else "coverage_gap",
        "source": "lake",
    }


def build_daily_marks(
    reader: LakeReader,
    symbols: Iterable[str],
    *,
    mark_ts: int,
    phase: str,
    run_id: str | None = None,
) -> list[dict[str, Any]]:
    _check_phase(phase)
    chosen = list(symbols)
    if not chosen:
        raise CarryError("no symbols to mark; check the universe and --symbols")
    run = run_id or f"run-{uuid.uuid4().hex[:16]}"
    return [
        _mark(reader, symbol=symbol, mark_ts=mark_ts, phase=phase, run_id=run)
        for symbol in chosen
    ]


def _parse_marks(
    text: str, book: Path, *, tolerate_partial_tail: bool = False
) -> tuple[list[dict[str, Any]], bool]:
    marks: list[dict[str, Any]] = []
    lines = text.splitlines()
    for index, line in enumerate(lines):
        if not line.strip():
            continue
        try:
            payload = json.loads(line)
        except json.JSONDecodeError as exc:
            is_partial_tail = (
                tolerate_partial_tail
                and index == len(lines) - 1
                and not text.endswith("\n")
            )
            if is_partial_tail:
                return marks, True
            raise CarryError(f"invalid marks at {book}:{index + 1}: {exc}") from exc
        if not isinstance(payload, dict) or not payload.get("symbol") or not payload.get("ts_ms"):
            raise CarryError(f"invalid mark at {book}:{index + 1}")
        marks.append(payload)
    return marks, False


def read_marks(
    path: Path | str, *, tolerate_partial_tail: bool = False
) -> list[dict[str, Any]]:
    book = Path(path)
    if not book.is_file():
        return []
    marks, _ = _parse_marks(
        book.read_text(encoding="utf-8"), book, tolerate_partial_tail=tolerate_partial_tail
    )
    return marks


def mark_key(mark: dict[str, Any]) -> tuple[str, int, str]:
    return (str(mark.get("phase")), int(mark["ts_ms"]), str(mark["symbol"]))


def append_marks(path: Path | str, marks: Iterable[dict[str, Any]]) -> tuple[int, int]:
    book = Path(path)
    if book.is_file():
        existing, partial = _parse_marks(
            book.read_text(encoding="utf-8"), book, tolerate_partial_tail=True
        )
        if partial:
            _atomic_text(book, "".join(_json_text(mark) for mark in existing))
    else:
        existing = []
    positions = {mark_key(mark): index for index, mark in enumerate(existing)}
    fresh: list[dict[str, Any]] = []
    corrected = 0
    existing_count = len(existing)
    for mark in marks:
        key = mark_key(mark)
        position = positions.get(key)
        if position is None:
            positions[key] = existing_count + len(fresh)
            fresh.append(mark)
            continue
        # A duplicate key in the same batch lives in `fresh`, not in
        # `existing`; indexing `existing` with it used to raise IndexError.
        previous = (
            fresh[position - existing_count]
            if position >= existing_count
            else existing[position]
        )
        # A transient coverage gap may be completed by a later run with the
        # actual lake data. A complete mark is never overwritten.
        if previous.get("coverage_ok") is False and mark.get("coverage_ok") is True:
            replacement = dict(mark)
            replacement["revision"] = int(previous.get("revision", 1)) + 1
            if position >= existing_count:
                fresh[position - existing_count] = replacement
            else:
                existing[position] = replacement
                corrected += 1
    if corrected:
        _atomic_text(book, "".join(_json_text(mark) for mark in existing))
    if fresh:
        book.parent.mkdir(parents=True, exist_ok=True)
        with book.open("a", encoding="utf-8") as handle:
            for mark in fresh:
                handle.write(_json_text(mark))
            handle.flush()
            os.fsync(handle.fileno())
    return len(fresh) + corrected, len(existing) + len(fresh)


def _load_activation(path: Path) -> dict[str, Any] | None:
    if not path.is_file():
        return None
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise CarryError(f"cannot read the activation at {path}: {exc}") from exc
    required = (
        "preregistration_sha256",
        "activated_at",
        "commit",
        "collector_run_id",
        "first_data_ts",
        "observations_before_activation",
        "series",
    )
    if not isinstance(payload, dict) or any(key not in payload for key in required):
        raise CarryError(f"incomplete activation at {path}; run pares carry activate again")
    if payload.get("active") is not True or payload.get("state") != "active":
        raise CarryError(f"the activation at {path} is not active")
    try:
        observations = int(payload.get("observations_before_activation", -1))
        first_data_ts = int(payload["first_data_ts"])
    except (TypeError, ValueError) as exc:
        raise CarryError(f"the activation at {path} has invalid numeric fields") from exc
    if observations != 0:
        raise CarryError(f"the activation at {path} already has observations")
    if not is_monday_midnight(first_data_ts):
        raise CarryError(f"first_data_ts in {path} is not Monday 00:00 UTC")
    return payload


def load_activation(paths: CarryPaths, *, verify: bool = True) -> dict[str, Any] | None:
    activation = _load_activation(paths.activation_path)
    if activation is None:
        return None
    if verify:
        if not paths.prereg_path.is_file():
            raise CarryError(f"missing preregistration: {paths.prereg_path}")
        expected = sha256_file(paths.prereg_path)
        if activation["preregistration_sha256"] != expected:
            raise CarryError("the preregistration changed after activation")
    return activation


def activation_series(
    reader: LakeReader, symbols: Iterable[str], *, cutoff_ts: int
) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for symbol in symbols:
        funding = _funding_frame(reader, symbol)
        interval_h = infer_interval_h(funding)
        month = funding_window(funding, end_ts=cutoff_ts, interval_h=interval_h, days=30)
        spot = _price_close(reader, market="spot", symbol=symbol, mark_ts=cutoff_ts)
        perp = _price_close(reader, market="perp", symbol=symbol, mark_ts=cutoff_ts)
        covered = (
            interval_h in {4, 8}
            and float(month["coverage"]) >= MIN_COVERAGE
            and spot is not None
            and perp is not None
        )
        rows.append(
            {
                "symbol": symbol,
                "interval_h": interval_h,
                "coverage_30d": _finite(month["coverage"]),
                "funding_payments_30d": int(month["actual"]),
                "spot_perp_ok": spot is not None and perp is not None,
                "eligible": covered,
            }
        )
    return rows


def write_activation(
    paths: CarryPaths,
    *,
    first_data_ts: int,
    commit: str,
    reader: LakeReader,
    symbols: Iterable[str],
    now_ms: int | None = None,
    dry_run: bool = False,
) -> dict[str, Any]:
    """Create the activation record once; never called by the collector."""
    now = int(datetime.now(timezone.utc).timestamp() * 1000) if now_ms is None else now_ms
    if not is_monday_midnight(first_data_ts):
        raise CarryError("first_data_ts must be Monday 00:00 UTC")
    if first_data_ts < now:
        raise CarryError("first_data_ts cannot be in the past")
    if not commit.strip():
        raise CarryError("missing the activation commit; run from a clean git checkout")
    state = git_state(paths.root)
    if state["commit"] is not None:
        if state["dirty"]:
            raise CarryError("the checkout must be clean, including untracked files")
        if commit != state["commit"]:
            raise CarryError("the activation commit does not match HEAD")
    if not paths.prereg_path.is_file():
        raise CarryError(f"missing preregistration: {paths.prereg_path}")
    if not paths.config_path.is_file():
        raise CarryError(f"missing frozen costs: {paths.config_path}")
    if paths.activation_path.exists():
        raise CarryError(f"the activation already exists: {paths.activation_path}")
    if read_marks(paths.marks_path("cohort")):
        raise CarryError("there are cohort marks before activation; remove them before activating")
    series = activation_series(reader, symbols, cutoff_ts=now)
    if not series or not any(row.get("eligible") for row in series):
        raise CarryError("no eligible series to activate; check the preregistration and the lake coverage")

    config_hashes = _config_hashes(paths)
    source_hashes = collect_source_hashes(paths.root)
    data_files = lake_file_hashes(
        paths.lake_dir,
        venue="okx",
        market="spot",
        symbols=[str(row["symbol"]) for row in series],
    )
    data_files.update(
        lake_file_hashes(
            paths.lake_dir,
            venue="okx",
            market="perp",
            symbols=[str(row["symbol"]) for row in series],
        )
    )
    run_id = f"run-{uuid.uuid4().hex[:16]}"
    payload = {
        "version": CARRY_VERSION,
        "id": f"carry-{uuid.uuid4().hex[:16]}",
        "line": LINE_ID,
        "state": "active",
        "active": True,
        "preregistration": str(paths.prereg_path.relative_to(paths.root)),
        "preregistration_sha256": sha256_file(paths.prereg_path),
        "activated_at": iso_ts(now),
        "commit": commit,
        "run_id": run_id,
        "collector_run_id": run_id,
        "first_data_ts": first_data_ts,
        "first_data": iso_ts(first_data_ts),
        "observations_before_activation": 0,
        "series": series,
        "config_sha256": combined_config_hash(config_hashes),
        "config_files": config_hashes,
        "source_sha256": combined_source_hash(source_hashes),
        "data_sha256": sha256_bytes(
            "\n".join(f"{name}:{data_files[name]}" for name in sorted(data_files)).encode(
                "utf-8"
            )
        ),
        "data_files": data_files,
    }
    if not dry_run:
        registry = paths.evidence_dir / REGISTRY_NAME
        registry_before = (
            registry.read_text(encoding="utf-8") if registry.is_file() else None
        )
        _atomic_json(paths.activation_path, payload)
        try:
            record_run(
                payload,
                paths.activation_path,
                kind="carry_activation",
                evidence_dir=paths.evidence_dir,
                trial_count=0,
                bucket="other",
                pre_registered=True,
            )
        except Exception as exc:
            # The activation file and its registry entry are one state. Do not
            # leave an active cohort without the audit trail.
            paths.activation_path.unlink(missing_ok=True)
            if registry_before is None:
                registry.unlink(missing_ok=True)
            else:
                _atomic_text(registry, registry_before)
            raise CarryError(f"cannot record the activation: {exc}") from exc
    return payload


def status_payload(paths: CarryPaths) -> dict[str, Any]:
    activation = load_activation(paths)
    cohort = read_marks(paths.marks_path("cohort"), tolerate_partial_tail=True)
    preflight = read_marks(paths.marks_path("preflight"), tolerate_partial_tail=True)
    if activation is None:
        return {
            "line": LINE_ID,
            "state": "preregistered",
            "active": False,
            "observations": 0,
            "preflight_marks": len(preflight),
            "activation": str(paths.activation_path),
            "preregistration": str(paths.prereg_path),
            "preregistration_sha256": sha256_file(paths.prereg_path)
            if paths.prereg_path.is_file()
            else None,
        }
    return {
        "line": LINE_ID,
        "state": "active",
        "active": True,
        "observations": len(cohort),
        "preflight_marks": len(preflight),
        "first_data": activation["first_data"],
        "activated_at": activation["activated_at"],
        "activation": str(paths.activation_path),
        "preregistration_sha256": activation["preregistration_sha256"],
    }


def collect(
    paths: CarryPaths,
    symbols: Iterable[str],
    *,
    as_of_ms: int,
    phase: str = "auto",
    dry_run: bool = False,
    run_id: str | None = None,
    now_ms: int | None = None,
) -> dict[str, Any]:
    active = load_activation(paths)
    chosen_phase = phase
    if chosen_phase == "auto":
        chosen_phase = "cohort" if active is not None else "preflight"
    _check_phase(chosen_phase)
    mark_ts = floor_day(as_of_ms)
    now = int(datetime.now(timezone.utc).timestamp() * 1000) if now_ms is None else now_ms
    if mark_ts > now:
        raise CarryError("the mark cannot be in the future")
    if chosen_phase == "cohort":
        if active is None:
            raise CarryError("cannot write the cohort without an activation")
        if mark_ts < int(active["first_data_ts"]):
            raise CarryError("the mark is earlier than first_data_ts")
    chosen_symbols = [str(symbol) for symbol in symbols]
    run = run_id or f"run-{uuid.uuid4().hex[:16]}"
    provenance = _provenance(paths, chosen_symbols)
    marks = build_daily_marks(
        LakeReader(paths.lake_dir),
        chosen_symbols,
        mark_ts=mark_ts,
        phase=chosen_phase,
        run_id=run,
    )
    for mark in marks:
        mark.update(provenance)
    if active is not None and chosen_phase == "cohort":
        for mark in marks:
            mark["activation_id"] = active.get("id")
            mark["commit"] = active.get("commit")
            mark["config_sha256"] = active.get("config_sha256")
    path = paths.marks_path(chosen_phase)
    added, total = (0, len(marks)) if dry_run else append_marks(path, marks)
    run_path: Path | None = None
    if not dry_run:
        pre_registered = chosen_phase == "cohort"
        manifest = {
            "version": CARRY_VERSION,
            "line": LINE_ID,
            "run_id": run,
            "phase": chosen_phase,
            "mark": iso_ts(mark_ts),
            "mark_ts": mark_ts,
            "added": added,
            "total": total,
            **provenance,
            "mode": "paper",
            "live_enabled": False,
            "marks": marks,
        }
        run_path = paths.data_dir / chosen_phase / "runs" / f"{run}.json"
        _atomic_json(run_path, manifest)
        registry = paths.evidence_dir / REGISTRY_NAME
        registry_before = (
            registry.read_text(encoding="utf-8") if registry.is_file() else None
        )
        try:
            record_run(
                {key: value for key, value in manifest.items() if key != "marks"},
                run_path,
                kind="carry_marks",
                evidence_dir=paths.evidence_dir,
                trial_count=0,
                bucket="other",
                pre_registered=pre_registered,
            )
        except Exception as exc:
            run_path.unlink(missing_ok=True)
            if registry_before is None:
                registry.unlink(missing_ok=True)
            else:
                _atomic_text(registry, registry_before)
            raise CarryError(f"cannot record the run: {exc}") from exc
    return {
        "line": LINE_ID,
        "phase": chosen_phase,
        "active": active is not None,
        "mark_ts": mark_ts,
        "mark": iso_ts(mark_ts),
        "marks": marks,
        "added": added,
        "total": total,
        "path": str(path),
        "dry_run": dry_run,
        "run_id": run,
        "run_manifest": str(run_path) if run_path else None,
    }
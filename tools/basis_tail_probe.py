#!/usr/bin/env python
"""Archived read-only diagnostic for conditional basis rules.

The tail line is closed as an operational hypothesis (2026-11-29). Keep this
probe as the reproducible negative evidence; do not add cells or bands. A
reopening needs a new pre-registration and execution data (book/ADV/borrow).

This probe tests whether a basis-only convergence rule can clear the round-trip
cost of 34 bp. It does **not** evaluate carry: funding, borrow and the carry
pre-registration are deliberately outside its scope. It reads local OKX 1 h
bars, never downloads data, writes to the lake or places orders.

Rules
-----
* Daily tail: trailing 90-day median and MAD, signal at the 00:00 close when
  ``|robust z| >= 2.5``; enter at the next daily close; exit after 10 days.
* Hourly large dislocation, fixed exit: signal at the hourly close when
  ``|basis| >= 50 bp``; enter at the next hourly open; exit after 8 hours.
* Hourly large dislocation, band exit: same signal and entry; exit at the next
  open after the first close inside ``|basis| <= 10 bp``, or at the 24-hour
  cap. The paired control compares both exits from the same entry.

Evidential status
-----------------
None of the rules is pre-registered, and the probe is diagnostic, not a
specification.

The daily cell (2.5 sigma, 10 days) is a conventional tail definition, not a
pre-registered one, and is reported with its own grid.

The fixed hourly cell is **exploratory and post-hoc**: it is selected from the
reported grid (35, 40, 50 and 75 bp x 4, 8 and 24 h), not frozen in advance.
The JSON labels it ``exploratory_post_hoc`` next to the numbers and records the
grid, the chosen cell and whether it is the smallest positive threshold under
``hourly_selection``. Its positive mean is not confirmation.

The band cell (50 bp entry, 10 bp band, 24 h cap) is also **exploratory and
post-hoc**. ``band_exit`` records its configuration and permanence;
``band_selection`` records its holdout selection; ``band_vs_fixed`` compares the
band and the fixed 24-hour exit from the same entry, so the aggregate median
cannot be read as a per-trade gain. ``fixed_75`` keeps the stronger 75 bp fixed
cells, whose holdout medians are higher but almost entirely low-side.

All rules trade toward the rolling centre/zero, block a second trade while one
is open, and pay four taker fills plus the configured slippage floor. No
funding or borrow is included; the result is basis convergence before those
carry components.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable

import numpy as np
import pandas as pd
import yaml

from pares.quality.checks import check_bars

DAILY_LOOKBACK = 90
DAILY_MIN_OBS = 30
DAILY_Z = 2.5
DAILY_HOLD = 10
HOURLY_THRESHOLD_BP = 50.0
HOURLY_HOLD = 8
DAILY_STATUS = "exploratory_conventional"
HOURLY_STATUS = "exploratory_post_hoc"
BAND_STATUS = "exploratory_post_hoc"
BAND_BP = 10.0
BAND_MAX_HOURS = 24
# The reported cells must belong to their grids: without the grid the hourly
# cell looks pre-specified, and a daily cell outside it would be unreported.
DAILY_GRID_THRESHOLDS_Z = (2.0, 2.5, 3.0)
DAILY_GRID_HOLDS_D = (5, 10, 20)
HOURLY_GRID_THRESHOLDS_BP = (35.0, 40.0, 50.0, 75.0)
HOURLY_GRID_HOLDS_H = (4, 8, 24)
FIXED_75_BP = 75.0
FIXED_75_HOLDS = (8, 24)
BAND_GRID_BP = (5.0, 10.0, 20.0)
BAND_GRID_MAX_H = (8, 24, 48)
START = pd.Timestamp("2023-01-01T00:00:00Z")
OOS_START = pd.Timestamp("2025-01-01T00:00:00Z")
END = pd.Timestamp("2026-11-29T00:00:00Z")


def _file_hash(paths: Iterable[Path]) -> str:
    digest = hashlib.sha256()
    for path in sorted(paths):
        digest.update(str(path).encode())
        digest.update(path.read_bytes())
    return digest.hexdigest()


def _content_hash(path: Path) -> str | None:
    return hashlib.sha256(path.read_bytes()).hexdigest() if path.is_file() else None


def _input_files(lake: Path) -> list[Path]:
    files: list[Path] = []
    for market in ("spot", "perp"):
        root = lake / "okx" / market
        if not root.is_dir():
            continue
        files.extend(root.glob("*/1h.parquet"))
    return files


def costs(path: Path) -> dict[str, float]:
    """Return the same round-trip fee and slippage hurdle used by the project."""
    payload = yaml.safe_load(path.read_text(encoding="utf-8"))
    fees = payload["fees"]["okx"]
    fees_bp = 2.0 * float(fees["spot"]["taker"]) * 1e4
    fees_bp += 2.0 * float(fees["perp"]["taker"]) * 1e4
    floor = float(payload["slippage"]["floor_bps"])
    stress = float(payload["slippage"]["stress_multiplier"])
    return {
        "fees_bp": fees_bp,
        "slippage_floor_bp": floor,
        "cost_base_bp": fees_bp + 4.0 * floor,
        "cost_stress_bp": fees_bp + 4.0 * floor * stress,
    }


def load_series(lake: Path) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Load aligned hourly bars and run the project quality gate on each leg."""
    items: list[dict[str, Any]] = []
    checked: list[Any] = []
    for folder in sorted((lake / "okx" / "perp").iterdir()):
        if not folder.is_dir():
            continue
        spot_path = lake / "okx" / "spot" / folder.name / "1h.parquet"
        perp_path = folder / "1h.parquet"
        if not spot_path.is_file() or not perp_path.is_file():
            continue
        spot_raw = pd.read_parquet(spot_path)
        perp_raw = pd.read_parquet(perp_path)
        checked.append(check_bars(spot_raw, name=f"okx/spot/{folder.name}/1h", timeframe="1h"))
        checked.append(check_bars(perp_raw, name=f"okx/perp/{folder.name}/1h", timeframe="1h"))
        spot = spot_raw[["open_ts", "open", "close"]].rename(
            columns={"open": "spot_open", "close": "spot_close"}
        )
        perp = perp_raw[["open_ts", "open", "close"]].rename(
            columns={"open": "perp_open", "close": "perp_close"}
        )
        merged = spot.merge(perp, on="open_ts", how="inner")
        merged = merged[(merged.spot_open > 0) & (merged.perp_open > 0)]
        merged = merged[(merged.spot_close > 0) & (merged.perp_close > 0)]
        merged = merged.drop_duplicates("open_ts").sort_values("open_ts").reset_index(drop=True)
        if len(merged) < DAILY_MIN_OBS + DAILY_HOLD + 2:
            continue
        merged["ts"] = pd.to_datetime(merged.open_ts, unit="ms", utc=True)
        merged["symbol"] = folder.name
        merged["basis_open_bp"] = (merged.perp_open / merged.spot_open - 1.0) * 1e4
        merged["basis_close_bp"] = (merged.perp_close / merged.spot_close - 1.0) * 1e4
        items.append({"symbol": folder.name, "frame": merged})
    failures = [row for row in checked if not row.passed]
    quality = {
        "series_checked": len(checked),
        "series_passed": len(checked) - len(failures),
        "series_failed": len(failures),
        "failures": [row.name for row in failures],
        "min_coverage": min((row.coverage for row in checked), default=0.0),
        "max_gap_bars": max((row.max_gap_bars for row in checked), default=0),
        "max_flat_ratio": max((row.flat_ratio for row in checked), default=0.0),
    }
    return items, quality


def daily_panel(items: list[dict[str, Any]]) -> pd.DataFrame:
    """Daily 00:00 basis with trailing, strictly prior robust statistics."""
    parts: list[pd.DataFrame] = []
    for item in items:
        frame = item["frame"]
        daily = frame[frame.ts.dt.hour == 0].copy()
        if len(daily) < DAILY_MIN_OBS + DAILY_HOLD + 2:
            continue
        basis = daily.basis_close_bp.to_numpy(dtype=float)
        n = len(basis)
        center = np.full(n, np.nan)
        scale = np.full(n, np.nan)
        for i in range(DAILY_MIN_OBS, n):
            window = basis[max(0, i - DAILY_LOOKBACK) : i]
            med = float(np.median(window))
            mad = float(np.median(np.abs(window - med)))
            center[i] = med
            scale[i] = 1.4826 * mad
        daily["center_bp"] = center
        daily["scale_bp"] = scale
        with np.errstate(divide="ignore", invalid="ignore"):
            daily["z"] = (basis - center) / scale
        daily["symbol"] = item["symbol"]
        parts.append(daily[["ts", "symbol", "basis_close_bp", "center_bp", "scale_bp", "z"]])
    return pd.concat(parts, ignore_index=True) if parts else pd.DataFrame()


def _empty_events() -> pd.DataFrame:
    return pd.DataFrame(
        columns=[
            "symbol",
            "entry",
            "exit",
            "signal",
            "entry_basis_bp",
            "exit_basis_bp",
            "gross_bp",
            "direction",
        ]
    )


def _band_exit_index(
    close_basis: np.ndarray, entry_i: int, band_bp: float, max_hours: int, n: int
) -> int:
    """First open after a close inside the band, or the max-hours open."""
    last_close = min(entry_i + max_hours - 1, n - 2)
    for j in range(entry_i, last_close + 1):
        if abs(close_basis[j]) <= band_bp:
            return j + 1
    return entry_i + max_hours


def _rule_events(
    symbol: str,
    ts: Any,
    signal_values: np.ndarray,
    entry_basis: np.ndarray,
    exit_basis: np.ndarray,
    *,
    threshold: float,
    hold: int,
    side: str,
    start: pd.Timestamp | None,
    end: pd.Timestamp | None,
    band_bp: float | None = None,
    exit_signal: np.ndarray | None = None,
) -> list[dict[str, Any]]:
    """Non-overlapping events for one symbol; signal at close, entry next bar."""
    candidates = np.where(
        np.isfinite(signal_values) & _selected_vector(signal_values, threshold, side)
    )[0]
    rows: list[dict[str, Any]] = []
    block_until = -1
    for i in candidates:
        if i < block_until:
            continue
        entry_i = i + 1
        if band_bp is None:
            exit_i = entry_i + hold
        else:
            if exit_signal is None:
                raise ValueError("la salida por banda requiere exit_signal")
            exit_i = _band_exit_index(exit_signal, entry_i, band_bp, hold, len(ts))
        if exit_i >= len(ts):
            continue
        entry_ts = pd.Timestamp(ts[entry_i])
        if start is not None and entry_ts < start:
            continue
        if end is not None and entry_ts >= end:
            continue
        entry = float(entry_basis[entry_i])
        exit_price = float(exit_basis[exit_i])
        if not (np.isfinite(entry) and np.isfinite(exit_price)):
            continue
        direction = -1.0 if signal_values[i] > 0 else 1.0
        rows.append(
            {
                "symbol": symbol,
                "entry": entry_ts,
                "exit": pd.Timestamp(ts[exit_i]),
                "signal": float(signal_values[i]),
                "entry_basis_bp": entry,
                "exit_basis_bp": exit_price,
                "gross_bp": direction * (exit_price - entry),
                "direction": "short_basis" if direction < 0 else "long_basis",
            }
        )
        block_until = exit_i
    return rows


def _events_frame(rows: list[dict[str, Any]]) -> pd.DataFrame:
    return pd.DataFrame(rows) if rows else _empty_events()


def daily_events(
    panel: pd.DataFrame,
    *,
    threshold: float = DAILY_Z,
    hold: int = DAILY_HOLD,
    side: str = "both",
    start: pd.Timestamp | None = None,
    end: pd.Timestamp | None = None,
) -> pd.DataFrame:
    """Non-overlapping daily tail events; signal at close, entry next close."""
    rows: list[dict[str, Any]] = []
    for symbol, group in panel.groupby("symbol", sort=True):
        group = group.sort_values("ts").reset_index(drop=True)
        basis = group.basis_close_bp.to_numpy(dtype=float)
        rows.extend(
            _rule_events(
                symbol,
                group.ts.array,
                group.z.to_numpy(dtype=float),
                basis,
                basis,
                threshold=threshold,
                hold=hold,
                side=side,
                start=start,
                end=end,
            )
        )
    return _events_frame(rows)


def hourly_events(
    items: list[dict[str, Any]],
    *,
    threshold: float = HOURLY_THRESHOLD_BP,
    hold: int = HOURLY_HOLD,
    side: str = "both",
    start: pd.Timestamp | None = None,
    end: pd.Timestamp | None = None,
) -> pd.DataFrame:
    """Non-overlapping hourly dislocations; signal at close, entry next open."""
    rows: list[dict[str, Any]] = []
    for item in items:
        frame = item["frame"]
        basis = frame.basis_open_bp.to_numpy(dtype=float)
        rows.extend(
            _rule_events(
                item["symbol"],
                frame.ts.array,
                frame.basis_close_bp.to_numpy(dtype=float),
                basis,
                basis,
                threshold=threshold,
                hold=hold,
                side=side,
                start=start,
                end=end,
            )
        )
    return _events_frame(rows)


def hourly_band_events(
    items: list[dict[str, Any]],
    *,
    threshold: float = HOURLY_THRESHOLD_BP,
    band_bp: float = BAND_BP,
    max_hours: int = BAND_MAX_HOURS,
    side: str = "both",
    start: pd.Timestamp | None = None,
    end: pd.Timestamp | None = None,
) -> pd.DataFrame:
    """Hourly dislocations that exit inside a band or at the max-hours cap."""
    if not 0.0 <= band_bp < threshold:
        raise ValueError("la banda debe ser no negativa y menor que el umbral")
    if max_hours <= 0:
        raise ValueError("el máximo de horas debe ser positivo")
    rows: list[dict[str, Any]] = []
    for item in items:
        frame = item["frame"]
        close = frame.basis_close_bp.to_numpy(dtype=float)
        open_basis = frame.basis_open_bp.to_numpy(dtype=float)
        rows.extend(
            _rule_events(
                item["symbol"],
                frame.ts.array,
                close,
                open_basis,
                open_basis,
                threshold=threshold,
                hold=max_hours,
                side=side,
                start=start,
                end=end,
                band_bp=band_bp,
                exit_signal=close,
            )
        )
    return _events_frame(rows)


def _selected_vector(values: np.ndarray, threshold: float, side: str) -> np.ndarray:
    if side == "high":
        return values >= threshold
    if side == "low":
        return values <= -threshold
    return np.abs(values) >= threshold


def _sign_test_p(positive: int, n: int) -> float | None:
    """Two-sided exact sign test against a 50/50 split, without scipy.

    A positive mean is easy to read as confirmation; the share of positive
    events is the cheapest check that does not depend on the size of the
    outliers. It is reported next to every cell, including the selected one.
    """
    if n <= 0:
        return None
    smaller = min(positive, n - positive)
    tail = sum(math.comb(n, k) for k in range(smaller + 1)) / 2**n
    return min(1.0, 2.0 * tail)


def summarize(events: pd.DataFrame, cost_bp: float) -> dict[str, Any]:
    if events.empty:
        return {"n": 0, "symbols": 0}
    net = events.gross_bp.to_numpy(dtype=float) - cost_bp
    total = float(net.sum())
    positive = float(net[net > 0].sum())
    positive_count = int((net > 0).sum())
    top5 = float(np.sort(net)[-5:].sum())
    return {
        "n": int(len(events)),
        "symbols": int(events.symbol.nunique()),
        "gross_mean_bp": float(events.gross_bp.mean()),
        "gross_median_bp": float(events.gross_bp.median()),
        "net_mean_bp": float(net.mean()),
        "net_median_bp": float(np.median(net)),
        "positive_share": float((net > 0).mean()),
        "positive_share_sign_p": _sign_test_p(positive_count, len(net)),
        "net_sum_bp": total,
        "top5_net_sum_bp": top5,
        "top5_share_of_positive": top5 / positive if positive > 0 else None,
        "best_net_bp": float(net.max()),
        "worst_net_bp": float(net.min()),
    }


def _period_events(
    events: pd.DataFrame, start: pd.Timestamp | None, end: pd.Timestamp | None
) -> pd.DataFrame:
    if events.empty:
        return events
    mask = pd.Series(True, index=events.index)
    if start is not None:
        mask &= events.entry >= start
    if end is not None:
        mask &= events.entry < end
    return events[mask].copy()


def _periods(events: pd.DataFrame, cost_bp: float) -> dict[str, Any]:
    return {
        "full": summarize(_period_events(events, START, END), cost_bp),
        "is": summarize(_period_events(events, START, OOS_START), cost_bp),
        "oos": summarize(_period_events(events, OOS_START, END), cost_bp),
    }


def _records(events: pd.DataFrame) -> list[dict[str, Any]]:
    if events.empty:
        return []
    out: list[dict[str, Any]] = []
    for row in events.itertuples(index=False):
        out.append(
            {
                "symbol": row.symbol,
                "entry": str(row.entry),
                "exit": str(row.exit),
                "signal": round(float(row.signal), 4),
                "entry_basis_bp": round(float(row.entry_basis_bp), 4),
                "exit_basis_bp": round(float(row.exit_basis_bp), 4),
                "gross_bp": round(float(row.gross_bp), 4),
                "direction": row.direction,
            }
        )
    return out


def _require_grid_cell(
    name: str,
    threshold: float,
    hold: int,
    thresholds: tuple[float, ...],
    holds: tuple[int, ...],
) -> None:
    if threshold not in thresholds or hold not in holds:
        raise ValueError(f"la celda {name} no está en la grilla de sensibilidad")


def _sensitivity(
    daily: pd.DataFrame,
    items: list[dict[str, Any]],
    costs: dict[str, float],
) -> dict[str, Any]:
    daily_out: dict[str, Any] = {}
    for threshold in DAILY_GRID_THRESHOLDS_Z:
        for hold in DAILY_GRID_HOLDS_D:
            for side in ("both", "high", "low"):
                label = f"z{threshold:g}_h{hold}_{side}"
                events = daily_events(daily, threshold=threshold, hold=hold, side=side)
                daily_out[label] = summarize(events, costs["cost_base_bp"])
    hourly_out: dict[str, Any] = {}
    for threshold in HOURLY_GRID_THRESHOLDS_BP:
        for hold in HOURLY_GRID_HOLDS_H:
            for side in ("both", "high", "low"):
                label = f"bp{threshold:g}_h{hold}_{side}"
                events = hourly_events(items, threshold=threshold, hold=hold, side=side)
                hourly_out[label] = summarize(events, costs["cost_base_bp"])
    return {"daily": daily_out, "hourly": hourly_out}


def _hold_stats(events: pd.DataFrame, cap_hours: int) -> dict[str, float]:
    if events.empty:
        return {"median": 0.0, "p25": 0.0, "p75": 0.0, "at_cap_share": 0.0}
    holds = (events["exit"] - events["entry"]).dt.total_seconds() / 3600.0
    return {
        "median": float(holds.median()),
        "p25": float(holds.quantile(0.25)),
        "p75": float(holds.quantile(0.75)),
        "at_cap_share": float((holds >= cap_hours).mean()),
    }


def _band_grid(
    items: list[dict[str, Any]],
    costs: dict[str, float],
    cells: dict[str, dict[str, Any]],
) -> dict[str, Any]:
    return {
        label: _periods(hourly_band_events(items, **params), costs["cost_base_bp"])
        for label, params in cells.items()
    }


def _band_sensitivity(
    items: list[dict[str, Any]], costs: dict[str, float]
) -> dict[str, Any]:
    cells = {
        f"band{band:g}_max{max_hours}": {
            "band_bp": band,
            "max_hours": max_hours,
        }
        for band in BAND_GRID_BP
        for max_hours in BAND_GRID_MAX_H
    }
    return _band_grid(items, costs, cells)


def _diff_block(rows: list[dict[str, Any]]) -> dict[str, Any]:
    if not rows:
        return {"n": 0}
    band = np.array([row["band_bp"] for row in rows], dtype=float)
    fixed = np.array([row["fixed_bp"] for row in rows], dtype=float)
    diff = band - fixed
    positive = int((diff > 0).sum())
    return {
        "n": int(len(diff)),
        "band_median_bp": float(np.median(band)),
        "fixed_median_bp": float(np.median(fixed)),
        "diff_median_bp": float(np.median(diff)),
        "diff_mean_bp": float(diff.mean()),
        "diff_positive_share": float(positive / len(diff)),
        "diff_ties": int((diff == 0).sum()),
        "diff_sign_p": _sign_test_p(positive, len(diff)),
        "diff_sum_bp": float(diff.sum()),
        "diff_top5_sum_bp": float(np.sort(diff)[-5:].sum()),
        "diff_top5_share_of_sum": (
            float(np.sort(diff)[-5:].sum() / diff.sum()) if diff.sum() else None
        ),
        "diff_best_bp": float(diff.max()),
        "diff_worst_bp": float(diff.min()),
    }


def _paired_outcomes(
    items: list[dict[str, Any]],
    events: pd.DataFrame,
    *,
    band_bp: float = BAND_BP,
    max_hours: int = BAND_MAX_HOURS,
) -> dict[str, Any]:
    """Band and fixed outcomes from the same entry, for paired control."""
    lookup: dict[str, tuple[pd.DataFrame, dict[pd.Timestamp, int]]] = {}
    for item in items:
        frame = item["frame"]
        positions = {pd.Timestamp(ts): i for i, ts in enumerate(frame.ts.array)}
        lookup[item["symbol"]] = (frame, positions)
    rows: list[dict[str, Any]] = []
    for event in events.itertuples(index=False):
        pair = lookup.get(event.symbol)
        if pair is None:
            continue
        frame, positions = pair
        entry_ts = pd.Timestamp(event.entry)
        entry_i = positions.get(entry_ts)
        if entry_i is None:
            continue
        n = len(frame)
        fixed_i = entry_i + max_hours
        close = frame.basis_close_bp.to_numpy(dtype=float)
        open_basis = frame.basis_open_bp.to_numpy(dtype=float)
        band_i = _band_exit_index(close, entry_i, band_bp, max_hours, n)
        if fixed_i >= n or band_i >= n:
            continue
        entry = float(open_basis[entry_i])
        fixed = float(open_basis[fixed_i])
        band = float(open_basis[band_i])
        if not (np.isfinite(entry) and np.isfinite(fixed) and np.isfinite(band)):
            continue
        direction = -1.0 if event.signal > 0 else 1.0
        rows.append(
            {
                "entry": entry_ts,
                "band_bp": direction * (band - entry),
                "fixed_bp": direction * (fixed - entry),
            }
        )
    full = [row for row in rows if START <= row["entry"] < END]
    oos = [row for row in rows if OOS_START <= row["entry"] < END]
    return {"full": _diff_block(full), "oos": _diff_block(oos)}


def _band_selection(sensitivity: dict[str, Any]) -> dict[str, Any]:
    chosen = f"band{BAND_BP:g}_max{BAND_MAX_HOURS}"
    cells = {
        label: row["oos"].get("net_median_bp")
        for label, row in sensitivity.items()
    }
    valid = {label: value for label, value in cells.items() if value is not None}
    best = max(valid, key=valid.get) if valid else None
    return {
        "chosen": chosen,
        "chosen_holdout_median_bp": valid.get(chosen),
        "best_holdout_cell": best,
        "best_holdout_median_bp": valid.get(best) if best else None,
        "positive_cells": sum(1 for value in valid.values() if value > 0),
        "cells": len(valid),
        "chosen_is_best": chosen == best,
    }


def _band_threshold_sensitivity(
    items: list[dict[str, Any]], costs: dict[str, float]
) -> dict[str, Any]:
    cells = {
        f"bp{threshold:g}": {
            "threshold": threshold,
            "band_bp": BAND_BP,
            "max_hours": BAND_MAX_HOURS,
        }
        for threshold in HOURLY_GRID_THRESHOLDS_BP
    }
    return _band_grid(items, costs, cells)


def _primary_block(
    both: pd.DataFrame,
    high: pd.DataFrame,
    low: pd.DataFrame,
    status: str,
    cost: dict[str, float],
) -> dict[str, Any]:
    """Attach the evidential status to the estimates of one rule family."""
    return {
        "status": status,
        "confirmatory": False,
        "both": _periods(both, cost["cost_base_bp"]),
        "high": _periods(high, cost["cost_base_bp"]),
        "low": _periods(low, cost["cost_base_bp"]),
        "stress_both": _periods(both, cost["cost_stress_bp"]),
    }


def _fixed_primary(
    items: list[dict[str, Any]],
    threshold: float,
    hold: int,
    status: str,
    cost: dict[str, float],
) -> dict[str, Any]:
    _require_grid_cell(
        "fixed", threshold, hold, HOURLY_GRID_THRESHOLDS_BP, HOURLY_GRID_HOLDS_H
    )
    both = hourly_events(items, threshold=threshold, hold=hold, side="both")
    high = hourly_events(items, threshold=threshold, hold=hold, side="high")
    low = hourly_events(items, threshold=threshold, hold=hold, side="low")
    return _primary_block(both, high, low, status, cost)


def hourly_selection(
    sensitivity: dict[str, Any], primary_hourly: dict[str, Any]
) -> dict[str, Any]:
    """Disclose how the reported hourly cell was chosen from the grid.

    The cell is not pre-registered: it is taken from a reported grid where the
    mean rises with the threshold. The block recomputes from the grid whether
    the reported cell really is the smallest threshold with a positive mean at
    the reported horizon, instead of asserting it. Recording that path, the
    cells around it and the checks that fail keeps the positive mean from being
    read as confirmation.
    """
    hourly = sensitivity["hourly"]
    cells: dict[str, Any] = {}
    for threshold in HOURLY_GRID_THRESHOLDS_BP:
        for hold in HOURLY_GRID_HOLDS_H:
            row = hourly[f"bp{threshold:g}_h{hold}_both"]
            cells[f"bp{threshold:g}_h{hold}"] = {
                "n": row.get("n", 0),
                "net_mean_bp": row.get("net_mean_bp"),
                "net_median_bp": row.get("net_median_bp"),
                "positive_share": row.get("positive_share"),
                "positive_share_sign_p": row.get("positive_share_sign_p"),
            }
    _require_grid_cell(
        "horaria",
        HOURLY_THRESHOLD_BP,
        HOURLY_HOLD,
        HOURLY_GRID_THRESHOLDS_BP,
        HOURLY_GRID_HOLDS_H,
    )
    chosen = f"bp{HOURLY_THRESHOLD_BP:g}_h{HOURLY_HOLD}"
    positive = [key for key, row in cells.items() if (row["net_mean_bp"] or 0.0) > 0.0]
    positive_thresholds = [
        threshold
        for threshold in HOURLY_GRID_THRESHOLDS_BP
        if (cells[f"bp{threshold:g}_h{HOURLY_HOLD}"]["net_mean_bp"] or 0.0) > 0.0
    ]
    smallest_positive = min(positive_thresholds) if positive_thresholds else None
    monotone = True
    for hold in HOURLY_GRID_HOLDS_H:
        means = [
            cells[f"bp{threshold:g}_h{hold}"]["net_mean_bp"]
            for threshold in HOURLY_GRID_THRESHOLDS_BP
        ]
        if any(mean is None for mean in means) or any(
            left >= right for left, right in zip(means, means[1:], strict=False)
        ):
            monotone = False
            break
    extreme = f"bp{max(HOURLY_GRID_THRESHOLDS_BP):g}_h{HOURLY_HOLD}"
    full = primary_hourly["both"]["full"]
    holdout = primary_hourly["both"]["oos"]
    return {
        "status": HOURLY_STATUS,
        "confirmatory": False,
        "chosen_cell": chosen,
        "smallest_positive_threshold_bp": smallest_positive,
        "grid_thresholds_bp": list(HOURLY_GRID_THRESHOLDS_BP),
        "grid_holds_h": list(HOURLY_GRID_HOLDS_H),
        "cells_with_positive_mean": positive,
        "chosen_cell_stats": cells[chosen],
        "gradient_monotone": monotone,
        "highest_threshold_cell": {
            "cell": extreme,
            "definition": "mayor umbral de la grilla al horizonte reportado",
            **cells[extreme],
        },
        "holds": {
            "top5_net_sum_bp": full.get("top5_net_sum_bp"),
            "net_sum_bp": full.get("net_sum_bp"),
            "top5_exceeds_total": (
                full.get("top5_net_sum_bp") is not None
                and full.get("net_sum_bp") is not None
                and full["top5_net_sum_bp"] > full["net_sum_bp"]
            ),
            "full_net_median_bp": full.get("net_median_bp"),
            "holdout_n": holdout.get("n"),
            "holdout_net_mean_bp": holdout.get("net_mean_bp"),
            "holdout_net_median_bp": holdout.get("net_median_bp"),
            "holdout_positive_share": holdout.get("positive_share"),
            "high_side_n": primary_hourly["high"]["full"].get("n"),
        },
    }


def main() -> int:
    _require_grid_cell(
        "diaria", DAILY_Z, DAILY_HOLD, DAILY_GRID_THRESHOLDS_Z, DAILY_GRID_HOLDS_D
    )
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--lake", type=Path, default=Path("data/lake"))
    parser.add_argument("--config", type=Path, default=Path("config/costs.yaml"))
    parser.add_argument("--json", type=Path, help="Write the diagnostic JSON here.")
    args = parser.parse_args()

    cost = costs(args.config)
    items, quality = load_series(args.lake)
    daily = daily_panel(items)
    if not items or daily.empty:
        raise SystemExit("no hay series spot/perp suficientes en el lake")

    daily_base = daily_events(daily, threshold=DAILY_Z, hold=DAILY_HOLD, side="both")
    daily_high = daily_events(daily, threshold=DAILY_Z, hold=DAILY_HOLD, side="high")
    daily_low = daily_events(daily, threshold=DAILY_Z, hold=DAILY_HOLD, side="low")
    hourly_base = hourly_events(
        items, threshold=HOURLY_THRESHOLD_BP, hold=HOURLY_HOLD, side="both"
    )
    hourly_high = hourly_events(
        items, threshold=HOURLY_THRESHOLD_BP, hold=HOURLY_HOLD, side="high"
    )
    hourly_low = hourly_events(
        items, threshold=HOURLY_THRESHOLD_BP, hold=HOURLY_HOLD, side="low"
    )
    fixed_24 = hourly_events(
        items, threshold=HOURLY_THRESHOLD_BP, hold=BAND_MAX_HOURS, side="both"
    )
    band_base = hourly_band_events(items, side="both")
    band_high = hourly_band_events(items, side="high")
    band_low = hourly_band_events(items, side="low")

    sens = _sensitivity(daily, items, cost)
    primary_daily = _primary_block(daily_base, daily_high, daily_low, DAILY_STATUS, cost)
    primary_hourly = _primary_block(
        hourly_base, hourly_high, hourly_low, HOURLY_STATUS, cost
    )
    primary_band = _primary_block(band_base, band_high, band_low, BAND_STATUS, cost)
    fixed_75 = {
        f"h{hold}": _fixed_primary(
            items, FIXED_75_BP, hold, HOURLY_STATUS, cost
        )
        for hold in FIXED_75_HOLDS
    }
    band_75 = _primary_block(
        hourly_band_events(
            items, threshold=FIXED_75_BP, band_bp=BAND_BP, max_hours=BAND_MAX_HOURS
        ),
        hourly_band_events(
            items,
            threshold=FIXED_75_BP,
            band_bp=BAND_BP,
            max_hours=BAND_MAX_HOURS,
            side="high",
        ),
        hourly_band_events(
            items,
            threshold=FIXED_75_BP,
            band_bp=BAND_BP,
            max_hours=BAND_MAX_HOURS,
            side="low",
        ),
        BAND_STATUS,
        cost,
    )
    selection = hourly_selection(sens, primary_hourly)
    band_sensitivity = _band_sensitivity(items, cost)

    base: dict[str, Any] = {
        "mode": "paper",
        "live_enabled": False,
        "kind": "basis_tail_diagnostic",
        "preregistered": False,
        "confirmatory": False,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "scope": "basis only; no funding, borrow or carry",
        "design": {
            "daily": DAILY_STATUS,
            "hourly": HOURLY_STATUS,
            "hourly_band": BAND_STATUS,
            "periods": {
                "is": (
                    f"{START.date()} a {OOS_START.date() - pd.Timedelta(days=1)}; "
                    "también exploratorio, no un IS congelado"
                ),
                "oos": (
                    f"holdout retrospectivo {OOS_START.date()} a {END.date()}; "
                    "no es un OOS prospectivo"
                ),
            },
        },
        "window": {
            "start": str(START),
            "oos_start": str(OOS_START),
            "end": str(END),
        },
        "costs": cost,
        "source_sha256": _file_hash(_input_files(args.lake)),
        "config_sha256": _content_hash(args.config),
        "probe_sha256": _content_hash(Path(__file__)),
        "quality": quality,
        "data": {
            "symbols": len(items),
            "daily_rows": int(len(daily)),
            "hourly_rows": int(sum(len(item["frame"]) for item in items)),
            "daily_extreme_abs_bp": float(daily.basis_close_bp.abs().max()),
        },
        "rules": {
            "daily": {
                "lookback_days": DAILY_LOOKBACK,
                "min_observations": DAILY_MIN_OBS,
                "threshold_robust_z": DAILY_Z,
                "hold_days": DAILY_HOLD,
                "entry": "next daily close",
            },
            "hourly": {
                "threshold_abs_bp": HOURLY_THRESHOLD_BP,
                "hold_hours": HOURLY_HOLD,
                "entry": "next hourly open",
            },
            "hourly_band": {
                "threshold_abs_bp": HOURLY_THRESHOLD_BP,
                "band_abs_bp": BAND_BP,
                "max_hours": BAND_MAX_HOURS,
                "entry": "next hourly open",
                "exit": (
                    "next open after the first close inside the band, "
                    "or the max-hours open"
                ),
            },
        },
        "primary": {
            "daily": primary_daily,
            "hourly": primary_hourly,
            "hourly_band": primary_band,
        },
        "band_exit": {
            "status": BAND_STATUS,
            "confirmatory": False,
            "band_bp": BAND_BP,
            "max_hours": BAND_MAX_HOURS,
            "grid_band_bp": list(BAND_GRID_BP),
            "grid_max_hours": list(BAND_GRID_MAX_H),
            "hold_hours": {
                "full": _hold_stats(
                    _period_events(band_base, START, END), BAND_MAX_HOURS
                ),
                "oos": _hold_stats(
                    _period_events(band_base, OOS_START, END), BAND_MAX_HOURS
                ),
            },
        },
        "band_vs_fixed": {
            "hold_hours": BAND_MAX_HOURS,
            "fixed_24h": _periods(fixed_24, cost["cost_base_bp"]),
            "band_entries": _paired_outcomes(items, band_base),
            "fixed_entries": _paired_outcomes(items, fixed_24),
        },
        "fixed_75": fixed_75,
        "band_75": band_75,
        "band_selection": _band_selection(band_sensitivity),
        "band_sensitivity": band_sensitivity,
        "band_threshold_sensitivity": _band_threshold_sensitivity(items, cost),
        "hourly_selection": selection,
        "events": {
            "daily_both": _records(daily_base),
            "hourly_both": _records(hourly_base),
            "hourly_band_both": _records(band_base),
        },
        "sensitivity": sens,
    }
    digest = hashlib.sha256(json.dumps(base, sort_keys=True).encode()).hexdigest()
    payload = {**base, "run_id": f"basis-tail-{digest[:12]}"}

    if args.json:
        args.json.parent.mkdir(parents=True, exist_ok=True)
        args.json.write_text(
            json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
        )

    print("Calidad")
    print(json.dumps(quality, indent=2, ensure_ascii=False))
    print("\nReglas evaluadas (ninguna pre-registrada)")
    for name in ("daily", "hourly", "hourly_band"):
        print(f"\n{name} [{payload['design'][name]}]")
        for side in ("both", "high", "low"):
            print(side, json.dumps(payload["primary"][name][side]["full"], ensure_ascii=False))
    print("\nSensibilidad (neto medio, pb)")
    for family in ("daily", "hourly"):
        print(family)
        for label, row in payload["sensitivity"][family].items():
            print(f"  {label}: n={row.get('n', 0)} net_mean={row.get('net_mean_bp')}")
    print("\nBanda por umbral de entrada (holdout)")
    for label, row in payload["band_threshold_sensitivity"].items():
        oos = row["oos"]
        print(f"  {label}: n={oos.get('n', 0)} median={oos.get('net_median_bp')}")
    print("\nBanda (neto medio / mediano, pb)")
    for label, row in payload["band_sensitivity"].items():
        full = row["full"]
        oos = row["oos"]
        print(
            f"  {label}: n={full.get('n', 0)} mean={full.get('net_mean_bp')} "
            f"median={full.get('net_median_bp')} oos_median={oos.get('net_median_bp')}"
        )
    if args.json:
        print(f"\nEvidencia: {args.json}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

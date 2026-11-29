#!/usr/bin/env python
"""Read-only probe for spot/perp basis and funding carry.

It never downloads data, writes to the lake, or places orders. It measures the
coverage limits and the descriptive economics used in
``docs/decisions/basis-carry-2026-11-29.md``. This is a diagnostic, not a
backtest: it does not select symbols or tune thresholds.

Entry is the 08:00 UTC close for every symbol. Funding is credited only when the
payment timestamp is strictly after entry, so a 4 h contract does not earn the
04:00 payment it was not holding. Costs come from ``config/costs.yaml`` and use
the configured slippage floor for every fill; the probe has no ADV model.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd
import yaml


def _ann_pct(rates: pd.Series, days: float) -> float:
    if days <= 0 or rates.empty:
        return float("nan")
    return float((np.prod(1.0 + rates.to_numpy()) ** (365.0 / days) - 1.0) * 100.0)


def _file_hash(paths: list[Path]) -> str:
    digest = hashlib.sha256()
    for path in sorted(paths):
        digest.update(str(path).encode())
        digest.update(path.read_bytes())
    return digest.hexdigest()


def _content_hash(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _input_files(lake: Path) -> list[Path]:
    files: list[Path] = []
    for venue, kind in (("okx", "spot"), ("okx", "perp"), ("gate", "perp")):
        root = lake / venue / kind
        if not root.is_dir():
            continue
        files.extend(root.glob("*/1h.parquet"))
        files.extend(root.glob("*/funding.parquet"))
    return files


def _costs(path: Path) -> dict[str, float]:
    payload = yaml.safe_load(path.read_text(encoding="utf-8"))
    fees = payload["fees"]["okx"]
    base_fee_bp = 2.0 * float(fees["spot"]["taker"]) * 1e4 + 2.0 * float(fees["perp"]["taker"]) * 1e4
    slip = payload["slippage"]
    floor = float(slip["floor_bps"])
    base_cost_bp = base_fee_bp + 4.0 * floor
    stress_cost_bp = base_fee_bp + 4.0 * floor * float(slip["stress_multiplier"])
    return {
        "fees_bp": base_fee_bp,
        "slippage_floor_bp": floor,
        "cost_base_bp": base_cost_bp,
        "cost_stress_bp": stress_cost_bp,
    }


def funding_table(lake: Path) -> pd.DataFrame:
    rows = []
    for folder in sorted((lake / "okx" / "perp").iterdir()):
        path = folder / "funding.parquet"
        if not path.is_file():
            continue
        frame = pd.read_parquet(path).sort_values("funding_ts")
        frame["ts"] = pd.to_datetime(frame["funding_ts"], unit="ms", utc=True)
        deltas = np.diff(frame["funding_ts"].to_numpy()) / 3_600_000.0
        interval = float(np.median(deltas)) if len(deltas) else float("nan")
        days = (frame.ts.iloc[-1] - frame.ts.iloc[0]).total_seconds() / 86_400.0
        rates = frame.rate
        rows.append(
            {
                "symbol": folder.name,
                "payments": len(frame),
                "first": str(frame.ts.iloc[0]),
                "last": str(frame.ts.iloc[-1]),
                "days": days,
                "interval_h": interval,
                "mean_bp": float(rates.mean() * 1e4),
                "median_bp": float(rates.median() * 1e4),
                "positive_share": float((rates > 0).mean()),
                "annualized_pct": _ann_pct(rates, days),
            }
        )
    return pd.DataFrame(rows)


def basis_table(lake: Path) -> tuple[pd.DataFrame, pd.Series]:
    rows = []
    pooled: list[pd.Series] = []
    for folder in sorted((lake / "okx" / "perp").iterdir()):
        spot_path = lake / "okx" / "spot" / folder.name / "1h.parquet"
        perp_path = folder / "1h.parquet"
        if not spot_path.is_file() or not perp_path.is_file():
            continue
        spot = pd.read_parquet(spot_path)[["open_ts", "close"]].rename(columns={"close": "spot"})
        perp = pd.read_parquet(perp_path)[["open_ts", "close"]].rename(columns={"close": "perp"})
        merged = spot.merge(perp, on="open_ts")
        merged = merged[(merged.spot > 0) & (merged.perp > 0)].copy()
        merged["ts"] = pd.to_datetime(merged.open_ts, unit="ms", utc=True)
        daily = merged[merged.ts.dt.hour == 0].copy()
        if len(daily) < 10:
            continue
        basis = (daily.perp / daily.spot - 1.0) * 1e4
        pooled.append(basis)
        ar1 = float(np.corrcoef(basis.to_numpy()[:-1], basis.to_numpy()[1:])[0, 1])
        half_life = float(-np.log(2.0) / np.log(ar1)) if 0 < ar1 < 1 else float("nan")
        rows.append(
            {
                "symbol": folder.name,
                "days": len(daily),
                "mean_bp": float(basis.mean()),
                "median_bp": float(basis.median()),
                "std_bp": float(basis.std()),
                "abs_mean_bp": float(basis.abs().mean()),
                "positive_share": float((basis > 0).mean()),
                "half_life_days": half_life,
            }
        )
    all_basis = pd.concat(pooled, ignore_index=True) if pooled else pd.Series(dtype=float)
    return pd.DataFrame(rows), all_basis


def _carry_row(
    symbol: str,
    spot: pd.DataFrame,
    perp: pd.DataFrame,
    funding: pd.DataFrame,
    start: pd.Timestamp,
    end: pd.Timestamp,
    costs: dict[str, float],
) -> dict[str, float | int | str] | None:
    merged = spot.merge(perp, on="open_ts")
    merged["ts"] = pd.to_datetime(merged.open_ts, unit="ms", utc=True)
    window = merged[(merged.ts >= start) & (merged.ts < end)].copy()
    if len(window) < 2:
        return None
    window["basis_bp"] = (window.perp / window.spot - 1.0) * 1e4
    funding = funding.copy()
    funding["ts"] = pd.to_datetime(funding.funding_ts, unit="ms", utc=True)
    # Strictly after entry: a payment at 08:00 is not earned by a position
    # that is opened at the 08:00 close, and the 04:00 payment is excluded.
    paid = funding[(funding.ts > start) & (funding.ts < end)]
    basis_pct = float(window.basis_bp.iloc[0] - window.basis_bp.iloc[-1]) / 1e4 * 100.0
    funding_pct = float(paid.rate.sum()) * 100.0
    gross = basis_pct + funding_pct
    return {
        "symbol": symbol,
        "basis_pct": basis_pct,
        "funding_pct": funding_pct,
        "gross_pct": gross,
        "net_base_pct": gross - costs["cost_base_bp"] / 1e2,
        "net_stress_pct": gross - costs["cost_stress_bp"] / 1e2,
        "funding_payments": len(paid),
    }


def carry_table(
    lake: Path, start: pd.Timestamp, end: pd.Timestamp, costs: dict[str, float]
) -> pd.DataFrame:
    rows = []
    for folder in sorted((lake / "okx" / "perp").iterdir()):
        funding_path = folder / "funding.parquet"
        spot_path = lake / "okx" / "spot" / folder.name / "1h.parquet"
        perp_path = folder / "1h.parquet"
        if not funding_path.is_file() or not spot_path.is_file() or not perp_path.is_file():
            continue
        spot = pd.read_parquet(spot_path)[["open_ts", "close"]].rename(columns={"close": "spot"})
        perp = pd.read_parquet(perp_path)[["open_ts", "close"]].rename(columns={"close": "perp"})
        funding = pd.read_parquet(funding_path)
        row = _carry_row(folder.name, spot, perp, funding, start, end, costs)
        if row is not None:
            rows.append(row)
    return pd.DataFrame(rows)


def _summary(frame: pd.DataFrame, columns: list[str]) -> dict[str, dict[str, float]]:
    result = {}
    for column in columns:
        series = frame[column]
        result[column] = {
            "mean": float(series.mean()),
            "median": float(series.median()),
            "min": float(series.min()),
            "max": float(series.max()),
            "positive": int((series > 0).sum()),
            "n": int(len(series)),
        }
    return result


def _pooled_summary(series: pd.Series) -> dict[str, float]:
    return {
        "mean": float(series.mean()),
        "median": float(series.median()),
        "std": float(series.std()),
        "abs_mean": float(series.abs().mean()),
        "positive_share": float((series > 0).mean()),
        "n": int(len(series)),
    }


def _coverage_counts(
    start: pd.Timestamp, length_days: int, fstart: pd.Timestamp, fend: pd.Timestamp
) -> dict[str, int]:
    full = partial = none = 0
    for i in range(41):
        is_start = start + pd.Timedelta(i * 30, unit="D")
        is_end = is_start + pd.Timedelta(length_days, unit="D")
        if is_start >= fstart and is_end <= fend:
            full += 1
        elif is_end > fstart and is_start < fend:
            partial += 1
        else:
            none += 1
    return {"full": full, "partial": partial, "none": none}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--lake", type=Path, default=Path("data/lake"))
    parser.add_argument("--config", type=Path, default=Path("config/costs.yaml"))
    parser.add_argument("--prereg", type=Path, default=Path("docs/preregistration-basis-carry.md"))
    parser.add_argument("--start", default="2026-08-31T08:00:00Z")
    parser.add_argument("--end", default="2026-11-28T16:00:00Z")
    parser.add_argument("--json", type=Path, help="Write the diagnostic JSON here.")
    args = parser.parse_args()

    start = pd.Timestamp(args.start)
    end = pd.Timestamp(args.end)
    costs = _costs(args.config)
    funding = funding_table(args.lake)
    basis, pooled_basis = basis_table(args.lake)
    carry = carry_table(args.lake, start, end, costs)
    funding_start = pd.Timestamp("2026-08-31T04:00:00Z")
    funding_end = pd.Timestamp("2026-11-28T16:00:00Z")
    base = {
        "mode": "paper",
        "live_enabled": False,
        "kind": "basis_carry_diagnostic",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "window": {
            "start": str(start),
            "end": str(end),
            "end_exclusive": True,
            "payments": "strictly_after_entry",
        },
        "costs": costs,
        "source_sha256": _file_hash(_input_files(args.lake)),
        "config_sha256": _content_hash(args.config),
        "preregistration_sha256": _content_hash(args.prereg) if args.prereg.is_file() else None,
        "funding": funding.to_dict(orient="records"),
        "funding_summary": {
            "symbols": int(len(funding)),
            "days_8h": float(funding.loc[funding.interval_h > 6, "days"].min()),
            "interval_8h": int((funding.interval_h > 6).sum()),
            "interval_4h": int((funding.interval_h <= 6).sum()),
        },
        "coverage": {
            "is": _coverage_counts(
                pd.Timestamp("2023-01-01", tz="UTC"), 180, funding_start, funding_end
            ),
            "oos": _coverage_counts(
                pd.Timestamp("2023-07-01", tz="UTC"), 30, funding_start, funding_end
            ),
        },
        "basis": basis.to_dict(orient="records"),
        "basis_summary": _summary(
            basis, ["mean_bp", "median_bp", "std_bp", "abs_mean_bp", "half_life_days"]
        ),
        "basis_pooled": _pooled_summary(pooled_basis),
        "carry": carry.to_dict(orient="records"),
        "carry_summary": _summary(
            carry, ["basis_pct", "funding_pct", "gross_pct", "net_base_pct", "net_stress_pct"]
        ),
    }
    digest = hashlib.sha256(json.dumps(base, sort_keys=True).encode()).hexdigest()
    payload = {**base, "run_id": f"basis-probe-{digest[:12]}"}

    if args.json:
        args.json.parent.mkdir(parents=True, exist_ok=True)
        args.json.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    print("Cobertura de funding")
    print(funding.to_string(index=False))
    print("\nBasis diario")
    print(basis.to_string(index=False))
    print("\nCarry descriptivo (long spot / short perp)")
    print(carry.to_string(index=False))
    print("\nResumen")
    print(json.dumps({"basis_pooled": payload["basis_pooled"], "carry": payload["carry_summary"]}, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

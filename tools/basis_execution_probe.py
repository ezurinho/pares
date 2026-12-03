#!/usr/bin/env python
"""Read-only execution review for 50-300 bp basis dislocations.

The tail study showed a negative result but left open whether the observed
dislocations are executable. This probe answers only the execution question:

* joins the canonical tail events with local OKX 1 h quote volume;
* measures the spot leg against the perp leg (volume, ADV, tick size);
* applies the project's slippage model per leg, with that leg's ADV, instead of
  the flat 1 bp/fill floor;
* reports participation for the project's size and larger notionals.

It does **not** evaluate carry or generate orders. It never downloads data,
writes to the lake or places orders. There is no order book, quote or trade
print in the lake, so the volume numbers are a liquidity proxy, not a measured
fill cost.

Method
------
* Events are the canonical ``hourly_both`` records in the tail evidence, with
  ``50 <= |entry basis| <= 300`` bp. This is the combined both-side series; it
  is not the high-only rule (which has its own events in the tail study).
* Entry-hour quote volume is the bar that opens at the event entry timestamp.
  Its percentile is retrospective within the symbol's full 1 h history.
* ADV is trailing 30 calendar days, requiring 25 complete UTC days with at
  least 20 bars; the sum is divided by 30, so missing days count as zero. No
  ADV is imputed: events without 25 complete days are marked unmeasured and
  excluded from the model summary.
* Slippage uses ``pares.backtest.costs.CostModel`` (alpha 0.15, floor 1 bp,
  cap 50 bp) per leg, with that leg's own ADV. Four taker fills: two spot and
  two perp. Fees are the configured OKX taker fees.
* Tick size is the current OKX USDT instrument snapshot. It is applied to the
  event-time price to express one tick in bp; the snapshot is not historical.
* Notionals stop at 100k. At 1M the 50 bp per-fill cap binds for almost every
  event, so that row adds no discrimination beyond 100k.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable

import numpy as np
import pandas as pd

from pares.backtest.costs import CostModel
from pares.config.loaders import AppConfig, load_config

sys.path.insert(0, str(Path(__file__).resolve().parent))
from basis_execution_data import (  # noqa: E402
    ADV_DAYS,
    MAX_ENTRY_BP,
    MIN_ADV_DAYS,
    MIN_BARS_PER_DAY,
    MIN_ENTRY_BP,
    audit_data_gaps,
    load_bars,
    load_events,
    load_tick_sizes,
    trailing_adv,
    utc_timestamp as _utc_timestamp,
)
from probe_common import code_hash, content_hash, file_hash  # noqa: E402

DEFAULT_NOTIONALS = (2_000.0, 25_000.0, 100_000.0)
DISCARD_DETAILS_LIMIT = 20
SIDES = ("high", "low")


def _stats(values: Iterable[Any]) -> dict[str, Any]:
    numbers = [
        float(value)
        for value in values
        if value is not None and math.isfinite(float(value))
    ]
    if not numbers:
        return {"n": 0}
    array = np.asarray(numbers, dtype=float)
    return {
        "n": len(numbers),
        "median": float(np.median(array)),
        "p25": float(np.quantile(array, 0.25)),
        "p75": float(np.quantile(array, 0.75)),
        "p90": float(np.quantile(array, 0.90)),
        "min": float(array.min()),
        "max": float(array.max()),
    }


def _share(values: Iterable[Any], predicate: Any) -> float | None:
    items = [value for value in values if value is not None]
    if not items:
        return None
    return float(sum(1 for value in items if predicate(value)) / len(items))


def side_of(event: dict[str, Any]) -> str:
    direction = event.get("direction")
    if direction == "short_basis":
        return "high"
    if direction == "long_basis":
        return "low"
    raise ValueError(f"unknown basis direction: {direction!r}")


def tick_bps(tick_size: float | None, price: float | None) -> float | None:
    """One tick in basis points at the given price."""
    if tick_size is None or price is None:
        return None
    if tick_size <= 0 or price <= 0:
        return None
    return float(tick_size / price * 1e4)


def slippage_bps(model: CostModel, notional_usd: float, adv_usd: float | None) -> float | None:
    if adv_usd is None or adv_usd <= 0:
        return None
    return float(model.slippage_bps(notional_usd=notional_usd, adv_usd=adv_usd))


def cost_terms(cfg: AppConfig) -> tuple[float, float, float]:
    """Round-trip fees, floor slippage and the project's per-leg notional."""
    spot_fee_bp = cfg.costs.fees.okx.spot.taker * 1e4
    perp_fee_bp = cfg.costs.fees.okx.perp.taker * 1e4
    fees_bp = 2.0 * spot_fee_bp + 2.0 * perp_fee_bp
    floor_total_bp = 4.0 * cfg.costs.slippage.floor_bps
    project_notional = cfg.settings.capital_usd * cfg.strategy.risk.per_pair_gross_pct
    return fees_bp, floor_total_bp, project_notional


def _volume_percentile(frame: pd.DataFrame, volume: float) -> float:
    return float((frame["volume_quote"] <= volume).mean())


def _participation_stats(rows: list[dict[str, Any]], notional: float) -> dict[str, Any]:
    key = str(int(notional))
    spot = [row["participation"][key]["spot"] for row in rows]
    perp = [row["participation"][key]["perp"] for row in rows]
    bottleneck = [row["participation"][key]["bottleneck"] for row in rows]
    return {
        "spot": _stats(spot),
        "perp": _stats(perp),
        "bottleneck": _stats(bottleneck),
        "share_over_1pct": _share(bottleneck, lambda value: value > 0.01),
        "share_over_5pct": _share(bottleneck, lambda value: value > 0.05),
        "share_over_10pct": _share(bottleneck, lambda value: value > 0.10),
        "share_over_50pct": _share(bottleneck, lambda value: value > 0.50),
        "share_over_100pct": _share(bottleneck, lambda value: value > 1.00),
    }


def summarize_liquidity(
    rows: list[dict[str, Any]],
    notionals: Iterable[float],
    *,
    min_adv_usd: float,
    project_notional: float,
) -> dict[str, Any]:
    measured = [row for row in rows if row["adv_measured"]]
    spot_stats = _stats(row["spot_volume_quote"] for row in rows)
    perp_stats = _stats(row["perp_volume_quote"] for row in rows)
    measured_spot_stats = _stats(row["spot_adv_usd"] for row in measured)
    measured_perp_stats = _stats(row["perp_adv_usd"] for row in measured)
    spot_median = spot_stats.get("median")
    perp_median = perp_stats.get("median")
    measured_spot_median = measured_spot_stats.get("median")
    measured_perp_median = measured_perp_stats.get("median")
    return {
        "events": len(rows),
        "high": sum(1 for row in rows if row["side"] == "high"),
        "low": sum(1 for row in rows if row["side"] == "low"),
        "median_spot_volume_quote": spot_median,
        "median_perp_volume_quote": perp_median,
        "median_spot_share_of_perp_by_event": _stats(
            row["spot_share_of_perp"] for row in rows
        ).get("median"),
        "spot_share_of_perp_ratio_of_medians": (
            spot_median / perp_median if spot_median is not None and perp_median else None
        ),
        "spot_thinner_share": _share(
            rows, lambda row: row["spot_volume_quote"] < row["perp_volume_quote"]
        ),
        "median_spot_volume_percentile": _stats(
            row["spot_volume_percentile"] for row in rows
        ).get("median"),
        "median_perp_volume_percentile": _stats(
            row["perp_volume_percentile"] for row in rows
        ).get("median"),
        "median_measured_spot_adv_usd": measured_spot_median,
        "median_measured_perp_adv_usd": measured_perp_median,
        "median_measured_spot_share_of_perp_by_event": _stats(
            row["spot_adv_usd"] / row["perp_adv_usd"]
            for row in measured
            if row["perp_adv_usd"]
        ).get("median"),
        "measured_spot_share_of_perp_ratio_of_medians": (
            measured_spot_median / measured_perp_median
            if measured_spot_median is not None and measured_perp_median
            else None
        ),
        "share_measured_perp_adv_below_floor": _share(
            measured,
            lambda row: row["perp_adv_usd"] is not None
            and row["perp_adv_usd"] < min_adv_usd,
        ),
        "median_capacity_1pct_usd": _stats(
            row["capacity_1pct_usd"] for row in rows
        ).get("median"),
        "capacity_1pct_below_project_notional": sum(
            1 for row in rows if row["capacity_1pct_usd"] < project_notional
        ),
        "tick_gt_floor_share": _share(rows, lambda row: bool(row["tick_gt_floor"])),
        "spot_tick_bp": _stats(row["spot_tick_bp"] for row in rows),
        "participation": {
            str(int(notional)): _participation_stats(rows, notional)
            for notional in notionals
        },
    }


def summarize_model(
    rows: list[dict[str, Any]],
    notional: float,
    *,
    fees_bp: float,
    floor_total_bp: float,
) -> dict[str, Any]:
    measured = [row for row in rows if row["adv_measured"]]
    key = str(int(notional))
    slippage = [row["model"][key]["slip_total_bp"] for row in measured]
    cost = [row["model"][key]["cost_bp"] for row in measured]
    net = [row["model"][key]["net_bp"] for row in measured]
    base_net = [row["gross_bp"] - fees_bp - floor_total_bp for row in measured]
    flips = sum(
        1
        for base, model_net in zip(base_net, net, strict=True)
        if base is not None and model_net is not None and base > 0 and model_net <= 0
    )
    positive_base = sum(1 for value in base_net if value > 0)
    return {
        "events": len(measured),
        "unmeasured": len(rows) - len(measured),
        "slippage_total_bp": _stats(slippage),
        "extra_over_floor_bp": _stats(
            value - floor_total_bp for value in slippage if value is not None
        ),
        "share_slippage_above_floor": _share(
            slippage, lambda value: value > floor_total_bp
        ),
        "cost_bp": _stats(cost),
        "net_bp": _stats(net),
        "flips_from_positive_floor_net": flips,
        "positive_floor_net": positive_base,
    }


def summarize(
    rows: list[dict[str, Any]],
    notionals: Iterable[float],
    *,
    fees_bp: float,
    floor_total_bp: float,
    min_adv_usd: float,
    project_notional: float,
) -> dict[str, Any]:
    notionals = tuple(notionals)
    return {
        "liquidity": summarize_liquidity(
            rows,
            notionals,
            min_adv_usd=min_adv_usd,
            project_notional=project_notional,
        ),
        "model": {
            str(int(notional)): summarize_model(
                rows,
                notional,
                fees_bp=fees_bp,
                floor_total_bp=floor_total_bp,
            )
            for notional in notionals
        },
    }


def build_event_rows(
    events: list[dict[str, Any]],
    bars: dict[tuple[str, str], pd.DataFrame],
    ticks: dict[tuple[str, str], float],
    model: CostModel,
    cfg: AppConfig,
    *,
    notionals: Iterable[float],
    diagnostics: dict[str, int] | None = None,
    discard_details: list[dict[str, Any]] | None = None,
) -> list[dict[str, Any]]:
    notionals = tuple(notionals)
    fees_bp, _, _ = cost_terms(cfg)
    floor_bp = cfg.costs.slippage.floor_bps
    rows: list[dict[str, Any]] = []
    counts = diagnostics if diagnostics is not None else {}
    counts["input"] = len(events)

    def discard(reason: str, event: dict[str, Any]) -> None:
        counts[reason] = counts.get(reason, 0) + 1
        if (
            discard_details is not None
            and len(discard_details) < DISCARD_DETAILS_LIMIT
        ):
            discard_details.append(
                {
                    "symbol": event.get("symbol"),
                    "entry": event.get("entry"),
                    "reason": reason,
                }
            )

    for event in events:
        symbol = event.get("symbol")
        if not symbol:
            discard("missing_symbol", event)
            continue
        symbol = str(symbol)
        try:
            timestamp = _utc_timestamp(event["entry"])
            entry_basis_bp = float(event["entry_basis_bp"])
            gross_bp = float(event["gross_bp"])
        except (KeyError, TypeError, ValueError):
            discard("invalid_event_fields", event)
            continue
        try:
            side = side_of(event)
        except ValueError:
            discard("invalid_direction", event)
            continue
        spot = bars.get(("spot", symbol))
        perp = bars.get(("perp", symbol))
        if spot is None or perp is None:
            discard("missing_leg", event)
            continue
        spot_row = spot.loc[spot["ts"] == timestamp]
        perp_row = perp.loc[perp["ts"] == timestamp]
        if spot_row.empty or perp_row.empty:
            discard("missing_bar", event)
            continue
        spot_bar = spot_row.iloc[0]
        perp_bar = perp_row.iloc[0]
        spot_volume = float(spot_bar["volume_quote"])
        perp_volume = float(perp_bar["volume_quote"])
        spot_price = float(spot_bar["open"])
        perp_price = float(perp_bar["open"])
        if not all(
            math.isfinite(value) and value > 0
            for value in (spot_volume, perp_volume, spot_price, perp_price)
        ):
            discard("non_finite_bar", event)
            continue
        spot_adv, spot_days = trailing_adv(spot, timestamp)
        perp_adv, perp_days = trailing_adv(perp, timestamp)
        spot_tick_bp = tick_bps(ticks.get(("spot", symbol)), spot_price)
        perp_tick_bp = tick_bps(ticks.get(("perp", symbol)), perp_price)
        row: dict[str, Any] = {
            "symbol": symbol,
            "side": side,
            "entry": str(timestamp),
            "exit": str(event.get("exit")),
            "entry_basis_bp": entry_basis_bp,
            "gross_bp": gross_bp,
            "spot_volume_quote": spot_volume,
            "perp_volume_quote": perp_volume,
            "spot_share_of_perp": spot_volume / perp_volume if perp_volume else None,
            "spot_volume_percentile": _volume_percentile(spot, spot_volume),
            "perp_volume_percentile": _volume_percentile(perp, perp_volume),
            "spot_adv_usd": spot_adv,
            "perp_adv_usd": perp_adv,
            "spot_adv_days": spot_days,
            "perp_adv_days": perp_days,
            "adv_measured": spot_adv is not None and perp_adv is not None,
            "spot_tick": ticks.get(("spot", symbol)),
            "perp_tick": ticks.get(("perp", symbol)),
            "spot_tick_bp": spot_tick_bp,
            "perp_tick_bp": perp_tick_bp,
            "tick_gt_floor": bool(
                (spot_tick_bp is not None and spot_tick_bp > floor_bp)
                or (perp_tick_bp is not None and perp_tick_bp > floor_bp)
            ),
            "capacity_1pct_usd": 0.01 * min(spot_volume, perp_volume),
            "model": {},
            "participation": {},
        }
        for notional in notionals:
            key = str(int(notional))
            spot_slip = slippage_bps(model, notional, spot_adv)
            perp_slip = slippage_bps(model, notional, perp_adv)
            if spot_slip is None or perp_slip is None:
                row["model"][key] = {
                    "slip_spot_bp": None,
                    "slip_perp_bp": None,
                    "slip_total_bp": None,
                    "cost_bp": None,
                    "net_bp": None,
                }
            else:
                total = 2.0 * spot_slip + 2.0 * perp_slip
                row["model"][key] = {
                    "slip_spot_bp": spot_slip,
                    "slip_perp_bp": perp_slip,
                    "slip_total_bp": total,
                    "cost_bp": fees_bp + total,
                    "net_bp": gross_bp - (fees_bp + total),
                }
            bottleneck = min(spot_volume, perp_volume)
            row["participation"][key] = {
                "spot": notional / spot_volume if spot_volume else None,
                "perp": notional / perp_volume if perp_volume else None,
                "bottleneck": notional / bottleneck if bottleneck else None,
            }
        rows.append(row)
    counts["included"] = len(rows)
    counts["discarded"] = counts["input"] - len(rows)
    return rows


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--lake", type=Path, default=Path("data/lake"))
    parser.add_argument("--config", type=Path, default=Path("config"))
    parser.add_argument(
        "--tail-evidence",
        type=Path,
        default=Path("docs/evidence/basis-tails-2026-11-29.json"),
    )
    parser.add_argument(
        "--instruments",
        type=Path,
        default=Path("data/universe"),
    )
    parser.add_argument("--json", type=Path)
    args = parser.parse_args()

    cfg = load_config(args.config)
    if cfg.settings.live_enabled:
        raise SystemExit("execution probe is paper-only")
    model = CostModel.from_config(cfg.costs)
    fees_bp, floor_total_bp, project_notional = cost_terms(cfg)
    min_adv_usd = cfg.universe.universe_filters.min_adv_usd
    notionals = tuple(sorted({*DEFAULT_NOTIONALS, project_notional}))
    ticks, instrument_path = load_tick_sizes(args.instruments)
    events = load_events(args.tail_evidence)
    symbols = sorted({str(event["symbol"]) for event in events if event.get("symbol")})
    bars = load_bars(args.lake, symbols)
    event_diagnostics: dict[str, int] = {}
    discard_details: list[dict[str, Any]] = []
    rows = build_event_rows(
        events,
        bars,
        ticks,
        model,
        cfg,
        notionals=notionals,
        diagnostics=event_diagnostics,
        discard_details=discard_details,
    )
    if not rows:
        raise SystemExit(
            "no events with both legs in the lake; "
            f"diagnostics={event_diagnostics} details={discard_details}"
        )

    summary = {
        side: summarize(
            [row for row in rows if side == "all" or row["side"] == side],
            notionals,
            fees_bp=fees_bp,
            floor_total_bp=floor_total_bp,
            min_adv_usd=min_adv_usd,
            project_notional=project_notional,
        )
        for side in ("all", *SIDES)
    }
    floor_bp = cfg.costs.slippage.floor_bps
    measured_below_floor = sum(
        1
        for row in rows
        if row["adv_measured"]
        and row["perp_adv_usd"] is not None
        and row["perp_adv_usd"] < min_adv_usd
    )
    unmeasured = sum(1 for row in rows if not row["adv_measured"])
    payload: dict[str, Any] = {
        "mode": "paper",
        "live_enabled": False,
        "kind": "basis_execution_diagnostic",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "scope": "liquidity/execution only; no funding, borrow or carry",
        "window": {
            "event_filter_bp": [MIN_ENTRY_BP, MAX_ENTRY_BP],
            "adv_days": ADV_DAYS,
            "min_adv_days": MIN_ADV_DAYS,
            "min_bars_per_day": MIN_BARS_PER_DAY,
        },
        "costs": {
            "spot_taker_bp": cfg.costs.fees.okx.spot.taker * 1e4,
            "perp_taker_bp": cfg.costs.fees.okx.perp.taker * 1e4,
            "fees_bp": fees_bp,
            "slippage_alpha": cfg.costs.slippage.alpha,
            "slippage_floor_bp": floor_bp,
            "slippage_cap_bp": cfg.costs.slippage.cap_bps,
            "floor_total_bp": floor_total_bp,
            "project_notional_usd": project_notional,
        },
        "universe_filter": {
            "min_adv_usd": min_adv_usd,
            "adv_days": cfg.universe.universe_filters.adv_days,
            "min_adv_days": cfg.universe.universe_filters.min_adv_days,
            "note": (
                "el probe de colas no aplica el filtro por ventana del walk-forward; "
                "los eventos medidos bajo el umbral y los que no tienen historia "
                "suficiente no habrían pasado un filtro trailing de 25 M, no el "
                "filtro por ventana"
            ),
        },
        "events": {
            "source": str(args.tail_evidence),
            "n": len(rows),
            "high": summary["all"]["liquidity"]["high"],
            "low": summary["all"]["liquidity"]["low"],
            "filter": "50 <= |entry basis| <= 300 bp; hourly_both events",
            "unmeasured_adv": unmeasured,
            "below_adv_floor_measured": measured_below_floor,
            "not_passing_adv_proxy": measured_below_floor + unmeasured,
            "diagnostics": event_diagnostics,
            "discard_details": discard_details,
            "discard_details_limit": DISCARD_DETAILS_LIMIT,
            "discard_details_truncated": (
                event_diagnostics.get("discarded", 0) > len(discard_details)
            ),
            "note": (
                "serie both-side; no es la regla high-only. La tabla high-only "
                "del estudio tiene 5 eventos full y 3 OOS (AVAX/DOGE/XRP)"
            ),
        },
        "liquidity": {
            side: summary[side]["liquidity"] for side in ("all", *SIDES)
        },
        "model": {
            "notionals_usd": list(notionals),
            **{side: summary[side]["model"] for side in ("all", *SIDES)},
        },
        "data_gaps": audit_data_gaps(args.lake),
        "method": {
            "volume_proxy": (
                "quote volume is total traded notional, not resting depth; "
                "1% capacity is an upper bound; participation uses the full "
                "hour, is ex post and includes flow after the open"
            ),
            "adv": (
                "trailing 30 calendar days, 25 complete UTC days, 20 bars/day, "
                "sum divided by 30; no imputation"
            ),
            "slippage": (
                "project CostModel per leg with that leg's ADV; two fills per "
                "leg; fee base 30 bp"
            ),
            "notionals": (
                "project size, 25k and 100k; 1M is omitted because the 50 bp "
                "per-fill cap binds for almost every event"
            ),
            "orderbook": (
                "local lake only; no L2, quotes, trade prints or 1m bars were "
                "found; no external provider was queried; the open is a print, "
                "not an executable quote"
            ),
            "missing": [
                "bid/ask spread",
                "order book depth",
                "trade prints",
                "1m bars",
                "borrow/funding for the low side",
                "legging/fill probability",
            ],
        },
        "source_sha256": file_hash(
            [*args.lake.glob("okx/*/*/*.parquet"), args.tail_evidence, instrument_path]
        ),
        "config_sha256": file_hash(
            [
                args.config / "settings.yaml",
                args.config / "universe.yaml",
                args.config / "costs.yaml",
                args.config / "strategy.yaml",
            ]
        ),
        "probe_sha256": content_hash(Path(__file__)),
        "code_sha256": code_hash(
            [
                Path(__file__),
                Path(__file__).with_name("basis_execution_data.py"),
                Path(__file__).with_name("probe_common.py"),
            ]
        ),
        "events_detail": rows,
    }
    digest = hashlib.sha256(
        json.dumps(payload, sort_keys=True, default=str).encode()
    ).hexdigest()
    payload["run_id"] = f"basis-exec-{digest[:12]}"
    if args.json:
        args.json.parent.mkdir(parents=True, exist_ok=True)
        args.json.write_text(
            json.dumps(payload, indent=2, ensure_ascii=False, default=str) + "\n",
            encoding="utf-8",
        )

    print("Eventos 50-300 pb")
    print(
        json.dumps(
            {
                key: payload["events"][key]
                for key in ("n", "high", "low", "unmeasured_adv", "diagnostics")
            },
            ensure_ascii=False,
        )
    )
    print("\nLiquidez por pata")
    for side in ("all", *SIDES):
        block = payload["liquidity"][side]
        print(
            side,
            "median_spot=%.0f median_perp=%.0f ratio=%s thinner=%s tick_gt_floor=%s"
            % (
                block["median_spot_volume_quote"] or 0,
                block["median_perp_volume_quote"] or 0,
                block["median_spot_share_of_perp_by_event"],
                block["spot_thinner_share"],
                block["tick_gt_floor_share"],
            ),
        )
    print("\nModelo por nociónal (medidos)")
    for notional in notionals:
        key = str(int(notional))
        block = payload["model"]["all"][key]
        print(
            f"  ${notional:,.0f}: n={block['events']} "
            f"slip_median={block['slippage_total_bp'].get('median')} "
            f">floor={block['share_slippage_above_floor']} "
            f"net_median={block['net_bp'].get('median')} "
            f"flips={block['flips_from_positive_floor_net']}"
        )
    print("\nDatos")
    print(json.dumps(payload["data_gaps"], ensure_ascii=False))
    if args.json:
        print(f"\nEvidencia: {args.json}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

"""Prospective shadow book for Pares (paper only).

The book records a frozen selection *before* its OOS outcome exists, then
settles it after the window closes. It never talks to a venue and never writes
an order. A settlement recomputes the same screen with the archived freeze and
uses the stored beta/mu/sigma, so a changed gate or a revised IS is reported as
a failed settlement instead of silently producing a new result.

Events are append-only JSONL. ``opened`` is written when the OOS has started but
has not finished; ``settled`` is added later. The ``book`` view folds events by
id.
"""

from __future__ import annotations

import json
import math
import os
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable

import numpy as np

from pares.backtest.costs import CostModel
from pares.backtest.walkforward import (
    HOUR_MS,
    EngineParams,
    MarketData,
    SimPair,
    WalkForwardPlan,
    WindowData,
    WindowPlan,
    _ar1_half_life_days,
    load_funding,
    load_market,
    prepare_windows,
    screen_params_from_config,
    simulate_window,
)
from pares.config.loaders import AppConfig
from pares.domain.money import from_micro, to_micro
from pares.evidence import (
    EvidenceError,
    load_freeze,
    resolve_archive,
    sha256_file,
    utc_now,
    verify_freeze,
    verify_freeze_git,
)
from pares.lake.reader import LakeReader
from pares.stats.screen import PairResult
from pares.universe import InstrumentSnapshot, load_latest_snapshot, load_snapshot

SHADOW_VERSION = 1
DEFAULT_SEED = 7


class ShadowError(RuntimeError):
    pass


# ---------------------------------------------------------------------------
# Small helpers
# ---------------------------------------------------------------------------


def _day(ts: int | None) -> str:
    if ts is None:
        return "-"
    return datetime.fromtimestamp(ts / 1000, timezone.utc).strftime("%Y-%m-%d")


def _timestamp(ts: int | None) -> str | None:
    if ts is None:
        return None
    return datetime.fromtimestamp(ts / 1000, timezone.utc).replace(
        microsecond=0
    ).isoformat()


def _finite(value: object) -> float | None:
    if isinstance(value, (int, float)) and math.isfinite(float(value)):
        return float(value)
    return None


def _number(value: object) -> Any:
    if isinstance(value, float):
        return value if math.isfinite(value) else None
    if isinstance(value, dict):
        return {key: _number(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_number(item) for item in value]
    return value


def _json_line(payload: object) -> str:
    return json.dumps(_number(payload), ensure_ascii=False, allow_nan=False) + "\n"


def _write_event(path: Path, event: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as handle:
        handle.write(_json_line(event))
        handle.flush()
        os.fsync(handle.fileno())


def read_shadow_events(path: Path | str) -> list[dict[str, Any]]:
    book = Path(path)
    if not book.is_file():
        return []
    events: list[dict[str, Any]] = []
    with book.open("r", encoding="utf-8") as handle:
        for line_number, line in enumerate(handle, start=1):
            stripped = line.strip()
            if not stripped:
                continue
            try:
                payload = json.loads(stripped)
            except json.JSONDecodeError as exc:
                raise ShadowError(
                    f"shadow book inválido en {book}:{line_number}: {exc}"
                ) from exc
            if not isinstance(payload, dict) or payload.get("event") not in {
                "opened",
                "settled",
            }:
                raise ShadowError(
                    f"evento shadow desconocido en {book}:{line_number}"
                )
            events.append(payload)
    return events


def fold_shadow(events: Iterable[dict[str, Any]]) -> list[dict[str, Any]]:
    """Fold append-only events into one record per shadow id."""

    records: dict[str, dict[str, Any]] = {}
    for event in events:
        shadow_id = event.get("id")
        if not isinstance(shadow_id, str) or not shadow_id:
            raise ShadowError("evento shadow sin id")
        if event["event"] == "opened":
            if shadow_id in records:
                raise ShadowError(f"shadow id abierto dos veces: {shadow_id}")
            records[shadow_id] = {
                "id": shadow_id,
                "status": "pending",
                "opened": event,
                "settled": None,
            }
        else:
            record = records.get(shadow_id)
            if record is None:
                raise ShadowError(f"settlement sin apertura: {shadow_id}")
            if record["settled"] is not None:
                raise ShadowError(f"shadow id liquidado dos veces: {shadow_id}")
            record["settled"] = event
            record["status"] = str(event.get("status") or "error")
    return list(records.values())


def _is_rehearsal(opened: dict[str, Any]) -> bool:
    # Legacy entries without an explicit prospective flag are quarantined too:
    # absence of proof is not proof of a clean cohort.
    return opened.get("prospective") is not True or opened.get("evidence_class") == "rehearsal"


def _totals(events: list[dict[str, Any]]) -> dict[str, Any]:
    results = [
        event.get("result")
        for event in events
        if isinstance(event.get("result"), dict)
    ]
    return {
        "completed": len(events),
        "trades": sum(int(result.get("trades") or 0) for result in results),
        "net_usd": round(sum(float(result.get("net_usd") or 0.0) for result in results), 6),
        "costs_usd": round(
            sum(float(result.get("costs_usd") or 0.0) for result in results), 6
        ),
    }


def shadow_book_payload(path: Path | str) -> dict[str, Any]:
    records = fold_shadow(read_shadow_events(path))
    prospective = [record for record in records if not _is_rehearsal(record["opened"])]
    rehearsals = [record for record in records if _is_rehearsal(record["opened"])]
    settled = [record["settled"] for record in prospective if record["settled"]]
    closed = [
        event
        for event in settled
        if event.get("status") in {"closed", "no_trades"}
    ]
    rehearsal_settled = [
        record["settled"] for record in rehearsals if record["settled"]
    ]
    rehearsal_closed = [
        event
        for event in rehearsal_settled
        if event.get("status") in {"closed", "no_trades"}
    ]
    clean_totals = _totals(closed)
    rehearsal_totals = _totals(rehearsal_closed)
    return {
        "version": SHADOW_VERSION,
        "generated_at": utc_now(),
        "summary": {
            "entries": len(records),
            "prospective_entries": len(prospective),
            "rehearsal_entries": len(rehearsals),
            "pending": sum(1 for record in records if record["status"] == "pending"),
            "settled": len(settled),
            "rehearsal_settled": len(rehearsal_settled),
            "completed": clean_totals["completed"],
            "errors": sum(
                1
                for event in settled
                if event.get("status") not in {"closed", "no_trades"}
            ),
            "trades": clean_totals["trades"],
            "net_usd": clean_totals["net_usd"],
            "costs_usd": clean_totals["costs_usd"],
            "rehearsal_completed": rehearsal_totals["completed"],
            "rehearsal_trades": rehearsal_totals["trades"],
            "rehearsal_net_usd": rehearsal_totals["net_usd"],
            "rehearsal_costs_usd": rehearsal_totals["costs_usd"],
        },
        "entries": records,
    }


# ---------------------------------------------------------------------------
# Selection and window setup
# ---------------------------------------------------------------------------


def _latest_close(
    reader: LakeReader, symbols: Iterable[str], *, venue: str, market: str
) -> int | None:
    available = [
        reader.last_bar_ts(venue=venue, market=market, symbol=symbol, timeframe="1h")
        for symbol in symbols
    ]
    closes = [ts + HOUR_MS for ts in available if ts is not None]
    return max(closes) if closes else None


def _snapshot_ref(cfg: AppConfig, snapshot: InstrumentSnapshot) -> dict[str, Any]:
    path = snapshot.path
    stored: str | None = None
    digest: str | None = None
    if path is not None:
        try:
            stored = str(path.resolve().relative_to(cfg.root.resolve()))
        except ValueError:
            stored = str(path.resolve())
        digest = sha256_file(path)
    return {
        "venue": snapshot.venue,
        "captured_ms": snapshot.captured_ms,
        "captured": _timestamp(snapshot.captured_ms),
        "path": stored,
        "sha256": digest,
    }


def _load_snapshot_ref(cfg: AppConfig, ref: dict[str, Any]) -> InstrumentSnapshot:
    stored = ref.get("path")
    if not isinstance(stored, str) or not stored:
        raise ShadowError("la cohorte no guardó la ruta del snapshot de instruments")
    path = Path(stored)
    if not path.is_absolute():
        path = cfg.root / path
    if not path.is_file():
        raise ShadowError(f"no existe el snapshot congelado: {path}")
    expected = ref.get("sha256")
    if isinstance(expected, str) and sha256_file(path) != expected:
        raise ShadowError(f"el snapshot congelado cambió: {path}")
    return load_snapshot(path)


def _selection_payload(selection: Iterable[PairResult]) -> list[dict[str, Any]]:
    return [
        {
            "a": pair.a,
            "b": pair.b,
            "beta": _finite(pair.beta),
            "q": _finite(pair.q),
            "half_life_is_days": _finite(pair.half_life_days),
        }
        for pair in sorted(selection, key=lambda item: (item.a, item.b))
    ]


def _selection_hash(selection: Iterable[PairResult], universe: Iterable[str]) -> str:
    payload = {
        "universe": sorted(universe),
        "pairs": [
            {
                "a": pair.a,
                "b": pair.b,
                "beta": _finite(pair.beta),
                "q": _finite(pair.q),
                "half_life_is_days": _finite(pair.half_life_days),
            }
            for pair in sorted(selection, key=lambda item: (item.a, item.b))
        ],
    }
    import hashlib

    return hashlib.sha256(
        json.dumps(payload, sort_keys=True, separators=(",", ":"), allow_nan=False).encode(
            "utf-8"
        )
    ).hexdigest()


def _frozen_params(
    window: WindowData, reader: LakeReader, cfg: AppConfig, *, venue: str, market: str
) -> list[dict[str, Any]]:
    """Freeze beta/mu/sigma on the IS. The OOS is not needed yet."""
    if not window.shortlist:
        return []
    data = load_market(
        reader,
        venue=venue,
        market=market,
        symbols=window.symbols,
        start_ms=window.plan.is_start_ms,
        end_ms=window.plan.is_end_ms,
    )
    frozen: list[dict[str, Any]] = []
    for pair in window.shortlist:
        frame = data.pair_frame(pair.a, pair.b)
        is_frame = frame[
            (frame["open_ts"] >= window.plan.is_start_ms)
            & (frame["open_ts"] + HOUR_MS <= window.plan.is_end_ms)
        ]
        if len(is_frame) < 24:
            raise ShadowError(
                f"IS insuficiente para congelar {pair.a}–{pair.b}: {len(is_frame)} barras"
            )
        log_a = np.log(is_frame["close_a"].to_numpy(dtype=float))
        log_b = np.log(is_frame["close_b"].to_numpy(dtype=float))
        spread = log_a - pair.beta * log_b
        mu = float(np.mean(spread))
        sigma = float(np.std(spread, ddof=1))
        if not math.isfinite(mu) or not math.isfinite(sigma) or sigma <= 0:
            raise ShadowError(f"spread inválido para congelar {pair.a}–{pair.b}")
        frozen.append(
            {
                "a": pair.a,
                "b": pair.b,
                "beta": float(pair.beta),
                "mu": mu,
                "sigma": sigma,
                "q": _finite(pair.q),
                "half_life_is_days": _finite(pair.half_life_days),
                "adv_a": float(window.adv.get(pair.a, 0.0)),
                "adv_b": float(window.adv.get(pair.b, 0.0)),
            }
        )
    return frozen


def _market_digest(data: MarketData, window: WindowData) -> str:
    """Hash the IS OHLCV rows used to freeze the cohort."""
    import hashlib

    digest = hashlib.sha256()
    for symbol in sorted(window.symbols):
        frame = data.frames.get(symbol)
        if frame is None:
            continue
        rows = frame[
            (frame["open_ts"] >= window.plan.is_start_ms)
            & (frame["open_ts"] + HOUR_MS <= window.plan.is_end_ms)
        ]
        digest.update(symbol.encode("utf-8"))
        for column in ("open_ts", "open", "high", "low", "close", "volume"):
            if column in rows:
                digest.update(column.encode("utf-8"))
                digest.update(rows[column].to_numpy().tobytes())
    return digest.hexdigest()


def _is_digest(
    window: WindowData, reader: LakeReader, cfg: AppConfig, *, venue: str, market: str
) -> str:
    data = load_market(
        reader,
        venue=venue,
        market=market,
        symbols=window.symbols,
        start_ms=window.plan.is_start_ms,
        end_ms=window.plan.is_end_ms,
    )
    return _market_digest(data, window)


def _shadow_id(freeze_id: str, plan: WalkForwardPlan) -> str:
    import hashlib

    window = plan.window(0)
    material = f"{freeze_id}|{window.is_start_ms}|{window.is_end_ms}|{window.oos_start_ms}|{window.oos_end_ms}"
    return f"sh-{hashlib.sha256(material.encode('utf-8')).hexdigest()[:16]}"


def _plan_for(cfg: AppConfig, *, start_ms: int, days: int | None, oos_days: int | None) -> WalkForwardPlan:
    walkforward = cfg.strategy.walkforward
    is_days = days or walkforward.is_days
    oos = oos_days or walkforward.oos_days
    if is_days < 30:
        raise ShadowError("--days debe ser al menos 30")
    if oos < 1:
        raise ShadowError("--oos-days debe ser positivo")
    return WalkForwardPlan(
        start_ms=start_ms,
        windows=1,
        is_days=is_days,
        oos_days=oos,
        step_days=oos,
    )


def _book_ref(book_path: Path, path: Path) -> str:
    try:
        return str(path.resolve().relative_to(book_path.parent.resolve()))
    except ValueError:
        return str(path.resolve())


def _archive_ref(
    freeze_payload: dict[str, Any], freeze_path: Path, book_path: Path
) -> str:
    archive = freeze_path.parent / "freezes" / f"{freeze_payload['freeze_id']}.json"
    try:
        return str(archive.resolve().relative_to(book_path.parent.resolve()))
    except ValueError:
        return str(archive.resolve())


def _frozen_hash(frozen: Iterable[dict[str, Any]]) -> str:
    import hashlib

    material = json.dumps(
        sorted(
            [
                {
                    "a": row.get("a"),
                    "b": row.get("b"),
                    "beta": row.get("beta"),
                    "mu": row.get("mu"),
                    "sigma": row.get("sigma"),
                    "adv_a": row.get("adv_a"),
                    "adv_b": row.get("adv_b"),
                }
                for row in frozen
                if isinstance(row, dict)
            ],
            key=lambda row: (str(row.get("a")), str(row.get("b"))),
        ),
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    )
    return hashlib.sha256(material.encode("utf-8")).hexdigest()


def _verify_entry_freeze(
    entry: dict[str, Any], *, book_path: Path, config_dir: Path
) -> tuple[Path, list[str]]:
    relative = entry.get("freeze_manifest")
    manifest_path = resolve_archive(book_path, relative if isinstance(relative, str) else None)
    if manifest_path is None:
        raise ShadowError("no se encuentra el manifiesto de freeze archivado de la cohorte")
    try:
        mismatches = verify_freeze(manifest_path, config_dir)
        mismatches.extend(verify_freeze_git(manifest_path, config_dir.parent))
    except EvidenceError as exc:
        raise ShadowError(str(exc)) from exc
    return manifest_path, mismatches


def _trade_payload(trade: Any) -> dict[str, Any]:
    return {
        "pair": f"{trade.a}–{trade.b}",
        "a": trade.a,
        "b": trade.b,
        "spread_side": trade.spread_side,
        "entry": _timestamp(trade.entry_ts),
        "exit": _timestamp(trade.exit_ts),
        "entry_z": _finite(trade.entry_z),
        "exit_z": _finite(trade.exit_z),
        "reason": trade.reason,
        "notional_usd": _finite(trade.notional_usd),
        "gross_usd": _finite(float(from_micro(trade.gross_micro))),
        "fees_usd": _finite(float(from_micro(trade.fees_micro))),
        "slippage_usd": _finite(float(from_micro(trade.slippage_micro))),
        "funding_usd": _finite(float(from_micro(trade.funding_micro))),
        "net_usd": _finite(float(from_micro(trade.net_micro))),
        "holding_days": _finite(trade.holding_days),
    }


def _data_digest(pairs: Iterable[SimPair]) -> str:
    import hashlib

    digest = hashlib.sha256()
    for pair in sorted(pairs, key=lambda item: item.key):
        digest.update(
            pair.frame[["open_ts", "open_a", "close_a", "open_b", "close_b"]]
            .to_csv(index=False)
            .encode("utf-8")
        )
    return digest.hexdigest()


def _result_payload(
    window: WindowData, result: Any, pairs: Iterable[SimPair]
) -> dict[str, Any]:
    return {
        "start_equity_usd": _finite(float(from_micro(result.start_equity_micro))),
        "end_equity_usd": _finite(float(from_micro(result.end_equity_micro))),
        "net_usd": _finite(result.net_usd),
        "gross_usd": _finite(float(from_micro(result.gross_micro))),
        "fees_usd": _finite(float(from_micro(result.fees_micro))),
        "slippage_usd": _finite(float(from_micro(result.slippage_micro))),
        "funding_usd": _finite(float(from_micro(result.funding_micro))),
        "costs_usd": _finite(result.costs_usd),
        "return_pct": _finite(result.return_pct),
        "trades": result.trades,
        "entries": result.entries,
        "max_drawdown_usd": _finite(float(from_micro(result.max_drawdown_micro))),
        "killed": result.killed,
        "error": result.error,
        "trade_list": [_trade_payload(trade) for trade in result.trade_list],
        "data_sha256": _data_digest(pairs),
        "window": {
            "is_start_ms": window.plan.is_start_ms,
            "is_end_ms": window.plan.is_end_ms,
            "oos_start_ms": window.plan.oos_start_ms,
            "oos_end_ms": window.plan.oos_end_ms,
            "is_start": window.plan.is_start,
            "is_end": window.plan.is_end,
            "oos_start": window.plan.oos_start,
            "oos_end": window.plan.oos_end,
        },
    }


# ---------------------------------------------------------------------------
# Open
# ---------------------------------------------------------------------------


def _iso_ms(value: object) -> int:
    if not isinstance(value, str) or not value:
        raise ShadowError("el freeze no tiene created_at")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ShadowError(f"created_at inválido en el freeze: {value}") from exc
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return int(parsed.timestamp() * 1000)


def assess_open_timing(
    *,
    freeze_created_at: object,
    latest_close_ms: int,
    plan: WindowPlan,
    allow_complete: bool,
) -> bool:
    """Return whether this is prospective evidence; raise if it cannot be.

    A clean cohort must be opened before the first OOS bar closes. At that point
    the latest available close is the last IS close (``oos_start``). Opening
    later would let the researcher observe part of the outcome before deciding
    to open, even if the selection itself is computed only on the IS.
    """
    if latest_close_ms < plan.is_end_ms:
        raise ShadowError(f"la IS aún no está completa hasta {plan.is_end}")
    if allow_complete:
        return False
    if latest_close_ms > plan.oos_start_ms:
        raise ShadowError(
            "ya hay barras OOS observadas; abre la cohorte antes del primer cierre "
            "OOS para que sea evidencia prospectiva"
        )
    freeze_ms = _iso_ms(freeze_created_at)
    if freeze_ms > plan.oos_start_ms:
        raise ShadowError(
            "el freeze fue creado después del inicio OOS; no puede sostener una "
            "cohorte prospectiva"
        )
    return True


def open_shadow(
    cfg: AppConfig,
    *,
    config_dir: Path,
    start_ms: int,
    freeze_path: Path,
    book_path: Path,
    days: int | None = None,
    oos_days: int | None = None,
    allow_complete: bool = False,
    dry_run: bool = False,
    note: str | None = None,
) -> dict[str, Any]:
    """Record a selection before the OOS outcome is complete.

    ``allow_complete`` is an explicit rehearsal escape hatch. Without it, an
    already-finished window is rejected: opening it now would not be prospective
    evidence.
    """

    try:
        freeze = load_freeze(freeze_path)
        mismatches = verify_freeze(freeze_path, config_dir)
        mismatches.extend(verify_freeze_git(freeze_path, cfg.root))
    except EvidenceError as exc:
        raise ShadowError(str(exc)) from exc
    if mismatches:
        raise ShadowError(
            "la configuración o el código no coinciden con el freeze activo: "
            + "; ".join(mismatches)
        )

    plan = _plan_for(cfg, start_ms=start_ms, days=days, oos_days=oos_days)
    window_plan = plan.window(0)
    venue = cfg.settings.primary_venue
    market = "perp"
    declared = list(cfg.universe.symbols)
    reader = LakeReader(cfg.lake_dir)

    latest = _latest_close(
        reader,
        [spec.symbol for spec in declared],
        venue=venue,
        market=market,
    )
    if latest is None:
        raise ShadowError("el lake no tiene barras para el universo declarado")
    prospective = assess_open_timing(
        freeze_created_at=freeze.get("created_at"),
        latest_close_ms=latest,
        plan=window_plan,
        allow_complete=allow_complete,
    )

    snapshot = load_latest_snapshot(cfg.universe_dir, venue)
    if snapshot is None:
        raise ShadowError(
            f"no hay snapshot de instruments para {venue}; ejecuta `pares instruments`"
        )

    windows = prepare_windows(
        reader,
        cfg,
        plan=plan,
        params=screen_params_from_config(cfg, is_days=plan.is_days),
        declared=declared,
        snapshot=snapshot,
        venue=venue,
        market=market,
    )
    window = windows[0]
    if window.error:
        raise ShadowError(f"no se pudo preparar la ventana: {window.error}")
    frozen = _frozen_params(window, reader, cfg, venue=venue, market=market)
    is_data_sha256 = _is_digest(window, reader, cfg, venue=venue, market=market)
    selection = window.shortlist
    shadow_id = _shadow_id(str(freeze["freeze_id"]), plan)

    existing = read_shadow_events(book_path)
    if any(event.get("event") == "opened" and event.get("id") == shadow_id for event in existing):
        raise ShadowError(f"esa cohorte ya está abierta: {shadow_id}")

    entry = {
        "version": SHADOW_VERSION,
        "event": "opened",
        "id": shadow_id,
        "created_at": utc_now(),
        "prospective": prospective,
        "evidence_class": "prospective" if prospective else "rehearsal",
        "oos_bars_at_open": 0 if prospective else None,
        "note": note,
        "freeze_id": freeze["freeze_id"],
        "freeze_manifest": _archive_ref(freeze, freeze_path, book_path),
        "freeze_combined_sha256": freeze["combined_sha256"],
        "git": freeze.get("git"),
        "snapshot": _snapshot_ref(cfg, snapshot),
        "plan": {
            "is_start_ms": window_plan.is_start_ms,
            "is_end_ms": window_plan.is_end_ms,
            "oos_start_ms": window_plan.oos_start_ms,
            "oos_end_ms": window_plan.oos_end_ms,
            "is_start": window_plan.is_start,
            "is_end": window_plan.is_end,
            "oos_start": window_plan.oos_start,
            "oos_end": window_plan.oos_end,
            "is_days": plan.is_days,
            "oos_days": plan.oos_days,
        },
        "latest_data_close_ms": latest,
        "universe": list(window.symbols),
        "selection_hash": _selection_hash(selection, window.symbols),
        "selection": _selection_payload(selection),
        "frozen_pairs": frozen,
        "frozen_hash": _frozen_hash(frozen),
        "is_data_sha256": is_data_sha256,
        "screen": {
            "pairs_total": window.screen.pairs_total if window.screen else None,
            "pairs_tested": window.screen.pairs_tested if window.screen else None,
            "passed": window.passed,
        },
        "engine": asdict(EngineParams.from_config(cfg)),
        "costs": asdict(CostModel.from_config(cfg.costs)),
    }
    if not dry_run:
        _write_event(book_path, entry)
    return entry


# ---------------------------------------------------------------------------
# Settle
# ---------------------------------------------------------------------------


def _frozen_sim_pairs(
    entry: dict[str, Any],
    window: WindowData,
    data: MarketData,
) -> tuple[list[SimPair], list[str]]:
    pairs: list[SimPair] = []
    errors: list[str] = []
    for frozen in entry.get("frozen_pairs", []):
        if not isinstance(frozen, dict):
            errors.append("frozen_pair inválido")
            continue
        a = str(frozen["a"])
        b = str(frozen["b"])
        frame = data.pair_frame(a, b)
        oos = frame[
            (frame["open_ts"] >= window.plan.oos_start_ms)
            & (frame["open_ts"] + HOUR_MS <= window.plan.oos_end_ms)
        ]
        if len(oos) < 2:
            errors.append(f"sin barras OOS suficientes para {a}–{b}")
            continue
        if int(oos["open_ts"].max()) + HOUR_MS < window.plan.oos_end_ms:
            errors.append(f"la serie OOS de {a}–{b} no llega al cierre de la ventana")
            continue
        spread = np.log(oos["close_a"].to_numpy(dtype=float)) - float(
            frozen["beta"]
        ) * np.log(oos["close_b"].to_numpy(dtype=float))
        pairs.append(
            SimPair(
                a=a,
                b=b,
                beta=float(frozen["beta"]),
                q=float(frozen.get("q") or 0.0),
                half_life_is_days=float(frozen.get("half_life_is_days") or float("nan")),
                mu=float(frozen["mu"]),
                sigma=float(frozen["sigma"]),
                frame=oos.reset_index(drop=True),
                adv_a=float(frozen.get("adv_a") or 0.0),
                adv_b=float(frozen.get("adv_b") or 0.0),
                half_life_oos_days=_ar1_half_life_days(spread),
            )
        )
    return pairs, errors


def settle_shadow(
    cfg: AppConfig,
    *,
    config_dir: Path,
    book_path: Path,
    shadow_id: str | None = None,
    dry_run: bool = False,
) -> dict[str, Any]:
    """Settle every mature pending cohort, or one explicit ``shadow_id``."""

    events = read_shadow_events(book_path)
    records = fold_shadow(events)
    selected = [record for record in records if shadow_id is None or record["id"] == shadow_id]
    if shadow_id is not None and not selected:
        raise ShadowError(f"shadow id no encontrado: {shadow_id}")

    settled: list[dict[str, Any]] = []
    pending: list[dict[str, Any]] = []
    for record in selected:
        if record["settled"] is not None:
            continue
        entry = record["opened"]
        plan_data = entry.get("plan")
        if not isinstance(plan_data, dict):
            pending.append({"id": record["id"], "reason": "plan ausente"})
            continue
        oos_end_ms = int(plan_data["oos_end_ms"])
        venue = cfg.settings.primary_venue
        market = "perp"
        reader = LakeReader(cfg.lake_dir)
        universe = entry.get("universe") or []
        latest = _latest_close(reader, universe, venue=venue, market=market)
        if latest is None or latest < oos_end_ms:
            pending.append(
                {
                    "id": record["id"],
                    "reason": f"OOS aún no completo hasta {_day(oos_end_ms)}",
                }
            )
            continue

        try:
            manifest_path, mismatches = _verify_entry_freeze(
                entry, book_path=book_path, config_dir=config_dir
            )
        except ShadowError as exc:
            settlement = {
                "version": SHADOW_VERSION,
                "event": "settled",
                "id": record["id"],
                "created_at": utc_now(),
                "status": "error",
                "error": str(exc),
            }
            if not dry_run:
                _write_event(book_path, settlement)
            settled.append(settlement)
            continue

        if mismatches:
            settlement = {
                "version": SHADOW_VERSION,
                "event": "settled",
                "id": record["id"],
                "created_at": utc_now(),
                "status": "config_changed",
                "error": "; ".join(mismatches),
                "freeze_manifest": _book_ref(book_path, manifest_path),
            }
            if not dry_run:
                _write_event(book_path, settlement)
            settled.append(settlement)
            continue

        try:
            snapshot = _load_snapshot_ref(cfg, entry.get("snapshot") or {})
            window_plan = WindowPlan(
                index=0,
                is_start_ms=int(plan_data["is_start_ms"]),
                is_end_ms=int(plan_data["is_end_ms"]),
                oos_start_ms=int(plan_data["oos_start_ms"]),
                oos_end_ms=oos_end_ms,
            )
            plan = WalkForwardPlan(
                start_ms=window_plan.is_start_ms,
                windows=1,
                is_days=int(plan_data["is_days"]),
                oos_days=int(plan_data["oos_days"]),
                step_days=int(plan_data["oos_days"]),
            )
            windows = prepare_windows(
                reader,
                cfg,
                plan=plan,
                params=screen_params_from_config(cfg, is_days=plan.is_days),
                declared=list(cfg.universe.symbols),
                snapshot=snapshot,
                venue=venue,
                market=market,
            )
            window = windows[0]
            if window.error:
                raise ShadowError(f"la ventana ya no se puede preparar: {window.error}")
            current_hash = _selection_hash(window.shortlist, window.symbols)
            if current_hash != entry.get("selection_hash"):
                settlement = {
                    "version": SHADOW_VERSION,
                    "event": "settled",
                    "id": record["id"],
                    "created_at": utc_now(),
                    "status": "selection_changed",
                    "error": (
                        "la selección o el universo cambiaron entre la apertura y la "
                        "liquidación; no se calcula PnL"
                    ),
                    "freeze_manifest": _book_ref(book_path, manifest_path),
                }
                if not dry_run:
                    _write_event(book_path, settlement)
                settled.append(settlement)
                continue

            expected_frozen = entry.get("frozen_hash")
            if expected_frozen:
                current_frozen = _frozen_params(
                    window, reader, cfg, venue=venue, market=market
                )
                if _frozen_hash(current_frozen) != expected_frozen:
                    settlement = {
                        "version": SHADOW_VERSION,
                        "event": "settled",
                        "id": record["id"],
                        "created_at": utc_now(),
                        "status": "data_changed",
                        "error": (
                            "beta/mu/sigma o el ADV de la IS cambiaron entre la apertura "
                            "y la liquidación; no se calcula PnL"
                        ),
                        "freeze_manifest": _book_ref(book_path, manifest_path),
                    }
                    if not dry_run:
                        _write_event(book_path, settlement)
                    settled.append(settlement)
                    continue

            data = load_market(
                reader,
                venue=venue,
                market=market,
                symbols=window.symbols,
                start_ms=window_plan.is_start_ms,
                end_ms=window_plan.oos_end_ms,
            )
            expected_is_data = entry.get("is_data_sha256")
            if expected_is_data and _market_digest(data, window) != expected_is_data:
                settlement = {
                    "version": SHADOW_VERSION,
                    "event": "settled",
                    "id": record["id"],
                    "created_at": utc_now(),
                    "status": "data_changed",
                    "error": (
                        "las barras IS usadas para congelar la cohorte cambiaron "
                        "entre la apertura y la liquidación; no se calcula PnL"
                    ),
                    "freeze_manifest": _book_ref(book_path, manifest_path),
                }
                if not dry_run:
                    _write_event(book_path, settlement)
                settled.append(settlement)
                continue
            pairs, pair_errors = _frozen_sim_pairs(entry, window, data)
            if pair_errors:
                settlement = {
                    "version": SHADOW_VERSION,
                    "event": "settled",
                    "id": record["id"],
                    "created_at": utc_now(),
                    "status": "data_gap",
                    "error": "; ".join(pair_errors),
                    "freeze_manifest": _book_ref(book_path, manifest_path),
                }
                if not dry_run:
                    _write_event(book_path, settlement)
                settled.append(settlement)
                continue

            result = simulate_window(
                window,
                pairs,
                engine=EngineParams.from_config(cfg),
                costs=CostModel.from_config(cfg.costs),
                funding=load_funding(reader, venue=venue, symbols=window.symbols),
                start_equity_micro=to_micro(cfg.settings.capital_usd),
                mode="strategy",
                rng=np.random.default_rng(DEFAULT_SEED),
                funding_mode="conservative",
                fill_delay=1,
            )
            status = "no_trades" if result.trades == 0 and result.error is None else "closed"
            if result.error is not None:
                status = "error"
            settlement = {
                "version": SHADOW_VERSION,
                "event": "settled",
                "id": record["id"],
                "created_at": utc_now(),
                "status": status,
                "freeze_manifest": _book_ref(book_path, manifest_path),
                "result": _result_payload(window, result, pairs),
            }
            if not dry_run:
                _write_event(book_path, settlement)
            settled.append(settlement)
        except (ShadowError, ValueError, KeyError, TypeError, OSError, AttributeError) as exc:
            settlement = {
                "version": SHADOW_VERSION,
                "event": "settled",
                "id": record["id"],
                "created_at": utc_now(),
                "status": "error",
                "error": str(exc),
                "freeze_manifest": _book_ref(book_path, manifest_path),
            }
            if not dry_run:
                _write_event(book_path, settlement)
            settled.append(settlement)

    return {"settled": settled, "pending": pending}

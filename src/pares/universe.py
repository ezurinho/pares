"""Universe construction for one in-sample window (design §7.1.1).

The rule is evaluated per window, never once:

* the symbol had a live instrument in both markets (spot and perp);
* its perp ``listTime`` is at least ``min_listed_days`` before the window start;
* its perp ADV over the first ``adv_days`` of the IS is at least ``min_adv_usd``.

Why the first 30 days and not the 30 days before the window: the lake starts
with the first window, so there is no pre-window history to read. Measuring the
first 30 days keeps the rule computable from the lake for every window and is
in-sample in exactly the same sense as the rest of the screen: the universe is
frozen with the pairs before the OOS. A trailing measurement needs a longer
lake; it is reported as a documented follow-up, not silently mixed in.

The instruments snapshot is the only source of ``listTime``: the lake cannot
tell when a symbol was listed because its first bar is the lake start. Snapshots
are append-only versions with ``valid_from``/``valid_to``; the latest one is
used for a window. ``listTime`` is immutable, but tick/lot/contract value and
instrument presence are not, so a snapshot taken today is the usual
survivorship-biased view of the past (the design already declares that limit).
"""

from __future__ import annotations

import json
import os
from collections.abc import Sequence
from dataclasses import dataclass, replace
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

from pares.config.models import SymbolSpec, UniverseFilters
from pares.domain.types import Instrument
from pares.lake.reader import LakeReader

DAY_MS = 86_400_000
SNAPSHOT_VERSION = 1
MIN_BARS_PER_DAY = 20

INCLUDED = "included"
NO_PERP = "no_perp_instrument"
NO_SPOT = "no_spot_instrument"
LISTED_UNKNOWN = "listed_unknown"
LISTED_SHORT = "listed_lt_min"
ADV_UNMEASURED = "adv_unmeasured"
ADV_LOW = "adv_lt_min"


def _iso_day(ms: int) -> str:
    return datetime.fromtimestamp(ms / 1000, timezone.utc).strftime("%Y-%m-%d")


def _iso_ts(ms: int) -> str:
    return datetime.fromtimestamp(ms / 1000, timezone.utc).strftime("%Y-%m-%d %H:%M UTC")


@dataclass(frozen=True, slots=True)
class InstrumentRecord:
    """One instrument as observed in a snapshot."""

    venue: str
    market: str
    symbol: str
    inst_id: str
    tick_size: float
    lot_size: float
    listed_ts: int | None = None
    funding_interval_h: int = 8
    contract_value: float | None = None

    @classmethod
    def from_instrument(cls, instrument: Instrument) -> "InstrumentRecord":
        return cls(
            venue=instrument.venue,
            market=instrument.market.value,
            symbol=instrument.symbol,
            inst_id=instrument.inst_id,
            tick_size=instrument.tick_size,
            lot_size=instrument.lot_size,
            listed_ts=instrument.listed_ts,
            funding_interval_h=instrument.funding_interval_h,
            contract_value=instrument.contract_value,
        )

    def as_dict(self) -> dict[str, object]:
        return {
            "venue": self.venue,
            "market": self.market,
            "symbol": self.symbol,
            "inst_id": self.inst_id,
            "tick_size": self.tick_size,
            "lot_size": self.lot_size,
            "listed_ts": self.listed_ts,
            "funding_interval_h": self.funding_interval_h,
            "contract_value": self.contract_value,
        }


@dataclass(frozen=True, slots=True)
class InstrumentSnapshot:
    """A versioned instruments snapshot.

    ``valid_from`` equals ``captured_ms``; ``valid_to`` is filled when a newer
    snapshot supersedes this one. The latest snapshot has ``valid_to=None``.
    """

    venue: str
    captured_ms: int
    valid_from: int
    valid_to: int | None
    instruments: tuple[InstrumentRecord, ...]
    path: Path | None = None

    def __post_init__(self) -> None:
        if not self.venue:
            raise ValueError("snapshot venue is required")
        if self.captured_ms <= 0:
            raise ValueError("snapshot captured_ms must be positive")
        if self.valid_from != self.captured_ms:
            raise ValueError("snapshot valid_from must equal captured_ms")
        if self.valid_to is not None and self.valid_to <= self.valid_from:
            raise ValueError("snapshot valid_to must be after valid_from")
        if not self.instruments:
            raise ValueError("snapshot has no instruments")

    def by_market(self, market: str) -> dict[str, InstrumentRecord]:
        return {
            record.inst_id: record
            for record in self.instruments
            if record.market == market
        }

    def summary(self) -> dict[str, object]:
        return {
            "venue": self.venue,
            "captured_ms": self.captured_ms,
            "captured": _iso_ts(self.captured_ms),
            "valid_from": self.valid_from,
            "valid_to": self.valid_to,
            "instruments": len(self.instruments),
            # Filename only: the report must not leak an absolute home path.
            "path": self.path.name if self.path is not None else None,
        }

    def as_dict(self) -> dict[str, object]:
        return {
            "version": SNAPSHOT_VERSION,
            "venue": self.venue,
            "captured_ms": self.captured_ms,
            "valid_from": self.valid_from,
            "valid_to": self.valid_to,
            "instruments": [record.as_dict() for record in self.instruments],
        }


@dataclass(frozen=True, slots=True)
class AdvMeasurement:
    """Mean daily notional over the ``adv_days`` window."""

    adv_usd: float
    days: int
    start_ms: int
    end_ms: int


@dataclass(frozen=True, slots=True)
class SymbolDecision:
    symbol: str
    included: bool
    reason: str
    listed_ts: int | None
    listed_days: float | None
    adv_usd: float | None
    adv_days: int
    has_spot: bool
    has_perp: bool

    def as_dict(self) -> dict[str, object]:
        return {
            "symbol": self.symbol,
            "included": self.included,
            "reason": self.reason,
            "listed_ts": self.listed_ts,
            "listed_days": (
                round(self.listed_days, 2) if self.listed_days is not None else None
            ),
            "adv_usd": round(self.adv_usd, 2) if self.adv_usd is not None else None,
            "adv_days": self.adv_days,
            "has_spot": self.has_spot,
            "has_perp": self.has_perp,
        }


@dataclass(frozen=True, slots=True)
class UniverseSelection:
    """The symbols that enter one window, with the reason for every decision."""

    venue: str
    market: str
    as_of_ms: int
    adv_start_ms: int
    adv_end_ms: int
    min_adv_usd: float
    adv_days: int
    min_adv_days: int
    min_listed_days: int
    require_spot_and_perp: bool
    snapshot: InstrumentSnapshot
    decisions: tuple[SymbolDecision, ...]
    symbols: tuple[str, ...]

    @property
    def excluded(self) -> tuple[SymbolDecision, ...]:
        return tuple(decision for decision in self.decisions if not decision.included)

    def as_dict(self) -> dict[str, object]:
        counts: dict[str, int] = {}
        for decision in self.decisions:
            counts[decision.reason] = counts.get(decision.reason, 0) + 1
        return {
            "enabled": True,
            "venue": self.venue,
            "market": self.market,
            "as_of_ms": self.as_of_ms,
            "as_of": _iso_day(self.as_of_ms),
            "snapshot": self.snapshot.summary(),
            "filters": {
                "min_adv_usd": self.min_adv_usd,
                "adv_days": self.adv_days,
                "min_adv_days": self.min_adv_days,
                "min_listed_days": self.min_listed_days,
                "require_spot_and_perp": self.require_spot_and_perp,
            },
            "adv_window": {
                "start_ms": self.adv_start_ms,
                "end_ms": self.adv_end_ms,
                "start": _iso_day(self.adv_start_ms),
                "end": _iso_day(self.adv_end_ms),
            },
            "declared": len(self.decisions),
            "declared_symbols": [decision.symbol for decision in self.decisions],
            "included_count": len(self.symbols),
            "included": list(self.symbols),
            "reason_counts": counts,
            "excluded": [decision.as_dict() for decision in self.excluded],
            "decisions": [decision.as_dict() for decision in self.decisions],
        }


def build_universe_report(
    selection: UniverseSelection | None,
    *,
    declared: Sequence[SymbolSpec],
    included: Sequence[str],
    requested: Sequence[str] = (),
    excluded: Sequence[str] = (),
) -> dict[str, object]:
    """JSON block for a filtered run and for a diagnostic (disabled) one.

    Both shapes use the same schema: ``declared`` is always the integer count,
    the symbols live in ``declared_symbols``, and the manual ``--symbols`` /
    ``--exclude`` overrides are recorded so an overridden report can be
    reconciled with the config.
    """
    overrides = {
        "requested_symbols": list(requested),
        "excluded_symbols": list(excluded),
    }
    if selection is not None:
        payload = selection.as_dict()
        payload.update(overrides)
        return payload
    return {
        "enabled": False,
        "reason": "filtro de universo desactivado (--no-universe-filter)",
        "declared": len(declared),
        "declared_symbols": [spec.symbol for spec in declared],
        "included_count": len(included),
        "included": list(included),
        **overrides,
    }


def snapshot_from_instruments(
    instruments: Sequence[Instrument],
    *,
    venue: str,
    captured_ms: int,
) -> InstrumentSnapshot:
    """Build a snapshot from the venue adapter, deduplicated by inst_id."""
    records: dict[tuple[str, str], InstrumentRecord] = {}
    for instrument in instruments:
        if instrument.venue != venue:
            raise ValueError(
                f"instrument {instrument.inst_id} belongs to {instrument.venue}, "
                f"not {venue}"
            )
        records[(instrument.market.value, instrument.inst_id)] = (
            InstrumentRecord.from_instrument(instrument)
        )
    if not records:
        raise ValueError(f"{venue} returned no instruments")
    ordered = tuple(sorted(records.values(), key=lambda row: (row.market, row.inst_id)))
    return InstrumentSnapshot(
        venue=venue,
        captured_ms=captured_ms,
        valid_from=captured_ms,
        valid_to=None,
        instruments=ordered,
    )


def _write_json(path: Path, payload: dict[str, object]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(
        json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    os.replace(tmp, path)


def _captured_from_path(path: Path) -> int:
    try:
        return int(path.stem.rsplit("_", 1)[1])
    except (IndexError, ValueError):
        return -1


def _latest_path(directory: Path, venue: str) -> Path | None:
    if not directory.is_dir():
        return None
    best: Path | None = None
    best_ms = -1
    for path in directory.glob(f"{venue}_instruments_*.json"):
        captured = _captured_from_path(path)
        if captured > best_ms:
            best, best_ms = path, captured
    return best


def write_snapshot(directory: Path | str, snapshot: InstrumentSnapshot) -> Path:
    """Persist a snapshot and close the previous version's ``valid_to``."""
    directory = Path(directory)
    latest_path = _latest_path(directory, snapshot.venue)
    latest = load_snapshot(latest_path) if latest_path is not None else None
    if latest is not None and snapshot.captured_ms <= latest.captured_ms:
        raise ValueError(
            "new snapshot must be captured after the latest one "
            f"({latest.captured_ms})"
        )
    # Write the new version first: a crash can leave the previous snapshot open,
    # but never leaves the only snapshot closed with no successor.
    path = directory / f"{snapshot.venue}_instruments_{snapshot.captured_ms}.json"
    _write_json(path, snapshot.as_dict())
    if latest is not None and latest_path is not None and latest.valid_to is None:
        _write_json(
            latest_path,
            replace(latest, valid_to=snapshot.captured_ms).as_dict(),
        )
    return path


def _optional_int(value: object) -> int | None:
    if value is None:
        return None
    return int(value)  # type: ignore[arg-type]


def _optional_float(value: object) -> float | None:
    if value is None:
        return None
    return float(value)  # type: ignore[arg-type]


def load_snapshot(path: Path | str) -> InstrumentSnapshot:
    path = Path(path)
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"cannot read instrument snapshot {path}: {exc}") from exc
    if not isinstance(payload, dict):
        raise ValueError(f"instrument snapshot {path} is not an object")
    version = int(payload.get("version") or 0)
    if version != SNAPSHOT_VERSION:
        raise ValueError(
            f"instrument snapshot {path} has version {version}, "
            f"expected {SNAPSHOT_VERSION}"
        )
    rows = payload.get("instruments")
    if not isinstance(rows, list) or not rows:
        raise ValueError(f"instrument snapshot {path} has no instruments")
    records: list[InstrumentRecord] = []
    for index, row in enumerate(rows):
        if not isinstance(row, dict):
            raise ValueError(f"instrument snapshot {path}: row {index} is not an object")
        market = str(row.get("market") or "")
        if market not in {"spot", "perp"}:
            raise ValueError(
                f"instrument snapshot {path}: row {index} has market {market!r}"
            )
        records.append(
            InstrumentRecord(
                venue=str(row.get("venue") or ""),
                market=market,
                symbol=str(row.get("symbol") or ""),
                inst_id=str(row.get("inst_id") or ""),
                tick_size=float(row.get("tick_size") or 0.0),
                lot_size=float(row.get("lot_size") or 0.0),
                listed_ts=_optional_int(row.get("listed_ts")),
                funding_interval_h=int(row.get("funding_interval_h") or 0),
                contract_value=_optional_float(row.get("contract_value")),
            )
        )
    venue = str(payload.get("venue") or "")
    if any(record.venue != venue for record in records):
        raise ValueError(f"instrument snapshot {path} mixes venues")
    return InstrumentSnapshot(
        venue=venue,
        captured_ms=int(payload["captured_ms"]),
        valid_from=int(payload["valid_from"]),
        valid_to=_optional_int(payload.get("valid_to")),
        instruments=tuple(records),
        path=path,
    )


def load_latest_snapshot(
    directory: Path | str, venue: str
) -> InstrumentSnapshot | None:
    path = _latest_path(Path(directory), venue)
    if path is None:
        return None
    return load_snapshot(path)


def measure_adv(
    reader: LakeReader,
    *,
    venue: str,
    symbol: str,
    start_ms: int,
    days: int,
    timeframe: str = "1h",
    min_bars_per_day: int = MIN_BARS_PER_DAY,
) -> AdvMeasurement:
    """ADV in the perp over ``[start, start + days)``.

    Only complete UTC days count. The sum is divided by ``days`` (not by the
    number of days present), so a hole counts as zero volume instead of being
    averaged away. That is conservative for a liquidity floor.
    """
    if days <= 0:
        raise ValueError("adv days must be positive")
    end_ms = start_ms + days * DAY_MS
    bars = reader.read_bars(
        venue=venue,
        market="perp",
        symbol=symbol,
        timeframe=timeframe,
        start_ms=start_ms,
        end_ms=end_ms,
    )
    if bars.empty:
        return AdvMeasurement(adv_usd=0.0, days=0, start_ms=start_ms, end_ms=end_ms)
    bars = bars[(bars["open_ts"] >= start_ms) & (bars["open_ts"] < end_ms)]
    if bars.empty:
        return AdvMeasurement(adv_usd=0.0, days=0, start_ms=start_ms, end_ms=end_ms)
    day = pd.to_datetime(bars["open_ts"], unit="ms", utc=True).dt.floor("D")
    counts = bars.groupby(day).size()
    complete = counts[counts >= min_bars_per_day].index
    if len(complete) == 0:
        return AdvMeasurement(adv_usd=0.0, days=0, start_ms=start_ms, end_ms=end_ms)
    volume = float(bars.loc[day.isin(complete), "volume_quote"].sum())
    return AdvMeasurement(
        adv_usd=volume / days,
        days=int(len(complete)),
        start_ms=start_ms,
        end_ms=end_ms,
    )


def select_universe(
    reader: LakeReader,
    specs: Sequence[SymbolSpec],
    snapshot: InstrumentSnapshot,
    *,
    as_of_ms: int,
    filters: UniverseFilters,
    venue: str,
    market: str = "perp",
) -> UniverseSelection:
    """Apply the listing, ADV and spot+perp rules to one window."""
    if snapshot.venue != venue:
        raise ValueError(
            f"snapshot is for {snapshot.venue}, not the requested venue {venue}"
        )
    if market not in {"spot", "perp"}:
        raise ValueError("market must be spot or perp")
    spot = snapshot.by_market("spot")
    perp = snapshot.by_market("perp")
    adv_start = as_of_ms
    adv_end = as_of_ms + filters.adv_days * DAY_MS

    decisions: list[SymbolDecision] = []
    included: list[str] = []
    for spec in specs:
        spot_record = spot.get(spec.spot_id(venue))
        perp_record = perp.get(spec.perp_id(venue))
        listing_record = perp_record if market == "perp" else spot_record
        listed_ts = listing_record.listed_ts if listing_record is not None else None
        listed_days = (
            (as_of_ms - listed_ts) / DAY_MS if listed_ts is not None else None
        )
        adv = (
            measure_adv(
                reader,
                venue=venue,
                symbol=spec.symbol,
                start_ms=adv_start,
                days=filters.adv_days,
            )
            if perp_record is not None
            else None
        )

        if perp_record is None:
            reason = NO_PERP
        elif (filters.require_spot_and_perp or market == "spot") and spot_record is None:
            reason = NO_SPOT
        elif listed_ts is None:
            reason = LISTED_UNKNOWN
        elif listed_days is not None and listed_days < filters.min_listed_days:
            reason = LISTED_SHORT
        elif adv is None or adv.days < filters.min_adv_days:
            reason = ADV_UNMEASURED
        elif adv.adv_usd < filters.min_adv_usd:
            reason = ADV_LOW
        else:
            reason = INCLUDED

        ok = reason == INCLUDED
        if ok:
            included.append(spec.symbol)
        decisions.append(
            SymbolDecision(
                symbol=spec.symbol,
                included=ok,
                reason=reason,
                listed_ts=listed_ts,
                listed_days=listed_days,
                adv_usd=adv.adv_usd if adv is not None else None,
                adv_days=adv.days if adv is not None else 0,
                has_spot=spot_record is not None,
                has_perp=perp_record is not None,
            )
        )

    return UniverseSelection(
        venue=venue,
        market=market,
        as_of_ms=as_of_ms,
        adv_start_ms=adv_start,
        adv_end_ms=adv_end,
        min_adv_usd=filters.min_adv_usd,
        adv_days=filters.adv_days,
        min_adv_days=filters.min_adv_days,
        min_listed_days=filters.min_listed_days,
        require_spot_and_perp=filters.require_spot_and_perp,
        snapshot=snapshot,
        decisions=tuple(decisions),
        symbols=tuple(included),
    )

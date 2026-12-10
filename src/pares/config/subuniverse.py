"""A declared slice of the universe with its own start date.

The full universe starts on 2023-01-01. ARB, POL and SEI listed later, so every
window that starts before 2025-11-14 fails the coverage gate and the whole
walk-forward refuses to run. That is the correct behaviour for the full
universe, but it also hides the pairs those three symbols can form.

A sub-universe file names the symbols and the day the slice starts. The file is
plain YAML, it is read once, and every field is required: a slice without a
start date would silently fall back to the full-universe start and fail again.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import yaml

from pares.config.models import SymbolSpec

DAY_FORMAT = "%Y-%m-%d"


@dataclass(frozen=True, slots=True)
class SubUniverse:
    name: str
    start: str
    symbols: tuple[str, ...]
    why: str
    path: Path

    def as_dict(self) -> dict[str, object]:
        return {
            "name": self.name,
            "start": self.start,
            "symbols": list(self.symbols),
            "why": self.why,
            "path": self.path.name,
        }


def _iso_day(value: object, *, field: str) -> str:
    from datetime import date, datetime

    # YAML turns an unquoted 2025-11-14 into a date object before the check
    # sees it, so read the ISO form instead of str(date) and keep the parser
    # for the quoted case.
    text = value.isoformat() if isinstance(value, date) else str(value or "").strip()
    try:
        datetime.strptime(text, DAY_FORMAT)
    except ValueError as exc:
        raise ValueError(f"{field} must be YYYY-MM-DD, got {text!r}") from exc
    return text


def load_subuniverse(path: Path | str, declared: list[SymbolSpec]) -> SubUniverse:
    """Read one sub-universe file and check it against the declared universe."""
    path = Path(path)
    try:
        payload = yaml.safe_load(path.read_text(encoding="utf-8"))
    except OSError as exc:
        raise ValueError(f"cannot read sub-universe {path}: {exc}") from exc
    except yaml.YAMLError as exc:
        raise ValueError(f"sub-universe {path} is not valid YAML: {exc}") from exc
    if not isinstance(payload, dict):
        raise ValueError(f"sub-universe {path} is not a mapping")

    name = str(payload.get("name") or "").strip()
    if not name:
        raise ValueError(f"sub-universe {path} has no name")
    start = _iso_day(payload.get("start"), field=f"{path.name}: start")
    why = str(payload.get("why") or "").strip()
    if not why:
        raise ValueError(f"sub-universe {path} has no why line")

    raw = payload.get("symbols")
    if not isinstance(raw, list) or not raw:
        raise ValueError(f"sub-universe {path} has no symbols")
    names = [str(item).strip().upper() for item in raw]
    if len(set(names)) != len(names):
        raise ValueError(f"sub-universe {path} repeats a symbol")
    known = {spec.symbol for spec in declared}
    unknown = [symbol for symbol in names if symbol not in known]
    if unknown:
        raise ValueError(
            f"sub-universe {path} names symbols outside the universe: "
            f"{', '.join(unknown)}"
        )
    return SubUniverse(
        name=name,
        start=start,
        symbols=tuple(names),
        why=why,
        path=path,
    )

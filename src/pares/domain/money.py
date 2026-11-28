"""Money is stored as integer micro-USD (1e-6). Never accumulate floats."""

from __future__ import annotations

from decimal import ROUND_HALF_EVEN, Decimal

MICRO = 1_000_000

__all__ = ["MICRO", "to_micro", "from_micro"]


def to_micro(amount: Decimal | str | int | float) -> int:
    """Convert an amount to integer micro-USD, rounding half to even."""
    if isinstance(amount, float):
        amount = repr(amount)
    value = Decimal(str(amount)) * MICRO
    return int(value.quantize(Decimal("1"), rounding=ROUND_HALF_EVEN))


def from_micro(micro: int) -> Decimal:
    return (Decimal(micro) / MICRO).quantize(Decimal("0.000001"))

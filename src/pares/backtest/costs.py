"""Cost model for the paper walk-forward.

The model is deliberately conservative and explicit:

* fees are taker on every fill (four fills per pair operation);
* slippage is a linear impact on order notional over the symbol's ADV, with a
  floor and a cap; the stress run multiplies the base impact;
* funding uses the realized rate when the interval is covered, otherwise the
  configured adverse additive rate on every leg;
* borrow is zero because the first walk-forward trades perp against perp.

Money leaving the portfolio is integer micro-USD. Prices and quantities stay in
float because they are market data, not accounting balances.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from decimal import Decimal

from pares.config.models import Costs
from pares.domain.money import from_micro, to_micro


@dataclass(frozen=True, slots=True)
class CostModel:
    taker_fee: float
    slippage_alpha: float
    slippage_floor_bps: float
    slippage_cap_bps: float
    slippage_stress_multiplier: float
    funding_conservative_8h: float
    borrow_daily: float
    stress: bool = False

    @classmethod
    def from_config(cls, costs: Costs, *, stress: bool = False) -> "CostModel":
        perp = costs.fees.okx.perp
        return cls(
            taker_fee=perp.taker,
            slippage_alpha=costs.slippage.alpha,
            slippage_floor_bps=costs.slippage.floor_bps,
            slippage_cap_bps=costs.slippage.cap_bps,
            slippage_stress_multiplier=costs.slippage.stress_multiplier,
            funding_conservative_8h=costs.funding.conservative_8h_rate,
            borrow_daily=costs.borrow.assumed_daily_rate,
            stress=stress,
        )

    def scaled(self, factor: float) -> "CostModel":
        """Fees and slippage multiplied, everything else unchanged.

        The sensitivity table asks what happens when the exchange takes more or
        less than the assumed fee and the impact is bigger or smaller. Funding
        and borrow are not fee assumptions, so they stay put.
        """
        if not factor > 0:
            raise ValueError(f"cost scale must be positive, got {factor!r}")
        return replace(
            self,
            taker_fee=self.taker_fee * factor,
            slippage_alpha=self.slippage_alpha * factor,
            slippage_floor_bps=self.slippage_floor_bps * factor,
            slippage_cap_bps=self.slippage_cap_bps * factor,
        )

    def fee_micro(self, notional_micro: int) -> int:
        """Taker fee on one fill, rounded once to micro-USD."""
        if notional_micro <= 0:
            raise ValueError("notional_micro must be positive")
        fee = from_micro(notional_micro) * Decimal(str(self.taker_fee))
        return to_micro(fee)

    def slippage_bps(self, *, notional_usd: float, adv_usd: float) -> float:
        """Linear impact in basis points, floored and capped.

        ``alpha * notional / ADV`` is intentionally simple: the first
        walk-forward does not have 1-minute data to calibrate a square-root
        impact curve, and a floor is more honest than a fake precision.
        """
        if notional_usd <= 0:
            raise ValueError("notional_usd must be positive")
        if adv_usd <= 0:
            raw = self.slippage_cap_bps
        else:
            raw = self.slippage_alpha * (notional_usd / adv_usd) * 10_000.0
        bps = min(self.slippage_cap_bps, max(self.slippage_floor_bps, raw))
        if self.stress:
            bps = min(self.slippage_cap_bps, bps * self.slippage_stress_multiplier)
        return float(bps)

    def fill_price(self, open_price: float, *, side: int, bps: float, closing: bool) -> float:
        """Fill price for a leg; ``side=+1`` is long, ``-1`` is short.

        Entry: a buyer pays up, a seller receives less. Closing: a long sells
        down, a short buys up. Slippage always hurts the trader.
        """
        if side not in (-1, 1):
            raise ValueError("side must be +1 or -1")
        if open_price <= 0:
            raise ValueError("open_price must be positive")
        direction = -side if closing else side
        return open_price * (1.0 + direction * bps / 10_000.0)

    def slippage_micro(self, *, open_price: float, fill_price: float, qty: float) -> int:
        """Slippage cost of one fill, always non-negative for reporting."""
        if qty <= 0:
            raise ValueError("qty must be positive")
        return to_micro(abs(fill_price - open_price) * qty)

    def funding_cost_micro(
        self,
        *,
        notional_micro: int,
        side: int,
        rate: float,
        conservative: bool,
    ) -> int:
        """Funding cash flow for one leg at one settlement.

        Conservative mode charges ``|rate|`` to every leg, whatever its side:
        it cannot be gamed by assuming the portfolio is always on the receiving
        side. Realized mode uses the usual long-pays-positive convention.
        """
        if notional_micro <= 0:
            raise ValueError("notional_micro must be positive")
        if side not in (-1, 1):
            raise ValueError("side must be +1 or -1")
        notional = from_micro(notional_micro)
        if conservative:
            cash = -Decimal(str(abs(rate))) * notional
        else:
            cash = -Decimal(side) * Decimal(str(rate)) * notional
        return to_micro(cash)

    def borrow_micro(self, *, notional_micro: int, days: float) -> int:
        """Borrow cost for a short spot leg. Zero for perp-perp."""
        if notional_micro <= 0:
            raise ValueError("notional_micro must be positive")
        if days < 0:
            raise ValueError("days cannot be negative")
        return to_micro(from_micro(notional_micro) * Decimal(str(self.borrow_daily)) * Decimal(str(days)))


def funding_events(start_ms: int, end_ms: int, *, interval_h: int = 8) -> list[int]:
    """UTC settlements in ``(start_ms, end_ms]``.

    The anchor is the Unix epoch, which is a multiple of both 4 h and 8 h, so
    the generated grid matches the venues' 00/04/08/... UTC schedule.
    """
    if interval_h <= 0:
        raise ValueError("interval_h must be positive")
    if end_ms <= start_ms:
        return []
    step = interval_h * 3_600_000
    first = (start_ms // step + 1) * step
    return list(range(first, end_ms + 1, step))

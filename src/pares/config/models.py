"""Typed configuration with the invariants that actually matter.

The paper-mode guard lives here rather than in a comment: a configuration with
``live_enabled: true`` cannot even be constructed without an explicit
``ALLOW_LIVE=1`` in the environment.
"""

from __future__ import annotations

import os
from typing import Literal

from pydantic import BaseModel, Field, model_validator


class HttpSettings(BaseModel):
    timeout_s: float = 20.0
    max_retries: int = 4
    user_agent: str = "pares-research/0.1 (paper)"


class RateLimitSpec(BaseModel):
    capacity: int = Field(gt=0)
    period_s: float = Field(gt=0)


class Settings(BaseModel):
    mode: Literal["paper"] = "paper"
    live_enabled: bool = False
    capital_usd: float = Field(default=20_000.0, gt=0)
    primary_venue: Literal["okx", "gate"] = "okx"
    secondary_venue: Literal["okx", "gate"] = "gate"

    lake_dir: str = "data/lake"
    ledger_path: str = "data/ledger/pares.sqlite"
    quality_dir: str = "data/quality"
    reports_dir: str = "data/reports"

    app_port: int = Field(default=8088, ge=1024, le=65535)

    http: HttpSettings = Field(default_factory=HttpSettings)
    rate_limits: dict[str, RateLimitSpec] = Field(default_factory=dict)

    @model_validator(mode="after")
    def _paper_guard(self) -> "Settings":
        if self.live_enabled and os.environ.get("ALLOW_LIVE") != "1":
            raise ValueError(
                "live_enabled=true requires ALLOW_LIVE=1 and a signed OOS approval file"
            )
        if self.mode != "paper" and not self.live_enabled:
            raise ValueError("mode must be 'paper' while live_enabled is false")
        return self


class SymbolSpec(BaseModel):
    symbol: str
    group: str
    okx_spot: str | None = None
    okx_perp: str | None = None

    @model_validator(mode="after")
    def _defaults(self) -> "SymbolSpec":
        if self.okx_spot is None:
            self.okx_spot = f"{self.symbol}-USDT"
        if self.okx_perp is None:
            self.okx_perp = f"{self.symbol}-USDT-SWAP"
        return self

    def spot_id(self, venue: str) -> str:
        return self.okx_spot if venue == "okx" else f"{self.symbol}_USDT"

    def perp_id(self, venue: str) -> str:
        return self.okx_perp if venue == "okx" else f"{self.symbol}_USDT"


class UniverseFilters(BaseModel):
    min_adv_usd: float = Field(default=25_000_000.0, gt=0)
    min_listed_days: int = Field(default=365, ge=0)
    require_spot_and_perp: bool = True


class Universe(BaseModel):
    venue: str = "okx"
    quote: str = "USDT"
    universe_filters: UniverseFilters = Field(default_factory=UniverseFilters)
    symbols: list[SymbolSpec]

    @model_validator(mode="after")
    def _unique(self) -> "Universe":
        names = [s.symbol for s in self.symbols]
        if len(names) != len(set(names)):
            raise ValueError("duplicate symbols in universe")
        if not names:
            raise ValueError("universe cannot be empty")
        return self

    def by_symbol(self) -> dict[str, SymbolSpec]:
        return {s.symbol: s for s in self.symbols}


class FeeTier(BaseModel):
    taker: float = Field(ge=0, le=0.01)
    maker: float = Field(ge=0, le=0.01)


class VenueFees(BaseModel):
    spot: FeeTier
    perp: FeeTier


class Fees(BaseModel):
    okx: VenueFees
    gate: VenueFees


class SlippageModel(BaseModel):
    alpha: float = Field(default=0.15, gt=0)
    floor_bps: float = Field(default=1.0, ge=0)
    cap_bps: float = Field(default=50.0, gt=0)
    stress_multiplier: float = Field(default=2.0, ge=1.0)


class BorrowCost(BaseModel):
    assumed_daily_rate: float = Field(default=0.0002, ge=0)
    source: str = "assumed"


class FundingCost(BaseModel):
    conservative_8h_rate: float = Field(default=0.0001, ge=0)


class Costs(BaseModel):
    fees: Fees
    slippage: SlippageModel = Field(default_factory=SlippageModel)
    borrow: BorrowCost = Field(default_factory=BorrowCost)
    funding: FundingCost = Field(default_factory=FundingCost)


class WalkForward(BaseModel):
    is_days: int = Field(default=180, gt=0)
    oos_days: int = Field(default=30, gt=0)
    step_days: int = Field(default=30, gt=0)

    @model_validator(mode="after")
    def _no_overlap(self) -> "WalkForward":
        if self.step_days < self.oos_days:
            raise ValueError("step_days must be >= oos_days (windows must not overlap)")
        return self


class SelectionParams(BaseModel):
    min_daily_corr: float = Field(default=0.5, ge=-1, le=1)
    eg_alpha: float = Field(default=0.05, gt=0, lt=1)
    fdr_q: float = Field(default=0.10, gt=0, lt=1)
    max_half_life_days: float = Field(default=30.0, gt=0)
    min_half_life_hours: float = Field(default=2.0, gt=0)
    beta_divergence_flag: float = Field(default=0.20, gt=0)


class RiskParams(BaseModel):
    max_pairs: int = Field(default=5, ge=1)
    per_pair_gross_pct: float = Field(default=0.10, gt=0, le=0.5)
    aggregate_stop_risk_usd: float = Field(default=500.0, gt=0)
    min_free_margin_pct: float = Field(default=0.40, gt=0, lt=1)
    stops_budget: int = Field(default=8, ge=1)


class KillParams(BaseModel):
    max_drawdown_usd: float = Field(default=1_000.0, gt=0)
    per_pair_drawdown_usd: float = Field(default=300.0, gt=0)
    min_net_cost_ratio: float = Field(default=2.0, gt=0)
    min_closed_trades: int = Field(default=40, ge=1)
    min_oos_days: int = Field(default=60, ge=1)


class Strategy(BaseModel):
    entry_z: float = 2.0
    exit_z: float = 0.5
    stop_z: float = 3.5
    time_stop_days: int = Field(default=7, gt=0)
    time_stop_sweep_days: list[int] = Field(default_factory=lambda: [5, 7, 10])
    neutrality: Literal["dollar", "beta"] = "dollar"

    walkforward: WalkForward = Field(default_factory=WalkForward)
    selection: SelectionParams = Field(default_factory=SelectionParams)
    risk: RiskParams = Field(default_factory=RiskParams)
    kill: KillParams = Field(default_factory=KillParams)

    @model_validator(mode="after")
    def _threshold_order(self) -> "Strategy":
        if not (self.exit_z < self.entry_z < self.stop_z):
            raise ValueError("thresholds must satisfy exit_z < entry_z < stop_z")
        if self.entry_z <= 0:
            raise ValueError("entry_z must be positive")
        if self.time_stop_days not in self.time_stop_sweep_days:
            self.time_stop_sweep_days = sorted({*self.time_stop_sweep_days, self.time_stop_days})
        return self

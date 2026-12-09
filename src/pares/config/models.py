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
    universe_dir: str = "data/universe"
    evidence_dir: str = "docs/evidence"

    app_port: int = Field(default=8088, ge=1024, le=65535)

    http: HttpSettings = Field(default_factory=HttpSettings)
    rate_limits: dict[str, RateLimitSpec] = Field(default_factory=dict)

    @model_validator(mode="after")
    def _paper_guard(self) -> "Settings":
        if self.live_enabled and os.environ.get("ALLOW_LIVE") != "1":
            raise ValueError(
                "live_enabled=true requires ALLOW_LIVE=1; this repository has no live execution path"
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
        # El validador rellena los dos campos, pero el tipo sigue siendo
        # opcional: sin la alternativa, un `SymbolSpec` construido sin pasar por
        # el validador devolveria None y el id acabaria como la cadena "None".
        if venue != "okx":
            return f"{self.symbol}_USDT"
        return self.okx_spot or f"{self.symbol}-USDT"

    def perp_id(self, venue: str) -> str:
        if venue != "okx":
            return f"{self.symbol}_USDT"
        return self.okx_perp or f"{self.symbol}-USDT-SWAP"


class UniverseFilters(BaseModel):
    min_adv_usd: float = Field(default=25_000_000.0, gt=0)
    # The lake starts with the first window, so the ADV is measured on the first
    # ``adv_days`` of each IS window, not on pre-window history that is absent.
    adv_days: int = Field(default=30, ge=7)
    min_adv_days: int = Field(default=25, ge=1)
    min_listed_days: int = Field(default=365, ge=0)
    require_spot_and_perp: bool = True

    @model_validator(mode="after")
    def _adv_coverage(self) -> "UniverseFilters":
        if self.min_adv_days > self.adv_days:
            raise ValueError("min_adv_days cannot exceed adv_days")
        return self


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

    @model_validator(mode="after")
    def _floor_below_cap(self) -> "SlippageModel":
        # Con el piso por encima del techo, `min(cap, max(floor, raw))` devuelve
        # siempre el techo: el alfa y el piso desaparecen y el coste parece
        # calibrado cuando en realidad es una constante.
        if self.floor_bps > self.cap_bps:
            raise ValueError("slippage floor_bps cannot exceed cap_bps")
        return self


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
    max_half_life_days: float = Field(default=5.0, gt=0)
    min_half_life_hours: float = Field(default=2.0, gt=0)
    # A 180-day IS has 72 % ADF/KPSS-only power at 5 d, 47 % at 8 d and 6 % at
    # 30 d; the full funnel is lower. The operational cap is 5 d; 8 d is the
    # absolute ceiling and a longer IS is required to raise it.
    adf_kpss_ceiling_days: float = Field(default=8.0, gt=0)
    adf_alpha: float = Field(default=0.05, gt=0, lt=1)
    kpss_alpha: float = Field(default=0.05, gt=0, lt=1)
    min_phi_tstat: float = Field(default=-3.0, lt=0)
    # R/S at n=180 is biased (H~0.62 on white noise); no Hurst estimator is
    # applied until Anis-Lloyd/DFA is implemented and calibrated.
    hurst_filter: Literal["off"] = "off"
    # The traded spread is always A -> B in universe order. The reverse EG
    # p-value is reported and flagged, never used to choose the direction.
    eg_direction: Literal["fixed"] = "fixed"
    require_bidirectional: bool = False
    reverse_eg_alpha: float = Field(default=0.10, gt=0, lt=1)
    beta_divergence_flag: float = Field(default=0.20, gt=0)
    # exclude: drop from the shortlist. flag: keep but mark, for an OOS-only
    # reduced-size variant; it is not the default.
    beta_divergence_action: Literal["exclude"] = "exclude"
    # A simple regime gate: no new pairs while BTC has lost more than the
    # configured share over the trend window. The gate is measured in the IS
    # window and does not use OOS closes.
    regime_filter: bool = True
    regime_symbol: str = "BTC"
    regime_trend_days: int = Field(default=30, ge=7)
    regime_max_drawdown_pct: float = Field(default=0.20, gt=0, lt=1)

    @model_validator(mode="after")
    def _gate_ceiling(self) -> "SelectionParams":
        if self.max_half_life_days > self.adf_kpss_ceiling_days:
            raise ValueError(
                "max_half_life_days exceeds adf_kpss_ceiling_days; "
                "lengthen the IS or raise both explicitly"
            )
        return self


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

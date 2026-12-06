from pathlib import Path

import pytest
from pydantic import ValidationError

from pares.config.loaders import load_config
from pares.config.models import Settings, SlippageModel, Strategy, SymbolSpec, UniverseFilters


def test_live_mode_is_refused_without_explicit_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("ALLOW_LIVE", raising=False)
    with pytest.raises(ValidationError):
        Settings(live_enabled=True)


def test_live_mode_requires_the_env_flag(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ALLOW_LIVE", "1")
    settings = Settings(live_enabled=True)
    assert settings.live_enabled is True


def test_thresholds_must_be_ordered() -> None:
    with pytest.raises(ValidationError):
        Strategy(entry_z=0.4, exit_z=0.5, stop_z=3.5)


def test_step_cannot_be_shorter_than_oos() -> None:
    with pytest.raises(ValidationError):
        Strategy.model_validate(
            {"entry_z": 2.0, "walkforward": {"is_days": 180, "oos_days": 30, "step_days": 10}}
        )


def test_repository_config_loads_and_matches_the_design() -> None:
    cfg = load_config(Path("config"))
    assert cfg.settings.capital_usd == 20_000
    assert cfg.settings.live_enabled is False
    assert len(cfg.universe.symbols) == 23
    assert cfg.strategy.entry_z == 2.0
    assert cfg.strategy.exit_z == 0.5
    assert cfg.strategy.stop_z == 3.5
    assert cfg.strategy.kill.max_drawdown_usd == 1_000
    assert cfg.strategy.risk.aggregate_stop_risk_usd == 500


def test_gate_decisions_are_pinned_in_config() -> None:
    selection = load_config(Path("config")).strategy.selection
    assert selection.hurst_filter == "off"
    assert selection.max_half_life_days == 5.0
    assert selection.adf_kpss_ceiling_days == 8.0
    assert selection.eg_direction == "fixed"
    assert selection.require_bidirectional is False
    assert selection.reverse_eg_alpha == 0.10
    assert selection.min_phi_tstat == -3.0
    assert selection.beta_divergence_action == "exclude"


def test_universe_rule_is_pinned_in_config() -> None:
    cfg = load_config(Path("config"))
    filters = cfg.universe.universe_filters
    assert filters.min_adv_usd == 25_000_000
    assert filters.adv_days == 30
    assert filters.min_adv_days == 25
    assert filters.min_listed_days == 365
    assert filters.require_spot_and_perp is True
    assert cfg.settings.universe_dir == "data/universe"


def test_adv_coverage_cannot_exceed_the_window() -> None:
    with pytest.raises(ValidationError):
        UniverseFilters(adv_days=10, min_adv_days=11)


def test_gate_cannot_exceed_the_adf_kpss_ceiling() -> None:
    with pytest.raises(ValidationError):
        Strategy(
            selection={
                "max_half_life_days": 30.0,
                "adf_kpss_ceiling_days": 8.0,
            }
        )


def test_hurst_cannot_be_enabled_without_an_estimator() -> None:
    with pytest.raises(ValidationError):
        Strategy(selection={"hurst_filter": "on"})


def test_slippage_floor_cannot_exceed_the_cap() -> None:
    with pytest.raises(ValidationError):
        SlippageModel(floor_bps=60.0, cap_bps=50.0)


def test_symbol_ids_never_return_none_when_defaults_were_not_filled() -> None:
    spec = SymbolSpec.model_construct(symbol="BTC", group="majors")
    assert spec.spot_id("okx") == "BTC-USDT"
    assert spec.perp_id("okx") == "BTC-USDT-SWAP"
    assert spec.spot_id("gate") == "BTC_USDT"

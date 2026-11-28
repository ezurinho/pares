from pathlib import Path

import pytest
from pydantic import ValidationError

from pares.config.loaders import load_config
from pares.config.models import Settings, Strategy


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

from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest
from typer.testing import CliRunner

from pares.backtest.costs import CostModel
from pares.backtest.positive_control import (
    PLANTED_PAIR,
    SyntheticSpec,
    positive_control_payload,
    run_positive_control,
)
from pares.backtest.runner import render_markdown, study_payload
from pares.backtest.walkforward import EngineParams
from pares.cli import app
from pares.config.loaders import AppConfig, load_config
from pares.evidence import write_inventory


@pytest.fixture(scope="module")
def cfg() -> AppConfig:
    return load_config(Path("config"))


@pytest.fixture(scope="module")
def control(cfg: AppConfig):
    return run_positive_control(cfg)


def test_positive_control_recovers_the_planted_edge(control) -> None:
    result = control
    assert result.passed, [check.detail for check in result.checks]
    assert result.real_autopsy_interpretable
    assert result.planted_pair is not None
    assert {result.planted_pair.a, result.planted_pair.b} == set(PLANTED_PAIR)
    assert result.planted_pair.beta == pytest.approx(1.0, abs=0.25)
    assert result.planted_pair.half_life_days == pytest.approx(2.0, abs=1.0)
    assert len(result.windows) == 41
    assert result.base is not None
    assert result.stress is not None
    assert result.base.trades_count >= 10
    assert result.base.net_usd > 0
    assert result.base.costs_usd > 0
    assert result.gross_usd > result.base.costs_usd
    assert result.stress.net_usd > 0
    assert result.base_sharpe > 0
    assert result.stress_sharpe > 0
    assert result.lookahead_ok


def test_the_same_panel_without_the_planted_edge_is_not_selected(control) -> None:
    result = control
    assert result.negative_selected_windows == ()
    assert result.negative_trades == 0
    assert result.negative_net_usd == 0
    assert any(
        check.label == "The selection does not add pairs outside the control"
        and check.passed
        for check in result.checks
    )


def test_control_reaches_the_study_payload_and_markdown(
    cfg: AppConfig,
    control,
) -> None:
    assert control.study is not None
    payload = study_payload(
        control.study,
        costs=CostModel.from_config(cfg.costs),
        engine=EngineParams.from_config(cfg),
        positive_control=positive_control_payload(control),
    )
    assert payload["positive_control"]["kind"] == "positive_control"
    assert payload["positive_control"]["passed"] is True
    text = render_markdown(payload)
    assert "## Synthetic positive control" in text
    assert "real autopsy interpretable" in text


def test_control_payload_is_marked_as_a_control_not_a_trial(control) -> None:
    payload = positive_control_payload(control)
    assert payload["kind"] == "positive_control"
    assert payload["passed"] is True
    assert payload["real_autopsy_interpretable"] is True
    assert payload["synthetic"]["windows"] == 41
    assert payload["synthetic"]["oos_days"] == 30
    assert payload["engine"]["kill_passed"] is True
    assert "does not read the lake" in " ".join(payload["limits"]).lower()


def test_a_planted_edge_too_small_to_cover_costs_fails_the_control(
    cfg: AppConfig,
) -> None:
    result = run_positive_control(
        cfg,
        spec=SyntheticSpec(
            windows=1,
            oos_days=30,
            step_days=30,
            spread_sd=0.0001,
        ),
    )
    assert not result.passed
    assert not result.real_autopsy_interpretable
    assert any(not check.passed for check in result.checks)


def test_walkforward_refuses_to_run_after_a_failed_control(
    cfg: AppConfig,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    failed = run_positive_control(
        cfg,
        spec=SyntheticSpec(
            windows=1,
            oos_days=30,
            step_days=30,
            spread_sd=0.0001,
        ),
    )
    assert not failed.passed
    monkeypatch.setattr(
        "pares.backtest.positive_control.run_positive_control",
        lambda *args, **kwargs: failed,
    )
    result = CliRunner().invoke(
        app,
        ["walkforward", "--config-dir", "config", "--no-save"],
    )
    assert result.exit_code == 1
    assert "blocked" in result.output.lower()


def test_walkforward_controls_the_requested_plan(
    control,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    captured: dict[str, object] = {}

    def fake_control(cfg, *, spec):
        captured["spec"] = spec
        return control

    monkeypatch.setattr(
        "pares.backtest.positive_control.run_positive_control",
        fake_control,
    )
    monkeypatch.setattr("pares.cli_helpers.load_latest_snapshot", lambda *args, **kwargs: None)
    result = CliRunner().invoke(
        app,
        [
            "walkforward",
            "--config-dir",
            "config",
            "--no-save",
            "--windows",
            "3",
            "--is-days",
            "60",
            "--oos-days",
            "10",
            "--step-days",
            "10",
            "--no-kill",
        ],
    )
    assert result.exit_code == 1
    spec = captured["spec"]
    assert spec.windows == 3
    assert spec.is_days == 60
    assert spec.oos_days == 10
    assert spec.step_days == 10
    assert spec.kill_enabled is False


def test_custom_diagnostic_plan_is_not_blocked_by_the_control(
    cfg: AppConfig,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    failed = run_positive_control(
        cfg,
        spec=SyntheticSpec(
            windows=1,
            oos_days=30,
            step_days=30,
            spread_sd=0.0001,
        ),
    )
    monkeypatch.setattr(
        "pares.backtest.positive_control.run_positive_control",
        lambda *args, **kwargs: failed,
    )
    monkeypatch.setattr("pares.cli_helpers.load_latest_snapshot", lambda *args, **kwargs: None)
    result = CliRunner().invoke(
        app,
        [
            "walkforward",
            "--config-dir",
            "config",
            "--no-save",
            "--windows",
            "3",
            "--is-days",
            "60",
            "--oos-days",
            "10",
            "--step-days",
            "10",
        ],
    )
    assert result.exit_code == 1
    assert "blocked" not in result.output.lower()
    assert "not interpretable" in result.output.lower()


def test_walkforward_proceeds_past_a_passing_control(
    control,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        "pares.backtest.positive_control.run_positive_control",
        lambda *args, **kwargs: control,
    )
    monkeypatch.setattr("pares.cli_helpers.load_latest_snapshot", lambda *args, **kwargs: None)
    result = CliRunner().invoke(
        app,
        ["walkforward", "--config-dir", "config", "--no-save"],
    )
    assert result.exit_code == 1
    assert "blocked" not in result.output.lower()
    assert "Synthetic positive control: PASS" in result.output
    assert "no instruments snapshot" in result.output.lower()


def test_positive_control_command_prints_the_control(
    control,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        "pares.backtest.positive_control.run_positive_control",
        lambda *args, **kwargs: control,
    )
    result = CliRunner().invoke(app, ["positive-control", "--no-save"])
    assert result.exit_code == 0
    assert "Synthetic positive control: PASS" in result.output
    assert "real autopsy interpretable" in result.output


def test_positive_control_save_stays_outside_the_trial_inventory(
    control,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    config_dir = tmp_path / "config"
    shutil.copytree(Path("config"), config_dir)
    monkeypatch.setattr(
        "pares.backtest.positive_control.run_positive_control",
        lambda *args, **kwargs: control,
    )
    result = CliRunner().invoke(
        app,
        ["positive-control", "--config-dir", str(config_dir)],
    )
    assert result.exit_code == 0
    controls = tmp_path / "data" / "reports" / "controls"
    files = sorted(controls.glob("*.json"))
    assert len(files) == 1
    payload = json.loads(files[0].read_text(encoding="utf-8"))
    assert payload["kind"] == "positive_control"
    assert payload["passed"] is True
    _, _, inventory = write_inventory(
        tmp_path / "data" / "reports",
        tmp_path / "docs" / "evidence",
    )
    assert inventory["summary"]["trials_total"] == 0


def test_spec_rejects_an_impossible_window() -> None:
    with pytest.raises(ValueError):
        SyntheticSpec(is_days=5)

from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest
from typer.testing import CliRunner

from pares.cli import app
from pares.evidence import (
    MANIFEST_LABELS,
    EvidenceError,
    age_label,
    collect_config_hashes,
    freeze_config,
    inventory_issues,
    inventory_logs,
    inventory_reports,
    present_manifests,
    record_run,
    report_meta,
    verify_freeze,
    write_inventory,
)
from pares.manifest import build_manifest, sidecar_path, write_manifest


def _write(path: Path, payload: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload), encoding="utf-8")


def _report_with_manifest(
    tmp_path: Path, *, manifest: bool = True
) -> Path:
    reports = tmp_path / "reports"
    report = reports / "walkforward_okx_perp_2023-01-01_41w.json"
    evidence = report_meta(
        Path("config"), Path("."), command="pares walkforward --from 2023-01-01"
    )
    _write(report, {"meta": {"evidence": evidence}, "performance": {"base": {}}})
    if manifest:
        write_manifest(
            report,
            build_manifest(evidence, kind="walkforward", report_path=report),
        )
    return report


def test_inventory_flags_a_report_edited_after_its_manifest(tmp_path: Path) -> None:
    report = _report_with_manifest(tmp_path)
    _write(report, {"meta": {}, "performance": {"base": {}, "stress": {}}})

    payload = inventory_reports(tmp_path / "reports")
    summary = payload["summary"]

    assert summary["manifests_checked"] == 0
    assert summary["manifests_invalid"] == 1
    assert any("manifest" in issue for issue in inventory_issues(payload))


def test_inventory_flags_a_report_with_evidence_but_no_manifest(tmp_path: Path) -> None:
    _report_with_manifest(tmp_path, manifest=False)

    payload = inventory_reports(tmp_path / "reports")
    summary = payload["summary"]

    assert summary["manifests_missing"] == 1
    assert any("manifest" in issue for issue in inventory_issues(payload))


def test_inventory_does_not_count_manifest_sidecars_as_reports(tmp_path: Path) -> None:
    report = _report_with_manifest(tmp_path, manifest=True)

    payload = inventory_reports(tmp_path / "reports")

    assert payload["summary"]["reports"] == 1
    assert payload["summary"]["manifests_checked"] == 1
    assert [item["path"] for item in payload["reports"]] == [report.name]
    assert payload["manifests"]["statuses"] == {report.name: "ok"}


def test_presenter_returns_counts_labels_and_hint_together(tmp_path: Path) -> None:
    report = _report_with_manifest(tmp_path, manifest=True)
    shutil.copyfile(report, report.with_name("walkforward_missing.json"))

    presented = present_manifests(inventory_reports(tmp_path / "reports"))

    assert presented["counts"] == {"ok": 1, "missing": 1, "invalid": 0, "absent": 0}
    assert {row["report"]: row["label"] for row in presented["rows"]} == {
        report.name: MANIFEST_LABELS["ok"]["label"],
        "walkforward_missing.json": MANIFEST_LABELS["missing"]["label"],
    }
    assert all(
        row["tone"] == MANIFEST_LABELS[row["status"]]["tone"]
        for row in presented["rows"]
    )
    assert {row["report"]: row["age"] for row in presented["rows"]} == {
        report.name: "<1h",
        "walkforward_missing.json": "unknown",
    }
    assert all(row["modified_at"] for row in presented["rows"])
    assert "pares evidence manifests --write" in presented["hint"]


def test_age_label_reports_minutes_hours_and_days() -> None:
    now = 1_800_000_000.0

    assert age_label(now - 30, now) == "<1h"
    assert age_label(now - 3600, now) == "1h"
    assert age_label(now - 7200 - 5, now) == "2h"
    assert age_label(now - 86400, now) == "1d"
    assert age_label(now - 2 * 86400 - 5, now) == "2d"


def test_age_label_is_unknown_without_a_usable_mtime() -> None:
    now = 1_800_000_000.0

    assert age_label(None, now) == "unknown"
    assert age_label(float("nan"), now) == "unknown"
    assert age_label(now + 120, now) == "unknown"
    assert age_label(now + 30, now) == "<1h"


def _manifests_args(tmp_path: Path) -> list[str]:
    return [
        "evidence",
        "manifests",
        "--reports-dir",
        str(tmp_path / "reports"),
        "--config-dir",
        "config",
    ]


def test_manifests_check_fails_and_write_fixes_a_missing_sidecar(
    tmp_path: Path,
) -> None:
    report = _report_with_manifest(tmp_path, manifest=False)
    runner = CliRunner()

    failed = runner.invoke(app, [*_manifests_args(tmp_path), "--check"])
    assert failed.exit_code == 1
    assert "1 missing" in failed.stdout
    assert not sidecar_path(report).is_file()

    fixed = runner.invoke(app, [*_manifests_args(tmp_path), "--write"])
    assert fixed.exit_code == 0
    assert sidecar_path(report).is_file()

    clean = runner.invoke(app, [*_manifests_args(tmp_path), "--check"])
    assert clean.exit_code == 0
    assert "0 missing" in clean.stdout


def test_manifests_on_an_empty_archive_passes(tmp_path: Path) -> None:
    (tmp_path / "reports").mkdir()

    result = CliRunner().invoke(app, [*_manifests_args(tmp_path), "--check"])

    assert result.exit_code == 0
    assert "0 missing" in result.stdout


def test_manifests_do_not_hide_an_edited_report(tmp_path: Path) -> None:
    report = _report_with_manifest(tmp_path)
    payload = json.loads(report.read_text(encoding="utf-8"))
    payload["performance"] = {"base": {}, "stress": {}}
    report.write_text(json.dumps(payload), encoding="utf-8")

    inventory = inventory_reports(tmp_path / "reports")

    assert inventory["summary"]["manifests_invalid"] == 1
    assert any("manifest" in issue for issue in inventory_issues(inventory))



def _walkforward(performance: dict[str, object], *, preregistration: bool = True) -> dict:
    meta = {"generated": "2026-11-28", "commit": "abc123"}
    if preregistration:
        meta["preregistration"] = "docs/preregistration.md"
    return {
        "meta": meta,
        "performance": performance,
        "summary": {
            "net_usd": -977.18,
            "net_return": -0.0489,
            "trades": 195,
            "max_drawdown": 1000.8,
            "active_windows": 1,
            "verdict": "no concluyente",
        },
    }


def test_inventory_check_flags_a_registry_entry_without_report(tmp_path: Path) -> None:
    reports = tmp_path / "reports"
    _write(
        reports / "walkforward_okx_perp_2023-01-01_41w.json",
        _walkforward({"base": {}}),
    )
    registry = tmp_path / "runs.jsonl"
    registry.write_text(
        json.dumps(
            {
                "run_id": "run-missing",
                "report": "deleted.json",
                "report_sha256": "0" * 64,
            }
        )
        + "\n",
        encoding="utf-8",
    )

    payload = inventory_reports(reports, registry_path=registry)

    assert payload["summary"]["registry_only"] == 1
    assert inventory_issues(payload) == [
        "registry entries without a report: 1"
    ]


def test_inventory_check_accepts_an_empty_registry(tmp_path: Path) -> None:
    reports = tmp_path / "reports"
    _write(reports / "screen_okx_perp.json", {"window": {"days": 180}})

    payload = inventory_reports(reports)

    assert inventory_issues(payload) == []


def test_inventory_check_is_read_only_and_fails_on_drift(tmp_path: Path) -> None:
    config = tmp_path / "config"
    shutil.copytree(Path("config"), config)
    reports = tmp_path / "reports"
    _write(reports / "screen_okx_perp.json", {"window": {"days": 180}})
    evidence = tmp_path / "evidence"
    evidence.mkdir()
    (evidence / "runs.jsonl").write_text(
        json.dumps(
            {"run_id": "run-missing", "report": "gone.json", "report_sha256": "0" * 64}
        )
        + "\n",
        encoding="utf-8",
    )

    result = CliRunner().invoke(
        app,
        [
            "evidence",
            "inventory",
            "--check",
            "--reports-dir",
            str(reports),
            "--out-dir",
            str(evidence),
            "--config-dir",
            str(config),
        ],
    )

    assert result.exit_code == 1
    assert not (evidence / "trials.json").exists()
    assert not (evidence / "trials.md").exists()
    assert "registry entries without a report: 1" in result.stdout


def test_inventory_separates_oos_from_is_diagnostics(tmp_path: Path) -> None:
    reports = tmp_path / "reports"
    main_report = _walkforward(
        {"base": {}, "stress": {}, "delay_2_bars": {}, "realized": {}}
    )
    main_report["windows"] = [{"max_drawdown_usd": 1004.02}]
    _write(reports / "walkforward_okx_perp_2023-01-01_41w.json", main_report)
    _write(
        reports / "walkforward_okx_perp_2023-01-01_41w_nokill.json",
        _walkforward({"base": {}, "stress": {}, "delay_2_bars": {}, "realized": {}}),
    )
    _write(
        reports / "stability_okx_perp.json",
        {
            "meta": {"generated": "2026-11-28", "commit": "def456"},
            "windows": [{"index": 0}],
            "sensitivity": [{"label": "a"}, {"label": "b"}],
            "power": [{"half_life": 1.0}],
            "verdict": "sin persistencia",
        },
    )
    _write(
        reports / "screen_okx_perp.json",
        {"window": {"days": 180, "symbols": 13}, "stages": {"pairs_total": 78, "passed": 2}},
    )
    (reports / "broken.json").write_text("{no es json", encoding="utf-8")
    (reports / "walkforward_run.log").write_text("failed before JSON\n", encoding="utf-8")

    payload = inventory_reports(reports)
    summary = payload["summary"]

    assert summary["run_logs"] == 1
    assert summary["logs_without_manifest"] == 1
    assert summary["reports"] == 5
    assert summary["unreadable_reports"] == 1
    assert summary["oos_performance_trials"] == 8
    assert summary["pre_registered_oos_trials"] == 4
    assert summary["exploratory_oos_trials"] == 4
    assert summary["is_selection_trials"] == 1
    assert summary["is_sensitivity_trials"] == 4
    assert summary["trials_total"] == 13

    by_path = {report["path"]: report for report in payload["reports"]}
    main = by_path["walkforward_okx_perp_2023-01-01_41w.json"]
    assert main["pre_registered"] is True
    assert main["metrics"]["max_drawdown_usd"] == 1004.02
    assert main["metrics"]["max_drawdown_source"] == "windows"
    assert by_path["walkforward_okx_perp_2023-01-01_41w_nokill.json"]["pre_registered"] is False
    assert by_path["broken.json"]["error"] is not None


def test_screen_provenance_is_recorded_in_the_nested_shape(tmp_path: Path) -> None:
    config = tmp_path / "config"
    config.mkdir()
    for name in ("settings.yaml", "universe.yaml", "costs.yaml", "strategy.yaml"):
        (config / name).write_text(f"# {name}\nvalue: 1\n", encoding="utf-8")
    source = tmp_path / "src" / "pares"
    source.mkdir(parents=True)
    (source / "strategy.py").write_text("VALUE = 1\n", encoding="utf-8")
    lake = tmp_path / "lake" / "okx" / "perp" / "BTC-USDT"
    lake.mkdir(parents=True)
    (lake / "1h.parquet").write_bytes(b"bars")
    data_files = {"okx/perp/BTC-USDT/1h.parquet": "abc123"}
    meta = report_meta(
        config, tmp_path, command="pares screen", data_files=data_files
    )
    assert meta["data_sha256"]
    assert meta["data_files"] == data_files
    reports = tmp_path / "reports"
    report = reports / "screen_one.json"
    _write(
        report,
        {
            "meta": {
                "generated": meta["generated"],
                "commit": meta["git"]["commit"],
                "command": meta["command"],
                "evidence": meta,
            },
            "window": {"days": 180},
            "stages": {"passed": 1},
        },
    )
    payload = inventory_reports(reports)
    item = payload["reports"][0]
    assert item["metrics"]["provenance"] == "recorded"
    assert item["metrics"]["config_sha256"] == meta["config_sha256"]
    assert item["metrics"]["data_sha256"] == meta["data_sha256"]


def test_a_legacy_log_with_the_spanish_label_still_links_its_report(tmp_path: Path) -> None:
    reports = tmp_path / "reports"
    reports.mkdir()
    (reports / "screen_one.json").write_text("{}", encoding="utf-8")
    (reports / "screen_one.log").write_text("Reporte: screen_one.json\n", encoding="utf-8")

    rows = inventory_logs(reports)

    assert rows[0]["reported"] is True
    assert rows[0]["report"] == "screen_one.json"


def test_inventory_is_written_as_json_and_markdown(tmp_path: Path) -> None:
    reports = tmp_path / "reports"
    reports.mkdir()
    (reports / "screen_one.json").write_text(
        json.dumps({"window": {"days": 180}, "stages": {"passed": 0}}), encoding="utf-8"
    )
    json_path, markdown_path, payload = write_inventory(reports, tmp_path / "evidence")

    assert json.loads(json_path.read_text(encoding="utf-8"))["summary"]["trials_total"] == 1
    markdown = markdown_path.read_text(encoding="utf-8")
    assert "# Trial inventory" in markdown
    assert "Inventario" not in markdown
    assert "Generado" not in markdown
    assert "screen_one.json" in markdown
    assert payload["summary"]["is_selection_trials"] == 1


def test_registry_survives_overwrites_and_detects_stale_reports(tmp_path: Path) -> None:
    reports = tmp_path / "reports"
    reports.mkdir()
    report = reports / "screen_one.json"
    report.write_text(json.dumps({"window": {"days": 180}}), encoding="utf-8")
    evidence = tmp_path / "evidence"
    meta = {"run_id": "run-test", "command": "pares screen"}
    registry = record_run(
        meta,
        report,
        kind="screen",
        evidence_dir=evidence,
        trial_count=1,
        bucket="is_selection",
    )
    assert registry is not None and registry.is_file()
    assert (
        record_run(
            meta,
            report,
            kind="screen",
            evidence_dir=evidence,
            trial_count=1,
            bucket="is_selection",
        )
        is None
    )

    payload = inventory_reports(reports, registry_path=registry)
    assert payload["summary"]["registered_reports"] == 1
    assert payload["summary"]["unregistered_reports"] == 0
    assert payload["summary"]["trials_total"] == 1
    assert payload["reports"][0]["run_id"] == "run-test"

    report.write_text(json.dumps({"window": {"days": 181}}), encoding="utf-8")
    payload = inventory_reports(reports, registry_path=registry)
    assert payload["summary"]["stale_registry_reports"] == 1
    assert payload["summary"]["trials_total"] == 2
    assert payload["stale_registry"][0]["run_id"] == "run-test"

    report.unlink()
    payload = inventory_reports(reports, registry_path=registry)
    assert payload["summary"]["registry_only"] == 1
    assert payload["summary"]["trials_total"] == 1


def test_freeze_detects_a_changed_config(tmp_path: Path) -> None:
    config = tmp_path / "config"
    config.mkdir()
    for name in ("settings.yaml", "universe.yaml", "costs.yaml", "strategy.yaml"):
        (config / name).write_text(f"# {name}\nvalue: 1\n", encoding="utf-8")
    evidence = tmp_path / "evidence"

    active, archive, payload = freeze_config(config, evidence)
    assert active.is_file()
    assert archive.is_file()
    assert verify_freeze(active, config) == []
    assert set(payload["files"]) == {
        "settings.yaml",
        "universe.yaml",
        "costs.yaml",
        "strategy.yaml",
    }

    before = collect_config_hashes(config)
    (config / "strategy.yaml").write_text("# changed\nvalue: 2\n", encoding="utf-8")
    assert collect_config_hashes(config)["strategy.yaml"] != before["strategy.yaml"]
    mismatches = verify_freeze(active, config)
    assert any("strategy.yaml" in mismatch for mismatch in mismatches)


def test_a_freeze_without_code_hashes_is_rejected(tmp_path: Path) -> None:
    config = tmp_path / "config"
    config.mkdir()
    for name in ("settings.yaml", "universe.yaml", "costs.yaml", "strategy.yaml"):
        (config / name).write_text(f"# {name}\nvalue: 1\n", encoding="utf-8")
    active, _, _ = freeze_config(config, tmp_path / "evidence")
    payload = json.loads(active.read_text(encoding="utf-8"))
    del payload["source"]
    active.write_text(json.dumps(payload), encoding="utf-8")
    mismatches = verify_freeze(active, config)
    assert any("legacy" in mismatch for mismatch in mismatches)


def test_freeze_rotation_requires_force_and_keeps_the_archive(tmp_path: Path) -> None:
    config = tmp_path / "config"
    config.mkdir()
    for name in ("settings.yaml", "universe.yaml", "costs.yaml", "strategy.yaml"):
        (config / name).write_text(f"# {name}\nvalue: 1\n", encoding="utf-8")
    evidence = tmp_path / "evidence"
    _, first_archive, first = freeze_config(config, evidence)

    (config / "strategy.yaml").write_text("# changed\nvalue: 2\n", encoding="utf-8")
    with pytest.raises(EvidenceError, match="force"):
        freeze_config(config, evidence)

    active, second_archive, second = freeze_config(config, evidence, force=True)
    assert first["freeze_id"] != second["freeze_id"]
    assert first_archive.is_file()
    assert second_archive.is_file()
    assert verify_freeze(active, config) == []


def test_freeze_is_idempotent_for_the_same_config(tmp_path: Path) -> None:
    config = tmp_path / "config"
    config.mkdir()
    for name in ("settings.yaml", "universe.yaml", "costs.yaml", "strategy.yaml"):
        (config / name).write_text(f"# {name}\nvalue: 1\n", encoding="utf-8")
    evidence = tmp_path / "evidence"
    active, _, first = freeze_config(config, evidence)
    _, _, second = freeze_config(config, evidence)
    assert first["freeze_id"] == second["freeze_id"]
    assert verify_freeze(active, config) == []


def test_freeze_hashes_source_and_detects_code_edits(tmp_path: Path) -> None:
    project = tmp_path
    config = project / "config"
    config.mkdir()
    for name in ("settings.yaml", "universe.yaml", "costs.yaml", "strategy.yaml"):
        (config / name).write_text(f"# {name}\nvalue: 1\n", encoding="utf-8")
    source = project / "src" / "pares"
    source.mkdir(parents=True)
    module = source / "strategy.py"
    module.write_text("VALUE = 1\n", encoding="utf-8")
    (project / "pyproject.toml").write_text("[project]\nname='x'\n", encoding="utf-8")

    active, _, payload = freeze_config(config, project / "evidence", root=project)
    assert "src/pares/strategy.py" in payload["source"]
    assert verify_freeze(active, config) == []

    module.write_text("VALUE = 2\n", encoding="utf-8")
    mismatches = verify_freeze(active, config)
    assert any("src/pares/strategy.py" in mismatch for mismatch in mismatches)

    (source / "new_module.py").write_text("VALUE = 3\n", encoding="utf-8")
    mismatches = verify_freeze(active, config)
    assert any("new_module.py" in mismatch for mismatch in mismatches)

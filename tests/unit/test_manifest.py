from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest

from pares.evidence import report_meta
from pares.manifest import (
    ManifestError,
    build_manifest,
    manifest_status,
    read_manifest,
    sidecar_path,
    verify_manifest,
    write_manifest,
)

CONFIGS = ("settings.yaml", "universe.yaml", "costs.yaml", "strategy.yaml")
ROOT = Path(".")


def _config_dir(tmp_path: Path) -> Path:
    target = tmp_path / "config"
    target.mkdir()
    for name in CONFIGS:
        shutil.copy(Path("config") / name, target / name)
    return target


def _report(tmp_path: Path, *, body: str = "first") -> Path:
    path = tmp_path / "reports" / "walkforward_okx_perp_2023-01-01_41w.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"meta": {}, "body": body}), encoding="utf-8")
    return path


def _manifest(config_dir: Path, report: Path) -> dict[str, object]:
    evidence = report_meta(
        config_dir,
        ROOT,
        command="pares walkforward --from 2023-01-01",
        data_files={"okx/perp/BTC/1h.parquet": "0" * 64},
    )
    return build_manifest(evidence, kind="walkforward", report_path=report)


def test_manifest_round_trips_next_to_the_report(tmp_path: Path) -> None:
    config_dir = _config_dir(tmp_path)
    report = _report(tmp_path)
    manifest = _manifest(config_dir, report)

    path = write_manifest(report, manifest)

    assert path == sidecar_path(report)
    assert path.name.endswith(".manifest.json")
    assert read_manifest(path) == manifest
    assert manifest["git"]["commit"]
    assert manifest["config_sha256"]
    assert manifest["source_sha256"]
    assert manifest["data_files"]
    assert manifest["command"].startswith("pares walkforward")
    assert manifest["generated"]
    assert manifest["report_sha256"]
    assert manifest["mode"] == "paper"
    assert manifest["live_enabled"] is False


def test_manifest_changes_when_the_config_changes(tmp_path: Path) -> None:
    config_dir = _config_dir(tmp_path)
    report = _report(tmp_path)
    first = _manifest(config_dir, report)

    strategy = config_dir / "strategy.yaml"
    strategy.write_text(
        strategy.read_text(encoding="utf-8") + "\n# changed for the test\n",
        encoding="utf-8",
    )
    second = _manifest(config_dir, report)

    assert second["config_sha256"] != first["config_sha256"]
    assert second != first


def test_manifest_changes_when_the_report_changes(tmp_path: Path) -> None:
    config_dir = _config_dir(tmp_path)
    report = _report(tmp_path)
    first = _manifest(config_dir, report)

    report.write_text(json.dumps({"meta": {}, "body": "second"}), encoding="utf-8")
    second = _manifest(config_dir, report)

    assert second["report_sha256"] != first["report_sha256"]
    assert second["config_sha256"] == first["config_sha256"]


def test_manifest_requires_an_evidence_block(tmp_path: Path) -> None:
    config_dir = _config_dir(tmp_path)
    report = _report(tmp_path)
    assert config_dir.is_dir()

    with pytest.raises(ManifestError):
        build_manifest({}, kind="walkforward", report_path=report)


def test_read_manifest_rejects_an_unknown_version(tmp_path: Path) -> None:
    report = _report(tmp_path)
    path = sidecar_path(report)
    path.write_text(json.dumps({"version": 99}), encoding="utf-8")

    with pytest.raises(ManifestError):
        read_manifest(path)


def _verified_report(tmp_path: Path) -> tuple[Path, dict[str, object]]:
    config_dir = _config_dir(tmp_path)
    report = _report(tmp_path)
    evidence = report_meta(
        config_dir,
        ROOT,
        command="pares walkforward --from 2023-01-01",
        data_files={"okx/perp/BTC/1h.parquet": "0" * 64},
    )
    report.write_text(json.dumps({"meta": {"evidence": evidence}, "body": "first"}), encoding="utf-8")
    manifest = build_manifest(evidence, kind="walkforward", report_path=report)
    write_manifest(report, manifest)
    return report, manifest


def test_verify_accepts_a_fresh_manifest(tmp_path: Path) -> None:
    report, manifest = _verified_report(tmp_path)

    assert verify_manifest(report) == manifest


def test_verify_rejects_a_report_edited_after_its_manifest(tmp_path: Path) -> None:
    report, _ = _verified_report(tmp_path)
    # Same length as "first": the byte count still matches, so only the hash
    # can catch a report edited in place.
    report.write_text(json.dumps({"meta": {}, "body": "other"}), encoding="utf-8")

    with pytest.raises(ManifestError, match="changed after"):
        verify_manifest(report)


def test_verify_rejects_a_report_that_declares_provenance_without_a_sidecar(
    tmp_path: Path,
) -> None:
    report, _ = _verified_report(tmp_path)
    sidecar_path(report).unlink()

    with pytest.raises(ManifestError, match="has no manifest"):
        verify_manifest(report)
    with pytest.raises(ManifestError, match="has no manifest"):
        verify_manifest(report, require=False)


def test_verify_rejects_a_manifest_that_disagrees_with_the_report(
    tmp_path: Path,
) -> None:
    report, manifest = _verified_report(tmp_path)
    manifest["config_sha256"] = "f" * 64
    write_manifest(report, manifest)

    with pytest.raises(ManifestError, match="disagrees"):
        verify_manifest(report)


@pytest.mark.parametrize("field", ["data_sha256", "data_files", "preregistration_sha256"])
def test_verify_rejects_a_manifest_that_names_other_data(
    tmp_path: Path, field: str
) -> None:
    report, manifest = _verified_report(tmp_path)
    manifest[field] = {"okx/perp/BTC/1h.parquet": "f" * 64} if field == "data_files" else "f" * 64
    write_manifest(report, manifest)

    with pytest.raises(ManifestError, match="disagrees"):
        verify_manifest(report)


def test_status_distinguishes_ok_missing_invalid_and_absent(tmp_path: Path) -> None:
    report, _ = _verified_report(tmp_path)
    assert manifest_status(report)["status"] == "ok"

    sidecar_path(report).unlink()
    status = manifest_status(report)
    assert status["status"] == "missing"
    assert "has no manifest" in status["error"]

    legacy = _report(tmp_path, body="legacy")
    assert manifest_status(legacy, require=False)["status"] == "absent"

    edited = _report(tmp_path, body="first editing")
    write_manifest(edited, _manifest(tmp_path / "config", edited))
    edited.write_text(json.dumps({"meta": {}, "body": "changed"}), encoding="utf-8")
    status = manifest_status(edited)
    assert status["status"] == "invalid"
    assert "changed after" in status["error"]


from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest

from pares.evidence import report_meta
from pares.manifest import (
    ManifestError,
    build_manifest,
    read_manifest,
    sidecar_path,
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

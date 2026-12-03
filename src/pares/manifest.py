"""Reproducibility manifest for saved walk-forward studies (paper only).

A saved study already carries its provenance in ``meta.evidence``. The manifest
freezes the part a reader needs without opening the report: the git commit, the
config and source hashes, the data fingerprints, the command line and the
timestamp, plus the hash of the report itself. It is written next to the JSON
and read back by this module; it never runs git or hashes the lake, because the
run already recorded those facts.
"""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
from typing import Any

MANIFEST_VERSION = 1
SUFFIX = ".manifest.json"
REQUIRED = (
    "run_id",
    "generated",
    "command",
    "git",
    "config_sha256",
    "source_sha256",
)


class ManifestError(RuntimeError):
    pass


def sidecar_path(report_path: Path | str) -> Path:
    report = Path(report_path)
    return report.with_name(f"{report.stem}{SUFFIX}")


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def build_manifest(
    evidence: dict[str, Any], *, kind: str, report_path: Path | str
) -> dict[str, Any]:
    """Shape the recorded evidence into the manifest stored next to the JSON."""
    if not isinstance(evidence, dict) or not evidence:
        raise ManifestError("the report has no evidence block")
    missing = [name for name in REQUIRED if not evidence.get(name)]
    if missing:
        raise ManifestError(f"the evidence block is missing: {', '.join(missing)}")
    report = Path(report_path)
    if not report.is_file():
        raise ManifestError(f"the report does not exist: {report}")
    return {
        "version": MANIFEST_VERSION,
        "kind": str(kind),
        "report": report.name,
        "report_sha256": _sha256_file(report),
        "report_bytes": report.stat().st_size,
        "run_id": evidence["run_id"],
        "generated": evidence["generated"],
        "command": evidence["command"],
        "git": evidence["git"],
        "config_sha256": evidence["config_sha256"],
        "source_sha256": evidence["source_sha256"],
        "data_sha256": evidence.get("data_sha256"),
        "data_files": evidence.get("data_files") or {},
        "preregistration_sha256": evidence.get("preregistration_sha256"),
        "mode": "paper",
        "live_enabled": False,
    }


def write_manifest(report_path: Path | str, manifest: dict[str, Any]) -> Path:
    _check(manifest)
    path = sidecar_path(report_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.tmp")
    temporary.write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    os.replace(temporary, path)
    return path


def read_manifest(path: Path | str) -> dict[str, Any]:
    file = Path(path)
    try:
        manifest = json.loads(file.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ManifestError(f"cannot read the manifest: {file}") from exc
    _check(manifest)
    return manifest


def _check(manifest: object) -> None:
    if not isinstance(manifest, dict):
        raise ManifestError("the manifest is not an object")
    if manifest.get("version") != MANIFEST_VERSION:
        raise ManifestError("unknown manifest version")
    names = (
        "kind",
        "report",
        "report_sha256",
        "run_id",
        "generated",
        "command",
        "config_sha256",
        "source_sha256",
    )
    for name in names:
        if not manifest.get(name):
            raise ManifestError(f"the manifest is missing: {name}")

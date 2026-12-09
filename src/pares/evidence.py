"""Evidence bookkeeping for Pares: trial inventory and configuration freezes.

This module deliberately does not contain a trading path. It records what was
run, with which configuration, and when. The two pieces are separate:

* the *trial inventory* classifies saved reports by decision stage. Only
  walk-forward performance variants count as OOS trials; screening and the
  stability sensitivity grid are in-sample diagnostics and are reported in
  their own buckets;
* the *freeze* hashes the four YAML files and the git checkout, so a later
  shadow run can prove that its rules did not move.

A report is evidence only if it was saved. Runs that left no JSON are not
invented here; the Markdown output states that limitation explicitly.
"""

from __future__ import annotations

from pares.manifest import SUFFIX as MANIFEST_SUFFIX

import hashlib
import json
import math
import os
import subprocess
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

CONFIG_FILES = ("settings.yaml", "universe.yaml", "costs.yaml", "strategy.yaml")
SOURCE_GLOBS = ("src/pares/**/*.py", "pyproject.toml", "docs/preregistration.md")
INVENTORY_VERSION = 1
FREEZE_VERSION = 1
REGISTRY_VERSION = 1
REGISTRY_NAME = "runs.jsonl"
BUCKET_OOS = "oos_performance"
BUCKET_SCREEN = "is_selection"
BUCKET_SENSITIVITY = "is_sensitivity"
BUCKET_OTHER = "other"
AGE_SKEW_SECONDS = 60
HOUR_SECONDS = 3600
DAY_SECONDS = 86400


class EvidenceError(RuntimeError):
    pass


# ---------------------------------------------------------------------------
# Small helpers
# ---------------------------------------------------------------------------


def utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _atomic_write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.tmp")
    temporary.write_text(text, encoding="utf-8")
    os.replace(temporary, path)


def _json_text(payload: object) -> str:
    return json.dumps(payload, indent=2, ensure_ascii=False, sort_keys=False) + "\n"


def _finite(value: object) -> float | None:
    if isinstance(value, (int, float)) and math.isfinite(float(value)):
        return float(value)
    return None


def age_label(mtime: float | None, now: float) -> str:
    """How old an evidence sidecar is, as a short ASCII label.

    ``mtime`` is the sidecar's modification time as a POSIX timestamp and
    ``now`` the reference clock. A missing or unreadable mtime, or one far in
    the future (the write clock disagrees), has no meaningful age and is
    labelled ``unknown``; a small future skew counts as brand new.
    """
    if not isinstance(mtime, (int, float)) or not math.isfinite(float(mtime)):
        return "unknown"
    age = float(now) - float(mtime)
    if age < -AGE_SKEW_SECONDS:
        return "unknown"
    if age < HOUR_SECONDS:
        return "<1h"
    if age < DAY_SECONDS:
        return f"{int(age // HOUR_SECONDS)}h"
    return f"{int(age // DAY_SECONDS)}d"


def _git_state(root: Path) -> dict[str, object]:
    """Return commit and dirtiness without ever hiding a failed git call."""

    def run(*args: str) -> str:
        completed = subprocess.run(
            ["git", "-C", str(root), *args],
            capture_output=True,
            text=True,
            check=False,
        )
        return completed.stdout.strip() if completed.returncode == 0 else ""

    commit = run("rev-parse", "--short", "HEAD")
    branch = run("rev-parse", "--abbrev-ref", "HEAD")
    # Untracked notes (for example AGENTS.md) do not affect the code or the
    # four frozen YAML files. Tracked changes do.
    status = run("status", "--porcelain", "--untracked-files=no")
    return {
        "commit": commit or None,
        "branch": branch or None,
        "dirty": bool(status) if commit else None,
    }


def collect_config_hashes(config_dir: Path | str) -> dict[str, str]:
    directory = Path(config_dir)
    hashes: dict[str, str] = {}
    for name in CONFIG_FILES:
        path = directory / name
        if not path.is_file():
            raise EvidenceError(f"missing config file: {path}")
        hashes[name] = sha256_file(path)
    return hashes


def combined_config_hash(hashes: dict[str, str]) -> str:
    material = "\n".join(f"{name}:{hashes[name]}" for name in sorted(hashes))
    return sha256_bytes(material.encode("utf-8"))


def collect_source_hashes(root: Path | str) -> dict[str, str]:
    """Hash the Python source that implements the frozen rules.

    The config hash alone cannot detect an uncommitted code edit. This is the
    same idea as the config hash, applied to ``src/pares`` and ``pyproject``.
    """
    directory = Path(root)
    hashes: dict[str, str] = {}
    for pattern in SOURCE_GLOBS:
        for path in sorted(directory.glob(pattern)):
            if path.is_file():
                hashes[path.relative_to(directory).as_posix()] = sha256_file(path)
    return hashes


def combined_source_hash(hashes: dict[str, str]) -> str:
    material = "\n".join(f"{name}:{hashes[name]}" for name in sorted(hashes))
    return sha256_bytes(material.encode("utf-8"))


def lake_file_hashes(
    lake_dir: Path | str, *, venue: str, market: str, symbols: list[str]
) -> dict[str, str]:
    """Hash the market files that fed a run, not just its YAML/code."""
    base = Path(lake_dir)
    hashes: dict[str, str] = {}
    for symbol in sorted(symbols):
        for filename in ("1h.parquet", "funding.parquet"):
            path = base / venue / market / symbol / filename
            if path.is_file():
                hashes[path.relative_to(base).as_posix()] = sha256_file(path)
    return hashes


def report_meta(
    config_dir: Path | str,
    root: Path | str,
    *,
    command: str,
    data_files: dict[str, str] | None = None,
) -> dict[str, Any]:
    """Provenance for a newly saved report.

    Reports written from now on carry the config and source hashes. Existing
    reports remain readable; the inventory marks their missing provenance
    instead of pretending it was recorded.
    """
    config_hashes = collect_config_hashes(config_dir)
    source_hashes = collect_source_hashes(root)
    git = _git_state(Path(root))
    generated = utc_now()
    data_hashes = data_files or {}
    prereg = Path(root) / "docs" / "preregistration.md"
    return {
        # A run id must stay unique even if two commands start in the same
        # second with the same frozen code; the registry is append-only.
        "run_id": f"run-{uuid.uuid4().hex[:16]}",
        "generated": generated,
        "command": command,
        "mode": "paper",
        "live_enabled": False,
        "git": git,
        "config_sha256": combined_config_hash(config_hashes),
        "source_sha256": combined_source_hash(source_hashes),
        "config_files": config_hashes,
        "data_sha256": sha256_bytes(
            "\n".join(f"{name}:{data_hashes[name]}" for name in sorted(data_hashes)).encode(
                "utf-8"
            )
        )
        if data_hashes
        else None,
        "data_files": data_hashes,
        "preregistration_sha256": sha256_file(prereg) if prereg.is_file() else None,
    }


def record_run(
    meta: dict[str, Any],
    report_path: Path | str,
    *,
    kind: str,
    evidence_dir: Path | str,
    trial_count: int = 0,
    bucket: str = BUCKET_OTHER,
    pre_registered: bool = False,
) -> Path | None:
    """Append a report to the trial registry. Idempotent by ``run_id``.

    The JSON report remains the result; the registry is the index that survives
    a later run overwriting the file. It is deliberately append-only.
    """
    run_id = meta.get("run_id")
    if not isinstance(run_id, str) or not run_id:
        raise EvidenceError("the report has no evidence run_id")
    path = Path(report_path)
    registry = Path(evidence_dir) / REGISTRY_NAME
    if registry.is_file():
        for line in registry.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            try:
                existing = json.loads(line)
            except json.JSONDecodeError:
                continue
            if isinstance(existing, dict) and existing.get("run_id") == run_id:
                return None
    entry = {
        "version": REGISTRY_VERSION,
        "run_id": run_id,
        "kind": kind,
        "saved_at": utc_now(),
        "report": path.name,
        "report_sha256": sha256_file(path),
        "report_bytes": path.stat().st_size,
        "trial_count": int(trial_count),
        "bucket": bucket,
        "pre_registered": bool(pre_registered),
        "meta": meta,
    }
    registry.parent.mkdir(parents=True, exist_ok=True)
    with registry.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(entry, ensure_ascii=False, sort_keys=True) + "\n")
        handle.flush()
        os.fsync(handle.fileno())
    return registry


# ---------------------------------------------------------------------------
# Trial inventory
# ---------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class TrialReport:
    path: str
    kind: str
    bucket: str
    trial_count: int
    variants: tuple[str, ...]
    pre_registered: bool
    generated: str | None
    commit: str | None
    command: str | None
    sha256: str
    bytes: int
    modified_at: str
    metrics: dict[str, Any]
    error: str | None = None

    def as_dict(self) -> dict[str, Any]:
        return {
            "path": self.path,
            "kind": self.kind,
            "bucket": self.bucket,
            "trial_count": self.trial_count,
            "variants": list(self.variants),
            "pre_registered": self.pre_registered,
            "generated": self.generated,
            "commit": self.commit,
            "command": self.command,
            "sha256": self.sha256,
            "bytes": self.bytes,
            "modified_at": self.modified_at,
            "metrics": self.metrics,
            "error": self.error,
        }


def _kind_from_name(path: Path) -> str:
    stem = path.stem.lower()
    if stem.startswith("walkforward_"):
        return "walkforward"
    if stem.startswith("stability_"):
        return "stability"
    if stem.startswith("screen_"):
        return "screen"
    return "other"


def _walkforward_variants(payload: dict[str, Any]) -> tuple[str, ...]:
    performance = payload.get("performance")
    if isinstance(performance, dict) and performance:
        return tuple(str(key) for key in performance)
    return ("base",)


def _stability_variants(payload: dict[str, Any]) -> tuple[str, ...]:
    variants = ["base"]
    sensitivity = payload.get("sensitivity")
    if isinstance(sensitivity, list):
        for index, row in enumerate(sensitivity, start=1):
            label = row.get("label") if isinstance(row, dict) else None
            variants.append(f"sensitivity[{index}]:{label or 'sin_label'}")
    power = payload.get("power")
    if isinstance(power, list):
        for index, row in enumerate(power, start=1):
            half_life = row.get("half_life") if isinstance(row, dict) else None
            variants.append(f"power[{index}]:HL={half_life}")
    return tuple(variants)


def _metrics(payload: dict[str, Any], kind: str) -> dict[str, Any]:
    if kind == "walkforward":
        summary = payload.get("summary")
        if isinstance(summary, dict):
            windows = payload.get("windows")
            window_drawdowns = [
                _finite(window.get("max_drawdown_usd"))
                for window in windows
                if isinstance(window, dict)
                and _finite(window.get("max_drawdown_usd")) is not None
            ] if isinstance(windows, list) else []
            exact_drawdown = max(window_drawdowns) if window_drawdowns else None
            estimated = None
            if exact_drawdown is None and summary.get("max_drawdown") is not None:
                estimated = _finite(
                    float(summary.get("max_drawdown") or 0.0)
                    * float(summary.get("initial_usd") or 0.0)
                )
            return {
                "net_usd": _finite(summary.get("net_usd")),
                "net_return": _finite(summary.get("net_return")),
                "trades": summary.get("trades"),
                "max_drawdown_pct": _finite(summary.get("max_drawdown")),
                "max_drawdown_usd": exact_drawdown if exact_drawdown is not None else estimated,
                "max_drawdown_source": "windows" if exact_drawdown is not None else "estimated",
                "active_windows": summary.get("active_windows"),
                "verdict": summary.get("verdict"),
            }
        return {}
    if kind == "screen":
        stages = payload.get("stages")
        window = payload.get("window")
        metrics: dict[str, Any] = {}
        if isinstance(window, dict):
            metrics["window_days"] = window.get("days")
        if isinstance(stages, dict):
            metrics["symbols"] = stages.get("symbols")
            metrics["pairs_total"] = stages.get("pairs_total")
            metrics["passed"] = stages.get("passed")
        return metrics
    if kind == "stability":
        return {
            "windows": len(payload.get("windows", []))
            if isinstance(payload.get("windows"), list)
            else None,
            "sensitivity_rows": len(payload.get("sensitivity", []))
            if isinstance(payload.get("sensitivity"), list)
            else None,
            "verdict": payload.get("verdict"),
        }
    return {}


def classify_report(path: Path, reports_dir: Path) -> TrialReport:
    kind = _kind_from_name(path)
    stat = path.stat()
    relative = path.relative_to(reports_dir).as_posix()
    digest = sha256_file(path)
    modified = datetime.fromtimestamp(stat.st_mtime, timezone.utc).replace(
        microsecond=0
    ).isoformat()
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        return TrialReport(
            path=relative,
            kind=kind,
            bucket=BUCKET_OTHER,
            trial_count=0,
            variants=(),
            pre_registered=False,
            generated=None,
            commit=None,
            command=None,
            sha256=digest,
            bytes=stat.st_size,
            modified_at=modified,
            metrics={},
            error=f"Invalid or unreadable JSON: {exc}",
        )
    if not isinstance(payload, dict):
        return TrialReport(
            path=relative,
            kind=kind,
            bucket=BUCKET_OTHER,
            trial_count=0,
            variants=(),
            pre_registered=False,
            generated=None,
            commit=None,
            command=None,
            sha256=digest,
            bytes=stat.st_size,
            modified_at=modified,
            metrics={},
            error="the report is not a JSON object",
        )

    meta = payload.get("meta") if isinstance(payload.get("meta"), dict) else {}
    evidence_meta = meta.get("evidence") if isinstance(meta.get("evidence"), dict) else None
    # New screen reports use the nested form; accept the flat form too so old
    # or hand-written reports do not silently lose their provenance.
    if evidence_meta is None and meta.get("run_id"):
        evidence_meta = meta
    if kind == "walkforward":
        variants = _walkforward_variants(payload)
        bucket = BUCKET_OOS
        # The main run is covered by the pre-registration. The no-kill run is a
        # diagnostic made after seeing the kill; it counts as exploratory.
        pre_registered = "_nokill" not in path.stem.lower() and bool(
            meta.get("preregistration")
        )
    elif kind == "stability":
        variants = _stability_variants(payload)
        bucket = BUCKET_SENSITIVITY
        pre_registered = False
    elif kind == "screen":
        variants = ("screen",)
        bucket = BUCKET_SCREEN
        pre_registered = False
    else:
        variants = ("report",)
        bucket = BUCKET_OTHER
        pre_registered = False

    metrics = _metrics(payload, kind)
    metrics["provenance"] = "recorded" if evidence_meta else "missing"
    if evidence_meta:
        metrics["config_sha256"] = evidence_meta.get("config_sha256")
        metrics["source_sha256"] = evidence_meta.get("source_sha256")
        metrics["data_sha256"] = evidence_meta.get("data_sha256")
        metrics["preregistration_sha256"] = evidence_meta.get("preregistration_sha256")
    commit = meta.get("commit")
    if commit is None and evidence_meta:
        git = evidence_meta.get("git")
        if isinstance(git, dict):
            commit = git.get("commit")
    generated = meta.get("generated")
    if generated is None and evidence_meta:
        generated = evidence_meta.get("generated")
    command = meta.get("command")
    if command is None and evidence_meta:
        command = evidence_meta.get("command")
    return TrialReport(
        path=relative,
        kind=kind,
        bucket=bucket,
        trial_count=len(variants),
        variants=variants,
        pre_registered=pre_registered,
        generated=str(generated) if generated is not None else None,
        commit=str(commit) if commit is not None else None,
        command=str(command) if command is not None else None,
        sha256=digest,
        bytes=stat.st_size,
        modified_at=modified,
        metrics=metrics,
    )


def inventory_logs(reports_dir: Path) -> list[dict[str, Any]]:
    """List run logs and try to associate them with a saved report.

    A log is evidence of an attempt, not a strategy trial. It is surfaced so a
    discarded run cannot disappear from the record just because it failed before
    writing JSON. The numbers here never enter the trial counts.
    """
    import re

    logs: list[dict[str, Any]] = []
    for path in sorted(reports_dir.glob("*.log")):
        if not path.is_file():
            continue
        stat = path.stat()
        text = path.read_text(encoding="utf-8", errors="replace")
        report_name: str | None = None
        # Old runs printed the Spanish label; new runs print `Report:`. Both
        # link the log to its report, so an archived run keeps its evidence.
        for match in re.finditer(r"(?:Report|Reporte):\s*([^\s]+\.json)", text):  # english-ok: legacy label
            candidate = Path(match.group(1)).name
            if (reports_dir / candidate).is_file():
                report_name = candidate
                break
        logs.append(
            {
                "path": path.relative_to(reports_dir).as_posix(),
                "bytes": stat.st_size,
                "sha256": sha256_file(path),
                "modified_at": datetime.fromtimestamp(
                    stat.st_mtime, timezone.utc
                ).replace(microsecond=0).isoformat(),
                "reported": report_name is not None,
                "report": report_name,
                "exit_ok": "EXIT:0" in text,
            }
        )
    return logs


def read_registry(path: Path | str) -> list[dict[str, Any]]:
    registry = Path(path)
    if not registry.is_file():
        return []
    entries: list[dict[str, Any]] = []
    for line_number, line in enumerate(
        registry.read_text(encoding="utf-8").splitlines(), start=1
    ):
        if not line.strip():
            continue
        try:
            payload = json.loads(line)
        except json.JSONDecodeError as exc:
            raise EvidenceError(f"invalid registry entry at {registry}:{line_number}: {exc}") from exc
        if not isinstance(payload, dict) or not payload.get("run_id"):
            raise EvidenceError(f"invalid registry entry at {registry}:{line_number}")
        entries.append(payload)
    return entries


def inventory_reports(
    reports_dir: Path | str, *, registry_path: Path | str | None = None
) -> dict[str, Any]:
    directory = Path(reports_dir)
    if not directory.is_dir():
        raise EvidenceError(f"reports directory not found: {directory}")
    reports = [
        classify_report(path, directory)
        for path in sorted(directory.glob("*.json"))
        # The sidecar lives next to its report with the same ``.json`` suffix;
        # counting it would invent a trial and hide the report's own status.
        if path.is_file() and not path.name.endswith(MANIFEST_SUFFIX)
    ]
    logs = inventory_logs(directory)
    manifests = _inventory_manifests(directory, reports)
    registry = read_registry(registry_path) if registry_path is not None else []
    registry_groups: dict[str, list[dict[str, Any]]] = {}
    for entry in registry:
        report_name = entry.get("report")
        if isinstance(report_name, str):
            registry_groups.setdefault(report_name, []).append(entry)
    report_payloads = []
    stale_reports: list[dict[str, Any]] = []
    for report in reports:
        item = report.as_dict()
        entries = registry_groups.get(report.path, [])
        matching = next(
            (entry for entry in entries if entry.get("report_sha256") == report.sha256),
            None,
        )
        current_entry = matching or (entries[-1] if entries else None)
        item["registered"] = current_entry is not None
        item["run_id"] = current_entry.get("run_id") if current_entry else None
        item["registry_matches_current"] = matching is not None
        stale_reports.extend(
            entry for entry in entries if entry.get("report_sha256") != report.sha256
        )
        report_payloads.append(item)
    missing_reports = [
        entry
        for name, entries in registry_groups.items()
        if not (directory / name).is_file()
        for entry in entries
    ]

    def registry_bucket(entry: dict[str, Any]) -> str:
        bucket = entry.get("bucket")
        if bucket in {BUCKET_OOS, BUCKET_SCREEN, BUCKET_SENSITIVITY, BUCKET_OTHER}:
            return str(bucket)
        kind = entry.get("kind")
        if kind == "walkforward":
            return BUCKET_OOS
        if kind == "screen":
            return BUCKET_SCREEN
        if kind == "stability":
            return BUCKET_SENSITIVITY
        return BUCKET_OTHER

    registry_only_trials = sum(
        max(0, int(entry.get("trial_count") or 0)) for entry in missing_reports
    )
    stale_trials = sum(
        max(0, int(entry.get("trial_count") or 0)) for entry in stale_reports
    )
    by_bucket = {
        BUCKET_OOS: sum(report.trial_count for report in reports if report.bucket == BUCKET_OOS),
        BUCKET_SCREEN: sum(
            report.trial_count for report in reports if report.bucket == BUCKET_SCREEN
        ),
        BUCKET_SENSITIVITY: sum(
            report.trial_count for report in reports if report.bucket == BUCKET_SENSITIVITY
        ),
        BUCKET_OTHER: sum(
            report.trial_count for report in reports if report.bucket == BUCKET_OTHER
        ),
    }
    for entry in [*missing_reports, *stale_reports]:
        by_bucket[registry_bucket(entry)] += max(0, int(entry.get("trial_count") or 0))
    oos_reports = [report for report in reports if report.bucket == BUCKET_OOS]
    declared = sum(
        report.trial_count for report in oos_reports if report.pre_registered
    )
    declared += sum(
        max(0, int(entry.get("trial_count") or 0))
        for entry in [*missing_reports, *stale_reports]
        if registry_bucket(entry) == BUCKET_OOS and entry.get("pre_registered")
    )
    return {
        "version": INVENTORY_VERSION,
        "generated_at": utc_now(),
        "definitions": {
            "oos_performance": (
                "Variants with walk-forward OOS PnL. This is the only group "
                "that enters a selection-adjusted trial count."
            ),
            "is_selection": "Screen runs on the IS window; these are not OOS PnL.",
            "is_sensitivity": (
                "Base, sensitivity grid and power curves from the stability study; "
                "these are IS diagnostics, not OOS trials."
            ),
            "other": "Unclassified or unreadable reports.",
            "replicates": (
                "Null, bootstrap and placebo repetitions are not counted as "
                "strategy trials; they are recorded in the reports."
            ),
            "coverage": (
                "JSON reports are the trials; `runs.jsonl` is the append-only "
                "registry of new runs. Logs are attempts and are listed separately, "
                "without entering the total."
            ),
        },
        "reports": report_payloads,
        "manifests": manifests,
        "run_logs": logs,
        "registry": registry,
        "registry_only": missing_reports,
        "stale_registry": stale_reports,
        "summary": {
            "reports": len(reports),
            "unreadable_reports": sum(1 for report in reports if report.error),
            "reports_with_provenance": sum(
                1 for report in reports if report.metrics.get("provenance") == "recorded"
            ),
            "reports_without_provenance": sum(
                1 for report in reports if report.metrics.get("provenance") != "recorded"
            ),
            "reports_with_data_hash": sum(
                1 for report in reports if report.metrics.get("data_sha256")
            ),
            "reports_with_preregistration_hash": sum(
                1 for report in reports if report.metrics.get("preregistration_sha256")
            ),
            "registry_entries": len(registry),
            "registered_reports": sum(1 for item in report_payloads if item["registered"]),
            "unregistered_reports": sum(1 for item in report_payloads if not item["registered"]),
            "stale_registry_reports": len(stale_reports),
            "registry_only": len(missing_reports),
            "run_logs": len(logs),
            "logs_without_manifest": sum(1 for log in logs if not log["reported"]),
            "manifests_checked": manifests["checked"],
            "manifests_missing": len(manifests["missing"]),
            "manifests_invalid": len(manifests["invalid"]),
            "trials_total": sum(report.trial_count for report in reports)
            + registry_only_trials
            + stale_trials,
            "registry_only_trials": registry_only_trials,
            "stale_registry_trials": stale_trials,
            "by_bucket": by_bucket,
            "oos_performance_trials": by_bucket[BUCKET_OOS],
            "pre_registered_oos_trials": declared,
            "exploratory_oos_trials": by_bucket[BUCKET_OOS] - declared,
            "is_selection_trials": by_bucket[BUCKET_SCREEN],
            "is_sensitivity_trials": by_bucket[BUCKET_SENSITIVITY],
            "other_trials": by_bucket[BUCKET_OTHER],
        },
    }


def _inventory_manifests(
    directory: Path, reports: list[TrialReport]
) -> dict[str, Any]:
    """Check every saved report against its manifest, when it has one.

    The report's ``meta.evidence`` is the run's record; the sidecar is the
    authoritative copy that verification recomputes. An edited report, a stale
    sidecar or a report that declares provenance without a sidecar is an issue,
    not something a reader has to notice by hand.
    """
    from pares.manifest import manifest_status, sidecar_path

    checked = 0
    missing: list[str] = []
    invalid: list[dict[str, str]] = []
    statuses: dict[str, str] = {}
    mtimes: dict[str, float] = {}
    for report in reports:
        if report.error:
            # An unreadable report cannot be verified: it counts as mismatched
            # so the panel and this inventory cannot disagree on the totals.
            statuses[report.path] = "invalid"
            continue
        status = manifest_status(directory / report.path, require=False)
        statuses[report.path] = str(status["status"])
        if status["status"] != "absent":
            try:
                mtimes[report.path] = sidecar_path(
                    directory / report.path
                ).stat().st_mtime
            except OSError:
                # An unreadable sidecar still has its status; only its age is
                # unknown, and the panel says so instead of guessing.
                pass
        if status["status"] == "missing":
            missing.append(report.path)
            continue
        if status["status"] == "invalid":
            invalid.append({"path": report.path, "error": status["error"] or "invalid"})
            continue
        if status["status"] != "ok":
            continue
        checked += 1
    return {
        "checked": checked,
        "missing": sorted(missing),
        "invalid": invalid,
        "statuses": statuses,
        "mtimes": mtimes,
        "counts": {
            name: sum(1 for status in statuses.values() if status == name)
            for name in ("ok", "missing", "invalid", "absent")
        },
    }


def write_missing_manifests(directory: Path | str) -> dict[str, Any]:
    """Write the sidecars that saved reports are missing.

    Reports that predate the manifest keep being readable; this is the one
    supported way to give them the sidecar that ``inventory --check`` expects.
    It only writes a report whose ``meta.evidence`` is present and whose
    kind is known; everything else is left untouched and reported.
    """
    from pares.manifest import ManifestError, build_manifest, manifest_status, write_manifest

    reports = Path(directory)
    written: list[str] = []
    failed: list[dict[str, str]] = []
    if not reports.is_dir():
        return {"written": written, "failed": failed}
    kinds = {
        "walkforward": "walkforward",
        "stability": "stability",
        "screen": "screen",
    }
    for path in sorted(reports.glob("*.json")):
        if not path.is_file():
            continue
        status = manifest_status(path, require=False)
        if status["status"] != "missing":
            continue
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
            evidence = payload["meta"]["evidence"]
        except (OSError, UnicodeDecodeError, json.JSONDecodeError, KeyError, TypeError):
            failed.append({"path": path.name, "error": "the report has no evidence"})
            continue
        kind = kinds.get(_kind_from_name(path), "other")
        try:
            write_manifest(
                path, build_manifest(evidence, kind=kind, report_path=path)
            )
        except (ManifestError, OSError) as exc:
            failed.append({"path": path.name, "error": str(exc)})
            continue
        written.append(path.name)
    return {"written": sorted(written), "failed": failed}


MANIFEST_LABELS: dict[str, dict[str, str]] = {
    "ok": {"label": "verified", "tone": "ok"},
    "missing": {"label": "missing sidecar", "tone": "bad"},
    "invalid": {"label": "manifest mismatch", "tone": "bad"},
    "absent": {"label": "no manifest", "tone": "muted"},
}


def present_manifests(
    inventory: dict[str, Any], now: float | None = None
) -> dict[str, Any]:
    """Counts, panel rows and the backfill hint, from one inventory.

    The evidence inventory already computed every status and the counts; this
    presenter turns them into what the Saved reports panel shows (rows with a
    plain ASCII label, the age of its sidecar and one hint), so the panel does
    not derive the labels, the ages or the totals a second time.
    """
    manifests = inventory["manifests"]
    statuses = manifests["statuses"]
    mtimes = manifests["mtimes"]
    counts = manifests["counts"]
    clock = datetime.now(timezone.utc).timestamp() if now is None else float(now)
    rows: list[dict[str, Any]] = []
    for item in inventory["reports"]:
        status = str(statuses.get(item["path"], "invalid"))
        label = MANIFEST_LABELS.get(status, MANIFEST_LABELS["invalid"])
        rows.append(
            {
                "report": item["path"],
                "kind": item["kind"],
                "bucket": item["bucket"],
                "trials": item["trial_count"],
                "provenance": item["metrics"].get("provenance") == "recorded",
                "status": status,
                "label": label["label"],
                "tone": label["tone"],
                "age": age_label(mtimes.get(item["path"]), clock),
                "run_id": item["run_id"],
                "generated": item["generated"] or item["modified_at"],
                "modified_at": item["modified_at"],
                "error": item["error"],
            }
        )
    rows.sort(key=lambda row: (str(row["generated"] or ""), row["report"]), reverse=True)
    # A row without a sidecar or with a manifest that does not match is not a
    # dead end: the hint names the command that writes it, and only when there
    # is something to write (an absent report has no evidence to rebuild).
    hint = None
    if counts["missing"] or counts["invalid"]:
        hint = "Run pares evidence manifests --write to create the missing sidecars."
    return {"counts": counts, "rows": rows, "hint": hint}


def render_inventory_markdown(payload: dict[str, Any]) -> str:
    summary = payload["summary"]
    lines = [
        "# Trial inventory",
        "",
        f"Generated: {payload['generated_at']}",
        "",
        "## Summary",
        "",
        "| Group | Trials |",
        "| --- | ---: |",
        f"| OOS performance | {summary['oos_performance_trials']} |",
        f"| — pre-registered | {summary['pre_registered_oos_trials']} |",
        f"| — exploratory | {summary['exploratory_oos_trials']} |",
        f"| Screen IS | {summary['is_selection_trials']} |",
        f"| IS sensitivity/power | {summary['is_sensitivity_trials']} |",
        f"| Other | {summary['other_trials']} |",
        f"| — registry only (report missing) | {summary['registry_only_trials']} |",
        f"| — stale registry (report overwritten) | {summary['stale_registry_trials']} |",
        f"| **Total** | **{summary['trials_total']}** |",
        "",
        f"Provenance: config/code {summary['reports_with_provenance']}/{summary['reports']} "
        f"· data {summary['reports_with_data_hash']}/{summary['reports']} "
        f"· pre-registration {summary['reports_with_preregistration_hash']}/{summary['reports']}.",
        f"Manifests: {summary['manifests_checked']} verified / "
        f"{summary['manifests_missing']} missing / "
        f"{summary['manifests_invalid']} mismatched.",
        "",
        "## Reports",
        "",
        "| Report | Kind | Trials | OOS | Pre-registered | Commit | Prov. | Registry |",
        "| --- | --- | ---: | :---: | :---: | --- | :---: | :---: |",
    ]
    for report in payload["reports"]:
        oos = "yes" if report["bucket"] == BUCKET_OOS else "no"
        declared = "yes" if report["pre_registered"] else "no"
        commit = report["commit"] or "—"
        provenance = "yes" if report["metrics"].get("provenance") == "recorded" else "no"
        if report["registered"] and report["registry_matches_current"]:
            registered = "yes"
        elif report["registered"]:
            registered = "stale"
        else:
            registered = "no"
        lines.append(
            f"| `{report['path']}` | {report['kind']} | {report['trial_count']} | "
            f"{oos} | {declared} | {commit} | {provenance} | {registered} |"
        )
    lines.extend(
        [
            "",
            "## What counts and what does not",
            "",
            f"- {payload['definitions']['oos_performance']}",
            f"- {payload['definitions']['is_selection']}",
            f"- {payload['definitions']['is_sensitivity']}",
            f"- {payload['definitions']['replicates']}",
            f"- {payload['definitions']['coverage']}",
            "",
        ]
    )
    if payload["stale_registry"]:
        lines.extend(
            [
                "## Reports that changed after registration",
                "",
                "The name matches an entry in `runs.jsonl`, but the JSON hash no longer "
                "matches. The registered run must not be confused with the current "
                "file.",
                "",
            ]
        )
        for entry in payload["stale_registry"]:
            lines.append(
                f"- `{entry['run_id']}` · `{entry.get('report')}` · "
                f"{entry.get('saved_at')}"
            )
        lines.append("")
    if payload["registry_only"]:
        lines.extend(
            [
                "## Registry entries whose report no longer exists",
                "",
                "These runs remain in `runs.jsonl` even though the JSON was overwritten "
                "or deleted; they are the reason for an append-only registry.",
                "",
            ]
        )
        for entry in payload["registry_only"]:
            lines.append(
                f"- `{entry['run_id']}` · {entry.get('kind')} · "
                f"`{entry.get('report')}` · {entry.get('saved_at')}"
            )
        lines.append("")
    if summary["reports_without_provenance"]:
        lines.extend(
            [
                f"{summary['reports_without_provenance']} report(s) have no "
                "`meta.evidence` with config/code hashes; they are listed, but their "
                "provenance cannot be reconstructed. New runs do record it.",
                "",
            ]
        )
    if payload["run_logs"]:
        lines.extend(
            [
                "## Run logs",
                "",
                "| Log | Bytes | Report | EXIT:0 | SHA-256 |",
                "| --- | ---: | --- | :---: | --- |",
            ]
        )
        for log in payload["run_logs"]:
            report = log.get("report") or "no manifest"
            exit_ok = "yes" if log.get("exit_ok") else "no"
            lines.append(
                f"| `{log['path']}` | {log['bytes']} | `{report}` | {exit_ok} | "
                f"{log['sha256'][:16]}… |"
            )
        lines.extend(
            [
                "",
                "Logs tied to a report document a saved run; logs without a report "
                "are unregistered attempts. No log counts as a strategy trial or "
                "enters the total.",
                "",
            ]
        )
    if summary["unreadable_reports"]:
        lines.extend(
            [
                f"Warning: {summary['unreadable_reports']} report(s) could not be read; "
                "check the JSON `error` field.",
                "",
            ]
        )
    return "\n".join(lines)


def inventory_issues(payload: dict[str, Any]) -> list[str]:
    """Hard integrity problems; an empty list means the registry and reports agree.

    A report that was never registered is not listed here: the archive keeps
    historical reports that predate the registry on purpose. What must fail is a
    registry entry whose report disappeared or changed after it was recorded.
    """
    summary = payload["summary"]
    issues: list[str] = []
    if summary["registry_only"]:
        issues.append(f"registry entries without a report: {summary['registry_only']}")
    if summary["stale_registry_reports"]:
        issues.append(
            f"reports changed after being recorded: {summary['stale_registry_reports']}"
        )
    if summary["unreadable_reports"]:
        issues.append(f"unreadable reports: {summary['unreadable_reports']}")
    if summary["manifests_missing"]:
        issues.append(f"reports without a manifest: {summary['manifests_missing']}")
    if summary["manifests_invalid"]:
        issues.append(
            f"reports whose manifest does not match: {summary['manifests_invalid']}"
        )
    return issues


def write_inventory(
    reports_dir: Path | str, evidence_dir: Path | str
) -> tuple[Path, Path, dict[str, Any]]:
    payload = inventory_reports(
        reports_dir, registry_path=Path(evidence_dir) / REGISTRY_NAME
    )
    output = Path(evidence_dir)
    json_path = output / "trials.json"
    markdown_path = output / "trials.md"
    _atomic_write(json_path, _json_text(payload))
    _atomic_write(markdown_path, render_inventory_markdown(payload))
    return json_path, markdown_path, payload


# ---------------------------------------------------------------------------
# Configuration freeze
# ---------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class FreezeManifest:
    freeze_id: str
    created_at: str
    config_dir: str
    files: dict[str, str]
    combined_sha256: str
    source: dict[str, str]
    source_combined_sha256: str
    git: dict[str, object]

    def as_dict(self) -> dict[str, Any]:
        return {
            "version": FREEZE_VERSION,
            "freeze_id": self.freeze_id,
            "created_at": self.created_at,
            "config_dir": self.config_dir,
            "files": self.files,
            "combined_sha256": self.combined_sha256,
            "source": self.source,
            "source_combined_sha256": self.source_combined_sha256,
            "git": self.git,
        }


def build_freeze(
    config_dir: Path | str, *, root: Path | None = None, created_at: str | None = None
) -> FreezeManifest:
    directory = Path(config_dir)
    hashes = collect_config_hashes(directory)
    combined = combined_config_hash(hashes)
    project_root = root or directory.resolve().parent
    source = collect_source_hashes(project_root)
    source_combined = combined_source_hash(source)
    git = _git_state(project_root)
    identity = (
        f"{combined}|{source_combined}|"
        f"{git.get('commit') or 'unknown'}|{git.get('dirty')}"
    )
    freeze_id = f"cfg-{sha256_bytes(identity.encode('utf-8'))[:16]}"
    return FreezeManifest(
        freeze_id=freeze_id,
        created_at=created_at or utc_now(),
        config_dir=str(directory),
        files=hashes,
        combined_sha256=combined,
        source=source,
        source_combined_sha256=source_combined,
        git=git,
    )


def load_freeze(path: Path | str) -> dict[str, Any]:
    manifest_path = Path(path)
    try:
        payload = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise EvidenceError(f"could not read freeze {manifest_path}: {exc}") from exc
    if not isinstance(payload, dict) or payload.get("version") != FREEZE_VERSION:
        raise EvidenceError(f"freeze with unknown version: {manifest_path}")
    if not isinstance(payload.get("files"), dict):
        raise EvidenceError(f"freeze without file hashes: {manifest_path}")
    return payload


def verify_freeze(
    freeze_path: Path | str, config_dir: Path | str
) -> list[str]:
    """Return human-readable mismatches. An empty list means the freeze holds."""
    payload = load_freeze(freeze_path)
    expected = payload["files"]
    directory = Path(config_dir)
    mismatches: list[str] = []
    for name in CONFIG_FILES:
        path = directory / name
        if not path.is_file():
            mismatches.append(f"missing {name}")
            continue
        actual = sha256_file(path)
        if expected.get(name) != actual:
            mismatches.append(
                f"{name}: expected {str(expected.get(name))[:12]}…, actual {actual[:12]}…"
            )

    expected_source = payload.get("source")
    if not isinstance(expected_source, dict):
        mismatches.append("legacy freeze without a code hash")
    else:
        current_source = collect_source_hashes(directory.resolve().parent)
        for name, digest in expected_source.items():
            if name not in current_source:
                mismatches.append(f"missing frozen code: {name}")
            elif current_source[name] != digest:
                mismatches.append(f"modified code: {name}")
        for name in sorted(set(current_source) - set(expected_source)):
            mismatches.append(f"new code outside the freeze: {name}")
    return mismatches


def verify_freeze_git(freeze_path: Path | str, root: Path | str) -> list[str]:
    """Check that the checkout still is the one recorded by the freeze.

    Config hashes prove that the YAML did not move. They cannot prove that the
    code implementing the screen did not move, so the shadow book also checks
    this at open and settlement time. A freeze made outside git has no commit
    to compare and is accepted with that limitation.
    """
    payload = load_freeze(freeze_path)
    recorded = payload.get("git") or {}
    expected = recorded.get("commit") if isinstance(recorded, dict) else None
    if not expected:
        return []
    current = _git_state(Path(root))
    if not current.get("commit"):
        return ["could not read the current git commit"]
    if current["commit"] != expected:
        return [
            f"commit: frozen {expected}, current {current['commit']}"
        ]
    recorded_dirty = recorded.get("dirty")
    if recorded_dirty is False and current.get("dirty"):
        return ["there are tracked changes on top of the frozen code"]
    return []


def freeze_config(
    config_dir: Path | str,
    evidence_dir: Path | str,
    *,
    root: Path | None = None,
    force: bool = False,
) -> tuple[Path, Path, dict[str, Any]]:
    """Write an archived manifest and the active pointer.

    A freeze is not silently rotated. If a different active freeze exists,
    ``force`` is required; the old manifest remains in ``freezes/`` so existing
    shadow entries can still be verified against the rules they were opened
    with.
    """

    output = Path(evidence_dir)
    manifest = build_freeze(config_dir, root=root)
    payload = manifest.as_dict()
    archive = output / "freezes" / f"{manifest.freeze_id}.json"
    active = output / "freeze.json"

    current: dict[str, Any] | None = None
    if active.exists():
        current = load_freeze(active)
        if current.get("freeze_id") != manifest.freeze_id and not force:
            raise EvidenceError(
                "an active freeze already exists; use --force to rotate it "
                "(the previous one is archived)"
            )
        if current.get("freeze_id") == manifest.freeze_id:
            # Re-running the same freeze is idempotent and must not rewrite the
            # timestamp of an existing evidence record.
            if not archive.exists():
                _atomic_write(archive, _json_text(current))
            return active, archive, current

    if archive.exists():
        existing = load_freeze(archive)
        if existing.get("combined_sha256") != manifest.combined_sha256:
            raise EvidenceError(
                f"freeze_id collision for {manifest.freeze_id}; not overwriting"
            )
    else:
        _atomic_write(archive, _json_text(payload))

    _atomic_write(active, _json_text(payload))
    return active, archive, payload


def resolve_archive(book_path: Path, relative: str | None) -> Path | None:
    if not relative:
        return None
    candidate = Path(relative)
    if not candidate.is_absolute():
        candidate = book_path.parent / candidate
    return candidate if candidate.is_file() else None

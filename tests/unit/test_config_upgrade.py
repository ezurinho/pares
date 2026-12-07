"""An older config directory still opens after a release adds optional keys."""

from __future__ import annotations

import shutil
from pathlib import Path

import yaml

from pares.config.loaders import load_config


def test_a_packaged_default_is_used_when_no_config_exists(
    tmp_path: Path, monkeypatch
) -> None:
    source = Path(__file__).resolve().parents[2] / "config"
    shutil.copytree(source, tmp_path / "config.default")
    monkeypatch.chdir(tmp_path)

    loaded = load_config()

    assert loaded.root == tmp_path
    assert loaded.settings.mode == "paper"


def test_settings_without_later_path_keys_use_their_defaults(tmp_path: Path) -> None:
    config = tmp_path / "config"
    shutil.copytree(Path("config"), config)
    settings_path = config / "settings.yaml"
    settings = yaml.safe_load(settings_path.read_text(encoding="utf-8"))
    for later_key in ("universe_dir", "evidence_dir", "rate_limits"):
        settings.pop(later_key, None)
    settings_path.write_text(yaml.safe_dump(settings, sort_keys=False), encoding="utf-8")

    loaded = load_config(config)

    assert loaded.universe_dir == loaded.root / "data" / "universe"
    assert loaded.evidence_dir == loaded.root / "docs" / "evidence"
    assert loaded.settings.rate_limits == {}

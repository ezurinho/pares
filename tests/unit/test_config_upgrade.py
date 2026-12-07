"""An older config directory still opens after a release adds optional keys."""

from __future__ import annotations

import shutil
from pathlib import Path

import yaml

from pares.config.loaders import load_config


def test_settings_without_later_path_keys_use_their_defaults(tmp_path: Path) -> None:
    config = tmp_path / "config"
    shutil.copytree(Path("config"), config)
    settings_path = config / "settings.yaml"
    settings = yaml.safe_load(settings_path.read_text(encoding="utf-8"))
    for later_key in ("universe_dir", "evidence_dir", "rate_limits"):
        settings.pop(later_key, None)
    settings_path.write_text(yaml.safe_dump(settings, sort_keys=False), encoding="utf-8")

    loaded = load_config(config)

    assert str(loaded.universe_dir).endswith("data/universe")
    assert str(loaded.evidence_dir).endswith("docs/evidence")
    assert loaded.settings.rate_limits == {}

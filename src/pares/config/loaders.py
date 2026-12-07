"""Load the four YAML files into one validated object."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import sys

import yaml

from pares.config.models import Costs, Settings, Strategy, Universe


class ConfigError(RuntimeError):
    pass


@dataclass(frozen=True, slots=True)
class AppConfig:
    root: Path
    settings: Settings
    universe: Universe
    costs: Costs
    strategy: Strategy

    @property
    def lake_dir(self) -> Path:
        return self.root / self.settings.lake_dir

    @property
    def quality_dir(self) -> Path:
        return self.root / self.settings.quality_dir

    @property
    def reports_dir(self) -> Path:
        return self.root / self.settings.reports_dir

    @property
    def universe_dir(self) -> Path:
        return self.root / self.settings.universe_dir

    @property
    def evidence_dir(self) -> Path:
        return self.root / self.settings.evidence_dir


def _read_yaml(path: Path) -> dict:
    if not path.is_file():
        raise ConfigError(f"missing config file: {path}")
    with path.open("r", encoding="utf-8") as handle:
        payload = yaml.safe_load(handle)
    if not isinstance(payload, dict):
        raise ConfigError(f"config file must contain a mapping: {path}")
    return payload


def _resolve_config_dir(config_dir: Path | str) -> Path:
    """Prefer a user's config; a packaged build falls back to its template."""
    path = Path(config_dir)
    if path.is_dir() or path != Path("config"):
        return path

    candidates = [Path("config.default")]
    if getattr(sys, "frozen", False):
        candidates.append(Path(sys.executable).resolve().parent / "config.default")
    for candidate in candidates:
        if candidate.is_dir():
            return candidate
    return path


def load_config(config_dir: Path | str = Path("config")) -> AppConfig:
    config_path = _resolve_config_dir(config_dir)
    if not config_path.is_dir():
        raise ConfigError(f"config directory not found: {config_path}")
    root = config_path.resolve().parent

    try:
        settings = Settings(**_read_yaml(config_path / "settings.yaml"))
        universe = Universe(**_read_yaml(config_path / "universe.yaml"))
        costs = Costs(**_read_yaml(config_path / "costs.yaml"))
        strategy = Strategy(**_read_yaml(config_path / "strategy.yaml"))
    except ConfigError:
        raise
    except Exception as exc:  # pydantic and yaml both surface here
        raise ConfigError(f"invalid configuration: {exc}") from exc

    if settings.primary_venue != universe.venue:
        raise ConfigError(
            f"universe.venue={universe.venue} does not match settings.primary_venue="
            f"{settings.primary_venue}"
        )

    return AppConfig(
        root=root,
        settings=settings,
        universe=universe,
        costs=costs,
        strategy=strategy,
    )

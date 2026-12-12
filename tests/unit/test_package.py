import re
import tomllib
from pathlib import Path

import pares
from typer.testing import CliRunner

from pares.cli import app


def _project_version() -> str:
    project = tomllib.loads(Path("pyproject.toml").read_text(encoding="utf-8"))
    return project["project"]["version"]


def test_dunder_version_matches_pyproject() -> None:
    assert pares.__version__ == _project_version()


def test_version_flag_prints_the_package_version() -> None:
    result = CliRunner().invoke(app, ["--version"])
    assert result.exit_code == 0
    assert result.output.strip() == f"pares {_project_version()}"


def test_frozen_version_fallback_matches_pyproject() -> None:
    source = Path("src/pares/__init__.py").read_text(encoding="utf-8")
    fallback = re.findall(r'__version__ = "([^"]+)"', source)[-1]
    assert fallback == _project_version()


def test_uv_lock_matches_pyproject() -> None:
    lock = tomllib.loads(Path("uv.lock").read_text(encoding="utf-8"))
    entry = next(package for package in lock["package"] if package["name"] == "pares")
    assert entry["version"] == _project_version()

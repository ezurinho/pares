import tomllib
from pathlib import Path

import pares


def _project_version() -> str:
    project = tomllib.loads(Path("pyproject.toml").read_text(encoding="utf-8"))
    return project["project"]["version"]


def test_dunder_version_matches_pyproject() -> None:
    assert pares.__version__ == _project_version()


def test_uv_lock_matches_pyproject() -> None:
    lock = tomllib.loads(Path("uv.lock").read_text(encoding="utf-8"))
    entry = next(package for package in lock["package"] if package["name"] == "pares")
    assert entry["version"] == _project_version()

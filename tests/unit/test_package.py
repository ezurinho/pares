import tomllib
from pathlib import Path

import pares


def test_dunder_version_matches_pyproject() -> None:
    project = tomllib.loads(Path("pyproject.toml").read_text(encoding="utf-8"))
    assert pares.__version__ == project["project"]["version"]

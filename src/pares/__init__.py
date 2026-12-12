"""Statistical arbitrage research system (paper only)."""

from importlib.metadata import PackageNotFoundError, version as _package_version
from pathlib import Path
import tomllib

_project = Path(__file__).resolve().parents[2] / "pyproject.toml"
if _project.is_file():  # a source tree wins over stale installed metadata
    with _project.open("rb") as _handle:
        __version__ = tomllib.load(_handle)["project"]["version"]
else:
    try:
        __version__ = _package_version("pares")
    except PackageNotFoundError:  # a frozen build without dist-info
        __version__ = "0.2.41"

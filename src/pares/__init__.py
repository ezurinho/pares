"""Statistical arbitrage research system (paper only)."""

from importlib.metadata import PackageNotFoundError, version as _package_version
from pathlib import Path
import tomllib

try:
    __version__ = _package_version("pares")
except PackageNotFoundError:  # a source tree that was never installed
    _project = Path(__file__).resolve().parents[2] / "pyproject.toml"
    if _project.is_file():
        with _project.open("rb") as _handle:
            __version__ = tomllib.load(_handle)["project"]["version"]
    else:  # a frozen build without dist-info and without the project file
        __version__ = "0+unknown"

"""Statistical arbitrage research system (paper only)."""

from importlib.metadata import PackageNotFoundError, version as _package_version

try:
    __version__ = _package_version("pares")
except PackageNotFoundError:  # a source tree that was never installed
    __version__ = "0+unknown"

"""Tests for the declared sub-universe file.

The walk-forward asks the loader for a start date and a symbol list. A bad file
must fail before the run reads the lake: a slice with an unknown symbol or a
missing date would otherwise block the gate again, or return a full-universe
start that hides the late listings.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from pares.config.models import SymbolSpec
from pares.config.subuniverse import load_subuniverse

DECLARED = [
    SymbolSpec(symbol="BTC", group="core"),
    SymbolSpec(symbol="ARB", group="l2_defi"),
    SymbolSpec(symbol="POL", group="l2_defi"),
    SymbolSpec(symbol="SEI", group="alt_l1"),
]


def write(tmp_path: Path, text: str) -> Path:
    path = tmp_path / "slice.yaml"
    path.write_text(text, encoding="utf-8")
    return path


def test_reads_name_start_and_symbols(tmp_path: Path) -> None:
    path = write(
        tmp_path,
        "name: late\nstart: 2025-11-14\nsymbols: [arb, pol, SEI]\nwhy: late listings\n",
    )
    sub = load_subuniverse(path, DECLARED)
    assert sub.name == "late"
    assert sub.start == "2025-11-14"
    assert sub.symbols == ("ARB", "POL", "SEI")
    assert sub.why == "late listings"


def test_refuses_a_symbol_outside_the_universe(tmp_path: Path) -> None:
    path = write(
        tmp_path,
        "name: late\nstart: 2025-11-14\nsymbols: [ARB, DOGE]\nwhy: late\n",
    )
    with pytest.raises(ValueError, match="outside the universe: DOGE"):
        load_subuniverse(path, DECLARED)


def test_refuses_a_missing_start(tmp_path: Path) -> None:
    path = write(tmp_path, "name: late\nsymbols: [ARB]\nwhy: late\n")
    with pytest.raises(ValueError, match="start must be YYYY-MM-DD"):
        load_subuniverse(path, DECLARED)


def test_refuses_a_day_that_does_not_exist(tmp_path: Path) -> None:
    path = write(
        tmp_path,
        "name: late\nstart: '2025-02-30'\nsymbols: [ARB]\nwhy: late\n",
    )
    with pytest.raises(ValueError, match="start must be YYYY-MM-DD"):
        load_subuniverse(path, DECLARED)


def test_refuses_an_empty_symbol_list(tmp_path: Path) -> None:
    path = write(tmp_path, "name: late\nstart: 2025-11-14\nsymbols: []\nwhy: late\n")
    with pytest.raises(ValueError, match="has no symbols"):
        load_subuniverse(path, DECLARED)


def test_the_repository_slice_loads() -> None:
    """The file the report will name must pass the same checks."""
    from pares.config.loaders import load_config  # noqa: PLC0415

    cfg = load_config(Path("config"))
    sub = load_subuniverse(Path("config/subuniverses/late-listings.yaml"), list(cfg.universe.symbols))
    assert sub.start == "2025-11-15"
    assert sub.symbols == ("ARB", "POL", "SEI")

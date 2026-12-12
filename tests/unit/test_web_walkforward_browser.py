"""The walk-forward panel in a real browser.

The static asset test proves the IDs exist. This test loads the shipped
walk-forward code in headless Chrome, paints the demo study and inspects the
live DOM and the canvas pixels.
"""

from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
HARNESS = ROOT / "tests" / "browser" / "walkforward.html"


def _chrome() -> str:
    configured = os.environ.get("CHROME_PATH", "")
    if configured and Path(configured).exists():
        return configured
    for name in ("google-chrome", "chromium", "chromium-browser", "chrome"):
        found = shutil.which(name)
        if found:
            return found
    candidates = [
        Path(os.environ.get("PROGRAMFILES", "")) / "Google/Chrome/Application/chrome.exe",
        Path(os.environ.get("PROGRAMFILES(X86)", "")) / "Google/Chrome/Application/chrome.exe",
        Path(os.environ.get("LOCALAPPDATA", "")) / "Google/Chrome/Application/chrome.exe",
    ]
    candidates.extend(Path.home().glob(".cache/ms-playwright/chromium-*/chrome-linux64/chrome"))
    for candidate in candidates:
        if candidate.exists():
            return str(candidate)
    pytest.fail("Chrome is required for the walk-forward browser test")


def _dom(case: str) -> str:
    url = HARNESS.as_uri() + "?case=" + case
    result = subprocess.run(
        [
            _chrome(),
            "--headless=new",
            "--no-sandbox",
            "--disable-gpu",
            "--disable-dev-shm-usage",
            "--allow-file-access-from-files",
            "--virtual-time-budget=2000",
            "--dump-dom",
            url,
        ],
        capture_output=True,
        text=True,
        timeout=45,
    )
    assert result.returncode == 0, result.stderr
    return result.stdout


def test_the_chart_draws_one_bar_per_window_and_the_running_total() -> None:
    dom = _dom("data")

    assert 'data-ready="1"' in dom
    assert 'data-painted="1"' in dom
    assert 'data-windows="2"' in dom
    assert 'data-cumulative="100"' in dom
    assert 'data-net5="-20"' in dom
    assert 'data-series="4"' in dom
    assert "Net 5x" in dom
    assert "1/2 pass" in dom
    assert "OOS net $100" in dom
    assert "5x cost -$20" in dom
    assert 'id="walkforward-empty" hidden' in dom
    assert 'id="walkforward-chart" style="width:600px;height:150px"' in dom
    assert 'data-rows="2"' in dom
    assert 'data-bar-width="53568"' in dom
    assert 'data-bars-painted="1"' in dom
    assert "Out-of-sample result for each window" in dom
    assert "2026-01-30 -&gt; 2026-02-28" in dom
    assert "1.800" in dom
    assert "0.600" in dom
    assert ">pass<" in dom
    assert ">fail<" in dom
    assert 'data-rows="3"' in dom
    assert "Cost and drawdown by symbol" in dom
    assert ">BTC<" in dom
    assert "$15" in dom
    assert 'data-net-leg="22.50"' in dom
    assert 'data-net-leg="20.00"' in dom
    assert "$12" in dom
    assert "50.0%" in dom
    assert "width: 50%;" in dom
    assert "dd-share" in dom
    assert 'id="walkforward-edge-rows" data-rows="3"' in dom
    assert "Best and worst symbols by net result" in dom
    assert "Each leg carries half of its pair result" in dom
    assert dom.index(">Best<") < dom.index(">Worst<")
    assert ">100%<" in dom
    assert ">0%<" in dom
    assert 'id="walkforward-alert" data-alerts="1"' in dom
    assert "new worst window" in dom
    assert "BTC: -$34 in window 2, worse than -$20." in dom


def test_a_one_window_study_uses_its_own_net_as_the_running_total() -> None:
    dom = _dom("one")

    assert 'data-painted="1"' in dom
    assert 'data-windows="1"' in dom
    assert 'data-cumulative="120.5"' in dom
    assert "1/1 pass" in dom


def test_the_export_button_downloads_a_csv_with_every_column() -> None:
    dom = _dom("click")

    assert 'data-export-disabled="0"' in dom
    assert 'data-filename="pares-walkforward-2026-03-30.csv"' in dom
    assert "window,IS,OOS,net,net_5x,PF,trades" in dom
    assert "1,2026-01-01 -&gt; 2026-01-30,2026-01-30 -&gt; 2026-02-28,120.50,42.50,1.800,4" in dom
    assert "2,2026-01-31 -&gt; 2026-02-28,2026-02-28 -&gt; 2026-03-30,-20.50,-62.50,0.600,2" in dom


def test_csv_quotes_a_field_with_a_comma_and_a_quote() -> None:
    dom = _dom("escape")

    assert '"2026-01-30, ""x""' in dom


def test_the_window_filter_paints_only_the_last_five() -> None:
    dom = _dom("filter")

    assert 'data-ready="1"' in dom
    assert 'data-windows="5"' in dom
    assert 'data-rows="5"' in dom
    assert "· 5/14" in dom
    assert 'id="walkforward-limit"' in dom


def test_an_empty_study_says_how_to_create_one_and_draws_nothing() -> None:
    dom = _dom("empty")

    assert 'data-ready="1"' in dom
    assert "no study" in dom
    assert "No saved walk-forward report" in dom
    assert 'id="walkforward-empty" style=""' not in dom
    assert 'id="walkforward-chart" style="width:600px;height:150px" hidden' in dom
    assert 'data-painted="0"' in dom
    assert 'data-export-disabled="1"' in dom
    assert 'data-rows="0"' in dom
    assert 'id="walkforward-table-scroll" hidden' in dom
    assert 'id="walkforward-edge-scroll" hidden' in dom

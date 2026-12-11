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
    assert "1/2 pass" in dom
    assert "OOS net $100" in dom
    assert 'id="walkforward-empty" hidden' in dom
    assert 'id="walkforward-chart" style="width:600px;height:150px"' in dom


def test_a_one_window_study_uses_its_own_net_as_the_running_total() -> None:
    dom = _dom("one")

    assert 'data-painted="1"' in dom
    assert 'data-windows="1"' in dom
    assert 'data-cumulative="120.5"' in dom
    assert "1/1 pass" in dom


def test_an_empty_study_says_how_to_create_one_and_draws_nothing() -> None:
    dom = _dom("empty")

    assert 'data-ready="1"' in dom
    assert "no study" in dom
    assert "No saved walk-forward report" in dom
    assert 'id="walkforward-empty" style=""' not in dom
    assert 'id="walkforward-chart" style="width:600px;height:150px" hidden' in dom
    assert 'data-painted="0"' in dom

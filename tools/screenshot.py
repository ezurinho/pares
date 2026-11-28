"""Regenerate docs/network.png from the running board.

    make screenshot        # needs `pares serve` on 127.0.0.1:8088

Playwright is not a project dependency: `uv run --with playwright` installs it
in an ephemeral environment. The first run also downloads a headless Chromium
(~280 MB, cached in ~/.cache/ms-playwright).
"""

from __future__ import annotations

import re
import sys
import urllib.error
import urllib.request
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "docs" / "network.png"
URL = "http://127.0.0.1:8088/"
# 1120 px is the narrowest viewport that still shows the ranking next to the
# graph; 2x keeps the small monospace labels sharp.
VIEWPORT = {"width": 1120, "height": 900}
SCALE = 2

# A node or an edge touching the canvas border means the layout is clipping.
EDGE_SCAN = """() => {
  const canvas = document.querySelector('#graph');
  const ctx = canvas.getContext('2d');
  const { width: w, height: h } = canvas;
  const pixels = ctx.getImageData(0, 0, w, h).data;
  const rowHas = (y) => {
    for (let x = 0; x < w; x++) if (pixels[(y * w + x) * 4 + 3] > 8) return true;
    return false;
  };
  const colHas = (x) => {
    for (let y = 0; y < h; y++) if (pixels[(y * w + x) * 4 + 3] > 8) return true;
    return false;
  };
  let clipped = false;
  for (let y = 0; y < 2; y++) clipped = clipped || rowHas(y);
  for (let y = h - 2; y < h; y++) clipped = clipped || rowHas(y);
  for (let x = 0; x < 2; x++) clipped = clipped || colHas(x);
  for (let x = w - 2; x < w; x++) clipped = clipped || colHas(x);
  return clipped;
}"""


def empty_graph_reason(chip: str) -> str | None:
    """Why the graph must not be published, or None when it has content."""
    match = re.search(r"(\d+)\s*símbolos\s*·\s*(\d+)\s*enlaces", chip)
    if not match:
        return f"no pude leer el estado del grafo ({chip!r})"
    nodes, edges = int(match.group(1)), int(match.group(2))
    if not nodes or not edges:
        return f"el grafo está vacío ({nodes} símbolos, {edges} enlaces)"
    return None


def main() -> int:
    try:
        urllib.request.urlopen(f"{URL}api/health", timeout=3).read()
    except (urllib.error.URLError, TimeoutError):
        print(f"No hay tablero en {URL}: arrancalo con `pares serve`.", file=sys.stderr)
        return 1

    OUT.parent.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        # reduced_motion stops the pulse, so the same lake always yields the
        # same PNG.
        page = browser.new_page(
            viewport=VIEWPORT, device_scale_factor=SCALE, reduced_motion="reduce"
        )
        page.goto(URL, wait_until="networkidle")
        page.wait_for_selector("#graph-top li", state="attached", timeout=20_000)
        page.wait_for_timeout(1200)  # let the force layout settle and paint
        reason = empty_graph_reason(page.locator("#graph-chip").inner_text())
        if reason:
            print(f"No se sobrescribe {OUT.name}: {reason}.", file=sys.stderr)
            browser.close()
            return 1
        if page.evaluate(EDGE_SCAN):
            print("El grafo toca el borde del canvas: revisá fit() en web/graph.js.", file=sys.stderr)
            browser.close()
            return 1
        panel = page.locator(".panel-graph")
        panel.scroll_into_view_if_needed()
        page.wait_for_timeout(400)
        panel.screenshot(path=str(OUT))
        browser.close()
    print(f"Listo: {OUT.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

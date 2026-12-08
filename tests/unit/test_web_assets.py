from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def test_dashboard_does_not_repaint_canvases_on_a_permanent_frame_loop():
    app = (ROOT / "web" / "app.js").read_text(encoding="utf-8")
    graph = (ROOT / "web" / "graph.js").read_text(encoding="utf-8")

    assert "requestAnimationFrame(frame)" not in app
    assert "requestAnimationFrame(loop)" not in graph

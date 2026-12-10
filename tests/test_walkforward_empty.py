"""The walk-forward must not report a run that never reached the screen.

A slice that the universe rule empties in every window has no trades and no
marks. Before this guard the command wrote a zero-trade report and said
"no OOS edge", which claimed a test that never ran.
"""

from __future__ import annotations

from types import SimpleNamespace

from pares.backtest.walkforward import no_window_reached


def window(index: int, error: str | None = None) -> SimpleNamespace:
    return SimpleNamespace(plan=SimpleNamespace(index=index), error=error)


def test_every_window_without_a_selection_stops_the_run() -> None:
    reason = no_window_reached(
        [window(0, "universe leaves fewer than two symbols") for _ in range(4)]
    )
    assert reason == "universe leaves fewer than two symbols"


def test_one_good_window_lets_the_run_continue() -> None:
    assert no_window_reached([window(0, "nope"), window(1)]) is None


def test_an_empty_plan_is_not_a_blocked_run() -> None:
    assert no_window_reached([]) is None

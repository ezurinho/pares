from pares.cli import plan_windows

STEP = 3_600_000


def test_empty_series_requests_the_whole_range() -> None:
    assert plan_windows(None, None, 0, 10 * STEP, STEP) == [(0, 10 * STEP)]


def test_series_missing_older_history_backfills_backwards() -> None:
    # Smoke run downloaded 5..10; the full range starts at 0.
    assert plan_windows(5 * STEP, 10 * STEP, 0, 20 * STEP, STEP) == [
        (0, 4 * STEP),
        (11 * STEP, 20 * STEP),
    ]


def test_series_missing_recent_bars_only_goes_forward() -> None:
    assert plan_windows(0, 10 * STEP, 0, 20 * STEP, STEP) == [(11 * STEP, 20 * STEP)]


def test_complete_series_asks_for_nothing() -> None:
    assert plan_windows(0, 19 * STEP, 0, 19 * STEP, STEP) == []


def test_backward_window_cannot_overlap_the_existing_first_bar() -> None:
    windows = plan_windows(5 * STEP, 10 * STEP, 0, 20 * STEP, STEP)
    assert windows[0][1] == 4 * STEP

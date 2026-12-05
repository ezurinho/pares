from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest

from pares.stats.screen import (
    DAY_MS,
    ScreenParams,
    build_pair_pool,
    evaluate_pool,
    screen_levels,
)
from pares.stats.stability import (
    _screen_panel,
    adjacent_jaccard,
    default_report_filename,
    fit_factor_model,
    independent_walk_placebo,
    jaccard,
    jaccard_by_lag,
    jaccard_summary,
    null_calibration,
    slice_window,
    pair_key,
    persistence,
    power_curve,
    render_markdown,
    run_selections,
    sensitivity_grid,
    simulate_factor_panel,
    walkforward_power,
    window_specs,
)


def test_run_selections_uses_one_funnel_for_every_is_window(monkeypatch):
    """A per-window refit would break the corrected-for-multiplicity screen."""
    levels = _levels()
    params = ScreenParams(min_obs=20, min_corr=0.35)
    specs = window_specs(
        int(levels.index[0].timestamp() * 1000), windows=2, is_days=120, step_days=60
    )
    seen: list[ScreenParams] = []

    def fake_evaluate(pool, params_arg, **kwargs):
        seen.append(params_arg)
        return SimpleNamespace(shortlist=(), pairs=())

    monkeypatch.setattr("pares.stats.stability.evaluate_pool", fake_evaluate)

    selections, _ = run_selections(levels, params, specs, universe=tuple(levels.columns))

    assert len(selections) == 2
    assert all(item is params for item in seen)


def _levels(seed: int = 1, n: int = 240, symbols: tuple[str, ...] = ("AAA", "BBB", "CCC")) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    common = np.cumsum(rng.normal(0, 0.02, n))
    columns = {}
    for index, symbol in enumerate(symbols):
        loading = 1.0 + 0.3 * index
        noise = np.cumsum(rng.normal(0, 0.01, n))
        columns[symbol] = 100 * np.exp(loading * common + noise)
    return pd.DataFrame(
        columns,
        index=pd.date_range("2023-01-01", periods=n, freq="D", tz="UTC"),
    )


def _selection(index: int, pairs: list[str]) -> SimpleNamespace:
    shortlist = []
    for name in pairs:
        a, b = name.split("-")
        shortlist.append(
            SimpleNamespace(a=a, b=b, q=0.05, beta=1.0, half_life_days=4.0)
        )
    return SimpleNamespace(
        spec=SimpleNamespace(index=index, start=f"2023-{index + 1:02d}-01"),
        result=SimpleNamespace(shortlist=tuple(shortlist)),
        passed=tuple(pair_key(item.a, item.b) for item in shortlist),
        tested=tuple(pair_key(item.a, item.b) for item in shortlist),
    )


def test_jaccard_summary_uses_the_true_median() -> None:
    assert "mediana 0.50" in jaccard_summary([0.0, 1.0])
    assert "mediana 1.00" in jaccard_summary([0.5, 1.0, 1.5])


def test_slice_window_accepts_a_naive_index() -> None:
    levels = _levels()
    levels.index = levels.index.tz_localize(None)
    start_ms = int(pd.Timestamp("2023-01-01", tz="UTC").timestamp() * 1000)
    spec = window_specs(start_ms, windows=1, is_days=30, step_days=1)[0]

    assert len(slice_window(levels, spec)) == 30


def test_window_specs_step_and_length() -> None:
    specs = window_specs(0, windows=3, is_days=180, step_days=30)
    assert [spec.index for spec in specs] == [0, 1, 2]
    assert [spec.start_ms for spec in specs] == [0, 30 * DAY_MS, 60 * DAY_MS]
    assert all(spec.end_ms - spec.start_ms == 180 * DAY_MS for spec in specs)


def test_window_specs_reject_short_windows() -> None:
    with pytest.raises(ValueError):
        window_specs(0, windows=1, is_days=10, step_days=30)


def test_default_report_filename_separates_universe_run() -> None:
    assert default_report_filename(
        "okx", "perp", "2023-01-01", 41, universe_filter=False
    ) == "stability_okx_perp_2023-01-01_41w.json"
    assert default_report_filename(
        "okx", "perp", "2023-01-01", 41, universe_filter=True
    ) == "stability_okx_perp_2023-01-01_41w_universe.json"


def test_run_selections_accepts_one_universe_per_window() -> None:
    params = ScreenParams(
        min_corr=0.3,
        min_obs=150,
        min_half_life_days=0.5,
        max_half_life_days=90,
        adf_kpss_ceiling_days=90,
    )
    levels = _levels(n=240, symbols=("AAA", "BBB", "CCC", "DDD"))
    start_ms = int(levels.index[0].timestamp() * 1000)
    specs = window_specs(start_ms, windows=2, is_days=180, step_days=30)
    selections, pools = run_selections(
        levels,
        params,
        specs,
        universe=("AAA", "BBB", "CCC", "DDD"),
        universes=[("AAA", "BBB"), ("AAA", "CCC")],
    )
    assert [selection.universe for selection in selections] == [
        ("AAA", "BBB"),
        ("AAA", "CCC"),
    ]
    assert [selection.result.symbols for selection in selections] == [
        ("AAA", "BBB"),
        ("AAA", "CCC"),
    ]
    assert len(pools) == 2


def test_run_selections_rejects_universe_count_mismatch() -> None:
    params = ScreenParams(min_corr=0.3, min_obs=150)
    levels = _levels(n=240)
    specs = window_specs(0, windows=2, is_days=180, step_days=30)
    with pytest.raises(ValueError, match="one entry per window"):
        run_selections(
            levels,
            params,
            specs,
            universe=("AAA", "BBB", "CCC"),
            universes=[("AAA", "BBB")],
        )


def test_persistence_counts_windows_and_keeps_direction() -> None:
    selections = [
        _selection(0, ["SOL-ADA", "ETH-XRP"]),
        _selection(1, ["SOL-ADA"]),
        _selection(2, []),
    ]
    rows = persistence(selections)
    top = rows[0]
    assert (top.a, top.b) == ("SOL", "ADA")
    assert top.windows_passed == 2
    assert top.windows_total == 3
    assert top.fraction == pytest.approx(2 / 3)
    assert top.fraction_tested == pytest.approx(1.0)
    assert top.first_window == 0 and top.last_window == 1
    assert [row.windows_passed for row in rows] == [2, 1]


def test_persistence_uses_sorted_keys_so_direction_does_not_duplicate() -> None:
    selections = [
        _selection(0, ["SOL-ADA"]),
        _selection(1, ["ADA-SOL"]),
    ]
    rows = persistence(selections)
    assert len(rows) == 1
    assert rows[0].windows_passed == 2


def test_jaccard_empty_sets_agree_and_disjoint_sets_do_not() -> None:
    assert jaccard(set(), set()) == 1.0
    assert jaccard({("A", "B")}, {("C", "D")}) == 0.0
    assert jaccard({("A", "B"), ("C", "D")}, {("A", "B")}) == pytest.approx(0.5)


def test_jaccard_by_lag_can_skip_empty_windows() -> None:
    selections = [
        _selection(0, ["SOL-ADA"]),
        _selection(1, []),
        _selection(2, ["SOL-ADA"]),
    ]
    with_empty = jaccard_by_lag(selections, max_lag=2)
    without_empty = jaccard_by_lag(selections, max_lag=2, skip_empty=True)
    assert with_empty[1] == pytest.approx(0.0)
    assert 1 not in without_empty  # lag 1 only has an empty pair
    assert without_empty[2] == pytest.approx(1.0)


def test_adjacent_jaccard_reports_sizes() -> None:
    rows = adjacent_jaccard([_selection(0, ["A-B"]), _selection(1, ["A-B", "C-D"])])
    assert len(rows) == 1
    assert rows[0].intersection == 1
    assert rows[0].value == pytest.approx(0.5)


def test_evaluate_pool_matches_screen_levels_on_the_same_frame() -> None:
    params = ScreenParams(
        min_corr=0.3,
        min_obs=150,
        min_half_life_days=0.5,
        max_half_life_days=90,
        adf_kpss_ceiling_days=90,
    )
    levels = _levels(n=240)
    direct = screen_levels(levels, params, days=240)
    pool = build_pair_pool(levels, params)
    replayed = evaluate_pool(pool, params, days=240, obs=len(levels))
    assert direct.passed == replayed.passed
    assert direct.pairs_tested == replayed.pairs_tested
    assert direct.eg_pass == replayed.eg_pass
    assert direct.fdr_pass == replayed.fdr_pass
    assert direct.ou_pass == replayed.ou_pass
    assert [(p.a, p.b, p.passed) for p in direct.pairs] == [
        (p.a, p.b, p.passed) for p in replayed.pairs
    ]


def test_sensitivity_grid_reuses_one_pool() -> None:
    params = ScreenParams(
        min_corr=0.3,
        min_obs=150,
        min_half_life_days=0.5,
        max_half_life_days=90,
        adf_kpss_ceiling_days=90,
    )
    levels = _levels(n=240)
    pool = build_pair_pool(levels, params, corr_floor=0.2, include_reverse=False)
    specs = window_specs(0, windows=1, is_days=240, step_days=30)
    runs = sensitivity_grid(
        [pool],
        specs,
        params,
        min_corrs=(0.3, 0.5),
        qs=(0.1,),
        max_half_lives=(90.0,),
        targets=[("AAA", "BBB")],
    )
    assert len(runs) == 2
    assert all(len(run.passed_per_window) == 1 for run in runs)
    assert set(runs[0].target_windows) == {"AAA–BBB"}


def test_factor_panel_keeps_cross_sectional_correlation() -> None:
    levels = _levels(n=300)
    model = fit_factor_model(levels)
    panel = simulate_factor_panel(model, np.random.default_rng(3), days=180)
    result = _screen_panel(panel, ScreenParams(min_corr=0.3, min_obs=150))
    # The factor must survive the simulation; a panel of independent walks
    # would have zero pairs above the correlation floor.
    assert result.pairs_corr > 0
    assert panel.shape == (180, 3)
    assert np.all(panel.to_numpy() > 0)


def test_null_with_common_factor_does_not_invent_pairs() -> None:
    # The family size matters: BH with three tests is lenient enough that a
    # small synthetic panel can pass a pair by chance. The study uses the real
    # 15-symbol universe, so the regression test matches that family.
    symbols = tuple(f"S{index:02d}" for index in range(15))
    model = fit_factor_model(_levels(n=300, symbols=symbols))
    result = null_calibration(
        model, ScreenParams(min_corr=0.3, min_obs=150), reps=2, days=180, seed=9
    )
    assert result.mean_pairs_corr > 0
    assert result.passed_total == 0


def test_independent_walks_are_vacuous_at_the_correlation_filter() -> None:
    result = independent_walk_placebo(
        ["AAA", "BBB", "CCC"], ScreenParams(min_corr=0.3, min_obs=150), reps=3, seed=4
    )
    assert result.mean_pairs_corr == 0
    assert result.passed_total == 0


def test_power_curve_detects_a_fast_planted_pair() -> None:
    model = fit_factor_model(_levels(n=300))
    points = power_curve(
        model,
        ScreenParams(min_corr=0.3, min_obs=150),
        pair=("AAA", "BBB"),
        half_lives=(1.0,),
        reps=5,
        days=180,
        seed=6,
    )
    assert points[0].corr_pass == 5
    assert points[0].detected >= 3
    assert points[0].rate >= 0.6


def test_walkforward_power_has_expected_shape() -> None:
    result = walkforward_power(windows=41, oos_days=30, reps=500, seed=2)
    assert result.years == pytest.approx(41 * 30 / 365)
    assert result.points[0][1] < 0.1  # no edge: rejection near the nominal 5 %
    assert result.points[-1][1] > 0.8
    assert result.min_sharpe_80 is not None
    assert 1.0 < result.min_sharpe_80 < 2.0
    assert result.windows_for_sharpe["1.0"] > 41


def _render_payload() -> dict:
    return {
        "meta": {
            "generated": "2026-11-28 00:00 UTC",
            "commit": "abc1234",
            "start": "2023-01-01",
            "windows": 1,
            "is_days": 180,
            "step_days": 30,
            "venue": "okx",
            "market": "perp",
            "symbols": ["AAA", "BBB"],
            "excluded": [],
            "command": "pares stability --windows 1",
            "seed": 7,
            "null_reps": 0,
            "power_reps": 0,
            "placebo_reps": 0,
            "block": 10,
            "grid": False,
            "evidence": {
                "run_id": "run-test",
                "git": {"dirty": True},
            },
        },
        "params": {
            "min_corr": 0.5,
            "min_obs": 150,
            "eg_alpha": 0.05,
            "fdr_q": 0.1,
            "min_half_life_days": 0.0833,
            "max_half_life_days": 30.0,
            "min_phi_tstat": -3.0,
            "max_beta_divergence": 0.2,
            "adf_alpha": 0.05,
            "kpss_alpha": 0.05,
        },
        "windows": [
            {
                "index": 0,
                "start": "2023-01-01",
                "end": "2023-06-29",
                "symbols": 2,
                "pairs_corr": 1,
                "pairs_tested": 1,
                "eg_pass": 0,
                "fdr_pass": 0,
                "ou_pass": 0,
                "stationarity_pass": 0,
                "passed": 0,
                "pairs": [],
            }
        ],
        "persistence": [],
        "persistence_summary": {
            "possible": 1,
            "passed": 0,
            "never": 1,
            "union_pairs": 1,
            "untested": 0,
        },
        "jaccard": {
            "adjacent": [],
            "mean": 0.0,
            "median": 0.0,
            "min": 0.0,
            "max": 0.0,
            "by_lag": {},
            "nonempty": None,
            "by_lag_nonempty": {},
        },
        "sensitivity": [],
        "targets": [],
        "null": None,
        "placebo": None,
        "power": [],
        "wf_power": {
            "windows": 2,
            "planned_windows": 2,
            "effective": True,
            "oos_days": 30,
            "years": 0.16,
            "ci_half_width": 1.0,
            "points": [[0.0, 0.05]],
            "min_sharpe_80": None,
            "windows_for_sharpe": {},
            "planned": None,
        },
        "verdict": "sin pares",
    }


def test_render_markdown_smoke() -> None:
    text = render_markdown(_render_payload())
    assert "## Veredicto" in text
    assert "## Reproducción" in text
    assert "pares stability --windows 1" in text
    assert "1 no pasaron" in text
    assert "+ cambios locales" in text
    assert "run `run-test`" in text
    assert "no se congelan IS→OOS" in text


def test_render_markdown_marks_ineffective_power() -> None:
    payload = _render_payload()
    payload["wf_power"].update(
        {"effective": False, "windows": 1, "years": 0.16, "ci_half_width": 31.34}
    )
    text = render_markdown(payload)
    assert "insuficientes" in text
    assert "**1 ventanas activas**" not in text


def test_walkforward_power_rejects_one_window() -> None:
    with pytest.raises(ValueError):
        walkforward_power(windows=1)

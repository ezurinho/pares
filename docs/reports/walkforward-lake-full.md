# Walk-forward OOS with costs, null and funding

Generated: 2026-12-10 08:30 UTC · base commit `18c6d9d` · paper, `live_enabled=false`.
Pre-registration: `docs/preregistration.md` · horizon amendment: `docs/decisions/walkforward-horizon-2026-11-28.md`.

Plan: 41 windows, IS 180 d, OOS 30 d, step 30 d; OOS 2023-06-30 → 2026-11-11. β, μ and σ are frozen in the IS; z is estimated from the hourly spread; the fill is at the next bar open.

Active strategy horizon: 4 of 41 windows, through 2024-11-15 (504 OOS days). The null and BTC are trimmed to the same horizon so the percentile is comparable.
Kill: active.

## Baseline result

| Metric | Base | 2× slippage stress | 2-bar delay |
|---|---:|---:|---:|
| Net | -930.04 USD | -961.22 USD | -699.93 USD |
| Total return | -4.65% | -4.81% | -3.50% |
| Annualized Sharpe | -2.00 | -2.05 | -1.84 |
| Sortino | -2.33 | -2.36 | -2.36 |
| MaxDD MTM | 5.01% | 5.14% | 4.16% |
| Calmar | -0.68 | -0.68 | -0.61 |
| Trades | 206 | 190 | 181 |
| Hit rate | 38.35% | 36.84% | 37.57% |
| Average holding | 0.70 d | 0.75 d | 0.82 d |
| Half-life IS / OOS (median) | 4.05 / 5.82 d | 4.05 / 5.82 d | 4.06 / 4.66 d |
| Net/costs | -0.96 | -0.93 | -0.87 |

Baseline costs: fees 727.91 USD, slippage 145.75 USD, funding -96.02 USD. Gross 39.63 USD; net -930.04 USD. Turnover 13.17× capital per year (one leg; both legs double the turnover).

With realized funding where coverage is complete, the net is -930.04 USD (delta 0.00 USD versus the conservative model).

## First OOS result

Window 0: OOS 2023-06-30 → 2023-07-30 · 13 symbols · 2 pairs in the shortlist · net -228.75 USD · 35 trades · MaxDD 271.79 USD.

| Pair | β | Half-life IS | q |
|---|---:|---:|---:|
| SOL–ADA | 1.10 | 4.06 d | 0.011 |
| AVAX–DOT | 1.27 | 3.51 d | 0.043 |

## Integrated null

The null uses the same rules and costs and is trimmed to the same active horizon as the strategy. `random_pairs` picks random pairs from each window's candidates and keeps the real signals; `random_all` also randomizes entries and sides with the entry probability observed in the strategy.

| Null | Reps | Net percentile | p (net) | Sharpe percentile | p (Sharpe) | Median net | P95 net | Best net | No trades |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Random pairs | 100 | 46.00% | 0.545 | 81.00% | 0.198 | -4.52% | 0.22% | 1.59% | 0 |
| Random entries and sides | 100 | 43.00% | 0.574 | 81.00% | 0.198 | -4.22% | -1.02% | 1.37% | 0 |

The strategy sits at percentile 46.00% of the random-pairs null and 43.00% of the null that also randomizes entries and sides. A low percentile (near 0) means the strategy did worse than almost every null; a high percentile alone is not enough if the bootstrap CI includes zero.

## Bootstrap and benchmark

Block bootstrap of 10 days, 1000 repeats: Sharpe 95% CI [-3.89, 1.63], median -1.25; return 95% CI [-6.52%, 2.26%].

BTC buy-and-hold over the same OOS span: return 193.54%, Sharpe 1.83, MaxDD 32.31%, net 38,708.83 USD on the initial capital.

## Funding

Funding events per leg: 0 realized of 856 (0.00%). Windows with a realized event: 0/41. Conservative funding: -96.02 USD. Funding rate per 8 h that brings net to zero: -8.69 bp.

Most of the OOS has no complete funding history. The conservative model charges the adverse rate to both legs; the realized column only replaces that assumption when the whole interval is covered. Rates are not mixed within one interval.

## Kill criteria

| Criterio | Estado | Detalle |
|---|---|---|
| Minimum closed trades | pass | 206 of 40 |
| OOS days | pass | 504 of 60 |
| Maximum drawdown | fail | 1,006.18 USD of 1,000.00 USD |
| Net/costs | fail | -0.96 of 2.00 |

Global kill: **fail** (Maximum drawdown; Net/costs)
Kill drawdown is measured in USD from the run's equity peak; the percentage MaxDD uses that same peak as its denominator.

## Synthetic positive control

Result: **PASS**; real autopsy interpretable.
Panel: 41 windows × OOS 30 d (IS 180 d), seed 7; A–B selected in 35 windows.
Synthetic engine: 3,460.22 USD, 79 trades, Sharpe 4.10, stress 3,392.06 USD; kill passes.

| Check | Status | Detail |
|---|---|---|
| prepare_windows prepares the whole plan | pass | 41/41 windows; 0 with errors |
| The planted pair passes the gate in most windows | pass | 35/41 windows; minimum=20 |
| The selection does not add pairs outside the control | pass | extra pairs=[] |
| The no-edge panel does not select A–B | pass | windows with A–B=[] |
| The no-edge panel produces no trades | pass | trades=0; net=0.00 USD |
| The planted pair has recoverable parameters | pass | β=0.951; HL=1.73 d |
| The engine executes trades | pass | 79 trades (minimum 10) |
| The configured kill is met without firing | pass | kill=active; stopped=None; all checks |
| The planted edge survives costs | pass | net=3,460.22 USD; gross=4,102.20; costs=641.98 |
| The edge survives slippage stress | pass | stress net=3,392.06 USD |
| Base Sharpe is positive | pass | Sharpe=4.10 |
| Stress Sharpe is positive | pass | Sharpe=4.02 |
| Fills execute at their bar's open | pass | 158 legs checked against the open of their bar |
| Future mutation changes no entry | pass | original entries=79; mutated=79; same entries=True |

---

## Verdict

No OOS edge: the strategy net is negative after costs. No variant is promoted.

## Limits

- Conservative funding across almost the whole OOS: only windows with complete coverage use the realized rate.
- The stop and time stop are evaluated at the close and filled at the next open; there is no intrabar stop.
- The BTC benchmark is buy-and-hold without costs, not a traded portfolio.
- The random_all null uses the entry probabilities observed in the strategy, not a perfectly independent distribution.
- The gate and the universe were not changed in this study.
- Minimum free margin is not implemented. Per-pair realized drawdown now blocks a pair; the portfolio kill still uses aggregate drawdown and the minimum sample.
- The pre-registration lives in docs/preregistration.md and was added in the same commit as the engine, after the run; it is not a pre-registration committed before looking at OOS.
- Sub-universe lake-full: 17 symbols from 2023-01-01. These figures are not comparable to the full-universe report.

This report changes neither the gate nor the universe. The run is paper: there is no real execution path, credentials or orders.

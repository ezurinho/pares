# Walk-forward OOS with costs, null and funding

Generated: 2026-12-11 01:06 UTC · base commit `b7b9edc` · paper, `live_enabled=false`.
Pre-registration: `docs/preregistration.md` · horizon amendment: `docs/decisions/walkforward-horizon-2026-11-28.md`.

Plan: 41 windows, IS 180 d, OOS 30 d, step 30 d; OOS 2023-06-30 → 2026-11-11. β, μ and σ are frozen in the IS; z is estimated from the hourly spread; the fill is at the next bar open.

Active strategy horizon: 4 of 41 windows, through 2024-11-14 (503 OOS days). The null and BTC are trimmed to the same horizon so the percentile is comparable.
Kill: active.

## Baseline result

| Metric | Base | 2× slippage stress | 2-bar delay |
|---|---:|---:|---:|
| Net | -996.66 USD | -1,066.90 USD | -986.84 USD |
| Total return | -4.98% | -5.33% | -4.93% |
| Annualized Sharpe | -2.38 | -2.50 | -2.44 |
| Sortino | -2.82 | -2.94 | -2.88 |
| MaxDD MTM | 5.10% | 5.45% | 5.11% |
| Calmar | -0.71 | -0.71 | -0.71 |
| Trades | 106 | 99 | 83 |
| Hit rate | 29.25% | 27.27% | 30.12% |
| Average holding | 1.30 d | 1.39 d | 1.68 d |
| Half-life IS / OOS (median) | 3.90 / 5.81 d | 3.98 / 5.81 d | 4.05 / 5.81 d |
| Net/costs | -0.74 | -0.74 | -0.98 |

Baseline costs: fees 1,054.67 USD, slippage 211.22 USD, funding -88.13 USD. Gross 357.36 USD; net -996.66 USD. Turnover 6.38× capital per year (one leg; both legs double the turnover).

With realized funding where coverage is complete, the net is -996.66 USD (delta 0.00 USD versus the conservative model).

## First OOS result

Window 0: OOS 2023-06-30 → 2023-07-30 · 13 symbols · 2 pairs in the shortlist · net -229.88 USD · 17 trades · MaxDD 269.02 USD.

| Pair | β | Half-life IS | q |
|---|---:|---:|---:|
| SOL–ADA | 1.10 | 4.06 d | 0.011 |
| AVAX–DOT | 1.27 | 3.51 d | 0.043 |

## Integrated null

The null uses the same rules and costs and is trimmed to the same active horizon as the strategy. `random_pairs` picks random pairs from each window's candidates and keeps the real signals; `random_all` also randomizes entries and sides with the entry probability observed in the strategy.

Null not run in this diagnostic run (`--null-reps 0`).

## Bootstrap and benchmark

Block bootstrap of 10 days, 100 repeats: Sharpe 95% CI [-5.10, 0.68], median -2.13; return 95% CI [-9.70%, 1.07%].

BTC buy-and-hold over the same OOS span: return 196.10%, Sharpe 1.85, MaxDD 32.31%, net 39,219.30 USD on the initial capital.

## Funding

Funding events per leg: 0 realized of 814 (0.00%). Windows with a realized event: 0/41. Conservative funding: -88.13 USD. Funding rate per 8 h that brings net to zero: -10.31 bp.

Most of the OOS has no complete funding history. The conservative model charges the adverse rate to both legs; the realized column only replaces that assumption when the whole interval is covered. Rates are not mixed within one interval.

## Kill criteria

| Criterio | Estado | Detalle |
|---|---|---|
| Minimum closed trades | pass | 106 of 40 |
| OOS days | pass | 503 of 60 |
| Maximum drawdown | fail | 1,022.19 USD of 1,000.00 USD |
| Net/costs | fail | -0.74 of 2.00 |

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
- Costs scaled by 3: fees and slippage are multiplied, funding and borrow are not.
- Sub-universe lake-full: 17 symbols from 2023-01-01. These figures are not comparable to the full-universe report.

This report changes neither the gate nor the universe. The run is paper: there is no real execution path, credentials or orders.

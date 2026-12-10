# Walk-forward OOS with costs, null and funding

Generated: 2026-12-10 05:13 UTC · base commit `d7570bb` · paper, `live_enabled=false`.
Pre-registration: `docs/preregistration.md` · horizon amendment: `docs/decisions/walkforward-horizon-2026-11-28.md`.

Plan: 4 windows, IS 180 d, OOS 30 d, step 30 d; OOS 2026-05-14 → 2026-09-11. β, μ and σ are frozen in the IS; z is estimated from the hourly spread; the fill is at the next bar open.

**Diagnostic run:** the plan or the market does not match the 41×30 perp reference autopsy; the positive control does not certify it.

Active strategy horizon: 1 of 4 windows, through 2026-06-12 (30 OOS days). The null and BTC are trimmed to the same horizon so the percentile is comparable.
Kill: active.

## Baseline result

| Metric | Base | 2× slippage stress | 2-bar delay |
|---|---:|---:|---:|
| Net | -281.41 USD | -310.86 USD | -300.04 USD |
| Total return | -1.41% | -1.55% | -1.50% |
| Annualized Sharpe | -7.16 | -7.45 | -7.08 |
| Sortino | -6.88 | -7.12 | -6.87 |
| MaxDD MTM | 1.69% | 1.84% | 1.70% |
| Calmar | -9.37 | -9.46 | -9.89 |
| Trades | 38 | 38 | 23 |
| Hit rate | 23.68% | 23.68% | 26.09% |
| Average holding | 0.33 d | 0.33 d | 0.53 d |
| Half-life IS / OOS (median) | 2.73 / 872.66 d | 2.73 / 872.66 d | 2.73 / 872.66 d |
| Net/costs | -1.50 | -1.44 | -2.62 |

Baseline costs: fees 147.52 USD, slippage 29.53 USD, funding -10.18 USD. Gross -94.19 USD; net -281.41 USD. Turnover 44.93× capital per year (one leg; both legs double the turnover).

With realized funding where coverage is complete, the net is -281.41 USD (delta 0.00 USD versus the conservative model).

## First OOS result

Window 0: OOS 2026-05-14 → 2026-06-13 · 15 symbols · 2 pairs in the shortlist · net -281.41 USD · 38 trades · MaxDD 337.41 USD.

| Pair | β | Half-life IS | q |
|---|---:|---:|---:|
| XRP–AVAX | 0.99 | 2.73 d | 0.022 |
| SOL–AVAX | 1.15 | 4.11 d | 0.084 |

## Integrated null

The null uses the same rules and costs and is trimmed to the same active horizon as the strategy. `random_pairs` picks random pairs from each window's candidates and keeps the real signals; `random_all` also randomizes entries and sides with the entry probability observed in the strategy.

| Null | Reps | Net percentile | p (net) | Sharpe percentile | p (Sharpe) | Median net | P95 net | Best net | No trades |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Random pairs | 100 | 50.00% | 0.505 | 29.67% | 0.707 | -1.42% | 0.58% | 1.17% | 9 |
| Random entries and sides | 100 | 42.00% | 0.584 | 24.42% | 0.759 | -1.12% | 0.53% | 1.52% | 14 |

The strategy sits at percentile 50.00% of the random-pairs null and 42.00% of the null that also randomizes entries and sides. A low percentile (near 0) means the strategy did worse than almost every null; a high percentile alone is not enough if the bootstrap CI includes zero.

## Bootstrap and benchmark

Block bootstrap of 10 days, 788 repeats: Sharpe 95% CI [-9.14, 4.10], median -4.93; return 95% CI [-2.23%, 0.13%].

BTC buy-and-hold over the same OOS span: return -20.19%, Sharpe -6.39, MaxDD 27.47%, net -4,038.11 USD on the initial capital.

## Funding

Funding events per leg: 0 realized of 74 (0.00%). Windows with a realized event: 0/4. Conservative funding: -10.18 USD. Funding rate per 8 h that brings net to zero: -26.65 bp.

Most of the OOS has no complete funding history. The conservative model charges the adverse rate to both legs; the realized column only replaces that assumption when the whole interval is covered. Rates are not mixed within one interval.

## Kill criteria

| Criterio | Estado | Detalle |
|---|---|---|
| Minimum closed trades | fail | 38 of 40 |
| OOS days | fail | 30 of 60 |
| Maximum drawdown | pass | 339.41 USD of 1,000.00 USD |
| Net/costs | fail | -1.50 of 2.00 |

Global kill: **fail** (Minimum closed trades; OOS days; Net/costs)
Kill drawdown is measured in USD from the run's equity peak; the percentage MaxDD uses that same peak as its denominator.

## Synthetic positive control

Result: **FAIL**; real autopsy NOT interpretable.
Panel: 4 windows × OOS 30 d (IS 180 d), seed 7; A–B selected in 1 windows.
Synthetic engine: 194.48 USD, 4 trades, Sharpe 6.95, stress 191.24 USD; kill does not pass.

| Check | Status | Detail |
|---|---|---|
| prepare_windows prepares the whole plan | pass | 4/4 windows; 0 with errors |
| The planted pair passes the gate in most windows | fail | 1/4 windows; minimum=2 |
| The selection does not add pairs outside the control | pass | extra pairs=[] |
| The no-edge panel does not select A–B | pass | windows with A–B=[] |
| The no-edge panel produces no trades | pass | trades=0; net=0.00 USD |
| The planted pair has recoverable parameters | pass | β=0.874; HL=1.95 d |
| The engine executes trades | fail | 4 trades (minimum 10) |
| The configured kill is met without firing | fail | kill=active; stopped=None; Minimum closed trades; OOS days |
| The planted edge survives costs | pass | net=194.48 USD; gross=228.24; costs=33.76 |
| The edge survives slippage stress | pass | stress net=191.24 USD |
| Base Sharpe is positive | pass | Sharpe=6.95 |
| Stress Sharpe is positive | pass | Sharpe=6.86 |
| Fills execute at their bar's open | pass | 8 legs checked against the open of their bar |
| Future mutation changes no entry | fail | original entries=4; mutated=5; same entries=False |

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
- Diagnostic run: the plan/market does not match the reference 41x30 perp autopsy; the synthetic control does not certify it.

This report changes neither the gate nor the universe. The run is paper: there is no real execution path, credentials or orders.

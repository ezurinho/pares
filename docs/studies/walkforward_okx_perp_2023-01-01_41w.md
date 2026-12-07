# Walk-forward OOS with costs, null and funding

Generado: 2026-11-28 22:31 UTC · commit base `671d8c3` · paper, `live_enabled=false`.
Pre-registro: `docs/preregistration.md` · enmienda de horizonte:
`docs/decisions/walkforward-horizon-2026-11-28.md`.

Plan: 41 windows, IS 180 d, OOS 30 d, step 30 d; OOS 2023-06-30 → 2026-11-11. β, μ and σ
are frozen in the IS; z is estimated on the hourly spread; the fill goes to the open of
the next bar.

Strategy active horizon: 1 of 41 windows, until 2023-07-24 (24 days OOS). The null and
BTC are clipped to the same horizon so that the percentile is comparable. Kill: active.

## Resultado base

| Metric | Base | Stress 2× slippage | Delay 2 bars |
|---|---:|---:|---:|
| Neto | -977.18 USD | -981.02 USD | -234.10 USD |
| Retorno total | -4.89% | -4.91% | -1.17% |
| Sharpe anualizado | -19.22 | -19.17 | -4.82 |
| Sortino | -13.85 | -13.83 | -5.78 |
| MaxDD MTM | 5.01% | 5.03% | 1.47% |
| Calmar | -10.51 | -10.90 | -10.96 |
| Trades | 195 | 179 | 101 |
| Hit rate | 30.26% | 30.73% | 41.58% |
| Holding medio | 0.14 d | 0.14 d | 0.26 d |
| Half-life IS / OOS (mediana) | 4.06 / 4.66 d | 4.06 / 4.66 d | 4.06 / 4.66 d |
| Neto/costes | -1.30 | -1.22 | -0.60 |

Base costs: fees 615.37 USD, slippage 123.13 USD, funding -13.18 USD. Gross -225.50 USD;
net -977.18 USD. Turnover 229.97× the capital per year (one leg; both legs double the
turn).

With funding done where there is full coverage, the net is -977.18 USD (delta 0.00 USD
against conservative).

## Primer resultado OOS

Window 0: OOS 2023-06-30 → 2023-07-30 · 13 symbols · 2 pairs in the shortlist · net
-977.18 USD · 195 trades · MaxDD 1,000.81 USD.

| Par | β | Half-life IS | q |
|---|---:|---:|---:|
| SOL–ADA | 1.10 | 4.06 d | 0.011 |
| AVAX–DOT | 1.27 | 3.51 d | 0.043 |

## Nulo integrado

The null uses the same rules and costs and cuts to the same active horizon as the
strategy. `random_pairs` chooses random pairs among the candidates in each window and
retains the real signals; `random_all` also randomizes entries and sides, with the entry
probability observed in the strategy.

| Null | Reps | Net percentile | p (net) | Sharpe Percentile | p (Sharpe) | Net median | P95 net | Best net | No trades |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Pares aleatorios | 100 | 2.00% | 0.980 | 4.26% | 0.958 | -1.23% | 1.05% | 1.49% | 6 |
| Entradas y lados aleatorios | 100 | 1.00% | 0.990 | 3.41% | 0.966 | -0.60% | 1.05% | 1.69% | 12 |

The strategy is at the 2.00% percentile of the null of random pairs and at the 1.00% of
the null that also randomizes inputs and sides. A low percentile (close to 0) means that
the strategy performed worse than almost all of the nulls; a high percentile, by itself,
is also not enough if the bootstrap CI includes zero.

## Bootstrap y benchmark

Bootstrap by 10-day blocks, 1000 repetitions: Sharpe 95% CI [-30.45, -14.76], median
-22.02; return 95% CI [-7.17%, -3.88%].

BTC buy-and-hold in the same OOS tranche: return -4.15%, Sharpe -2.10, MaxDD 7.73%, net
-830.56 USD on initial capital.

## Funding

Funding events per leg: 0 carried out out of 128 (0.00%). Windows with an event carried
out: 0/41. Conservative funding: -13.18 USD. Funding rate for 8 hours that takes the net
to zero: -73.16 bp.

Most of the OOS does not have a complete funding history. The conservative model charges
the adverse rate to both legs; the realized column only replaces that assumption when
the entire interval is covered. Rates are not mixed within the same interval.

## Kill criteria

| Criterio | Estado | Detalle |
|---|---|---|
| Minimum sample of closed trades | meets | 195 of 40 |
| OOS days | does not comply | 24 of 60 |
| Maximum Drawdown | does not comply | 1,004.02 USD from 1,000.00 USD |
| Net/costs | does not comply | -1.30 out of 2.00 |

Global Kill: **does not comply** (OOS Days; Maximum Drawdown; Net/Costs) Kill drawdown
is measured in USD from the peak equity of the run; the percentage MaxDD uses that same
peak as the denominator.

## Veredicto

Without edge OOS: the strategy net is negative after costs. No variant is promoted.

## Limits

- Conservative funding in almost all OOS: only fully hedged windows use realized rate.
- The stop and time-stop are evaluated at the close and filled at the next open; there is no intrabar stop.
- The BTC benchmark is a no-cost buy-and-hold, not an operated portfolio.
- The null random_all uses the observed entry probabilities in the strategy, not a perfect independent distribution.
- The gate and the universe were not changed in this study.
- Pair drawdown and minimum free margin were not implemented: kill uses aggregate drawdown and minimum sample.
- The pre-registration is in docs/preregistration.md and was incorporated in the same commit as the engine, after the run; It's not a pre-registration committed before looking at OOS.

This report does not change the gate or the universe. The run is paper: there is no real
execution path, credentials or orders.

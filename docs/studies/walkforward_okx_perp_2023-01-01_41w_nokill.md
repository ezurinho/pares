# Walk-forward OOS with costs, null and funding

Generado: 2026-11-28 23:15 UTC · commit base `671d8c3` · paper, `live_enabled=false`.
Pre-registro: `docs/preregistration.md` · enmienda de horizonte:
`docs/decisions/walkforward-horizon-2026-11-28.md`.

Plan: 41 windows, IS 180 d, OOS 30 d, step 30 d; OOS 2023-06-30 → 2026-11-11. β, μ and σ
are frozen in the IS; z is estimated on the hourly spread; the fill goes to the open of
the next bar.

Strategy active horizon: 12 of 41 windows, until 2026-06-13 (1080 days OOS). The null
and BTC are clipped to the same horizon so that the percentile is comparable. Kill:
disabled (diagnostic).

## Resultado base

| Metric | Base | Stress 2× slippage | Delay 2 bars |
|---|---:|---:|---:|
| Neto | -9,496.30 USD | -10,368.91 USD | -5,571.88 USD |
| Retorno total | -47.48% | -51.84% | -27.86% |
| Sharpe anualizado | -5.92 | -6.34 | -4.18 |
| Sortino | -6.05 | -6.37 | -4.65 |
| MaxDD MTM | 47.55% | 51.91% | 27.99% |
| Calmar | -0.41 | -0.42 | -0.37 |
| Trades | 2178 | 2178 | 1130 |
| Hit rate | 32.64% | 30.81% | 38.67% |
| Holding medio | 0.26 d | 0.26 d | 0.49 d |
| Half-life IS / OOS (mediana) | 3.42 / 5.91 d | 3.42 / 5.91 d | 3.42 / 5.91 d |
| Neto/costes | -1.18 | -1.16 | -1.15 |

Base costs: fees 6,380.74 USD, slippage 1,276.88 USD, funding -362.71 USD. Gross
-1,475.97 USD; net -9,496.30 USD. Turnover 53.91× the capital per year (one leg; both
legs double the turn).

With funding done where there is full coverage, the net is -9,496.30 USD (delta 0.00 USD
against conservative).

## Primer resultado OOS

Window 0: OOS 2023-06-30 → 2023-07-30 · 13 symbols · 2 pairs in the shortlist · net
-1,247.74 USD · 261 trades · MaxDD 1,274.58 USD.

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
| Pares aleatorios | 20 | 25.00% | 0.762 | 25.00% | 0.762 | -37.58% | -31.09% | -26.98% | 0 |
| Entradas y lados aleatorios | 20 | 10.00% | 0.905 | 20.00% | 0.810 | -34.27% | -19.19% | -17.45% | 0 |

The strategy is in the 25.00% percentile of the null of random pairs and in the 10.00%
of the null that also randomizes inputs and sides. A low percentile (close to 0) means
that the strategy performed worse than almost all of the nulls; a high percentile, by
itself, is also not enough if the bootstrap CI includes zero.

## Bootstrap y benchmark

Bootstrap by 10-day blocks, 500 repetitions: Sharpe 95% CI [-7.78, -4.22], median -5.94;
return 95% CI [-61.37%, -30.87%].

BTC buy-and-hold in the same OOS tranche: return 111.60%, Sharpe 0.77, MaxDD 52.88%, net
22,320.80 USD on initial capital.

## Funding

Funding events per leg: 0 carried out out of 3288 (0.00%). Windows with an event carried
out: 0/41. Conservative funding: -362.71 USD. Funding rate for 8 hours that takes the
net to zero: -25.18 bp.

Most of the OOS does not have a complete funding history. The conservative model charges
the adverse rate to both legs; the realized column only replaces that assumption when
the entire interval is covered. Rates are not mixed within the same interval.

## Kill criteria

| Criterio | Estado | Detalle |
|---|---|---|
| Minimum sample of closed trades | meets | 2178 of 40 |
| OOS days | meets | 1080 of 60 |
| Maximum Drawdown | does not comply | 9,523.15 USD from 1,000.00 USD |
| Net/costs | does not comply | -1.18 out of 2.00 |

Global Kill: **does not comply** (Max Drawdown; Net/Costs) Kill drawdown is measured in
USD from the peak equity of the run; the percentage MaxDD uses that same peak as the
denominator.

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

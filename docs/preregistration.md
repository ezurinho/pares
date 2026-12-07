# OOS walk-forward pre-registration

Date: 2026-11-28. Status: paper only, `live_enabled=false`. Base commit: `671d8c3`. The
engine, the report and this pre-registration are incorporated in the commit of this
study, after the run; There was no previous commit with the pre-registration.

## Hypothesis

The pair selection of the current gate, applied only with information from the IS and
executed with realistic costs, produces a positive OOS net PnL and higher than a null
benchmark that preserves the same active horizon, rules and costs (the horizon amendment
cuts both if the kill is activated).

No edge is asserted if the OOS does not outperform the nulls, if the Sharpe bootstrap IC
includes zero, or if the result disappears with stressed slippage.

## Design frozen before looking at OOS

- 41 windows: IS 180 days, OOS 30 days, step 30 days, from 2023-01-01.
- The IS runs `screen` with the current gate and universe; they are not changed
thresholds, filters or the listing/ADV rule in this study.
- β freezes with daily IS closures; μ and σ freeze with the spread
SI schedule. The z OOS uses those parameters without re-estimation.
- Signal at closing; fill to the open of the next bar. The delay variant of
two bars is reported as sensitivity, not as an alternative strategy.
- An operation has four fills taker (two-legged entry and exit).
- Linear slippage `alpha × notional / ADV`, with floor and cap of `config/costs.yaml`;
Stress multiplies the slippage by 2.
- Conservative funding: adverse rate of `0.0001` for 8 hours in each leg. The variant
performed uses the venue rate only if the entire interval is covered; If not, return to
the conservator. Assumptions are not mixed within an interval.
- Sizing dollar-neutral: 10% of equity per leg, maximum 5 pairs and budget
de stop risk agregado de 500 USD.
- Kill: 40 closed trades, 60 OOS days, maximum drawdown 1,000 USD and net/costs
≥ 2. The minimum sample is evaluated before any conclusion.
- Null: 100 repetitions of `random_pairs` (random pairs between candidates,
real signals) and 100 of `random_all` (random pairs, entries and sides, with the
observed entry probability). Seed 7; same seed must reproduce the same result bit by
bit.
- Moving Bootstrap by 10-day blocks on daily returns; 1,000 repetitions.
- Benchmark: BTC buy-and-hold on the same OOS tranche, without costs.

## Trials and decisions that are not touched

There is no search for OOS thresholds. A base specification, a slippage stress
specification, a delay specification and a realized funding specification are run. The
number of trials is 4; Any subsequent gate or universe changes require a separate
decision note and cannot be submitted as part of this pre-registration.

## Criterio de lectura

The result is reported with the base and stress column, the null percentile, the
bootstrap CI and the kill verdict. A net positive with an insufficient sample, or that
does not exceed nulls, is reported as inconclusive. No variants are promoted to
production with this study.

## Known limits

- OKX's funding story covers only the final stretch; most of the OOS
use the conservative assumption. Coverage and break-even rate are reported.
- The stop and time-stop are evaluated at the close and filled at the next open; no
There is an intrabar stop in this first run.
- The universe is the 23 surviving symbols of the lake; does not include symbols
dead nor a complete point-in-time universe.
- The BTC benchmark is not an operated portfolio nor does it pay costs.

## Enmienda de horizonte (2026-11-28)

The full run triggered the kill on window 0. In order not to compare 24 days of strategy
against 41 windows of null/BTC, the primary comparison is clipped to the active horizon;
see `docs/decisions/walkforward-horizon-2026-11-28.md`. The 41 planned windows are still
in the report and no threshold, gate or universe was changed.

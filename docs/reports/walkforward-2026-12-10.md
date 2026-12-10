# Walk-forward report, 2026-12-10

Paper only. `live_enabled` is false. No order path was used or added.

## Data quality first

`pares verify-data` ran on the lake at 04:15 UTC. All 73 series pass the
admission gate: coverage is 100% or better per series, no duplicates, no gaps
above the limit, no flat bars, no non-positive prices. The report is
`data/quality/20261210T041559Z.json`.

## Walk-forward

The walk-forward did not run. The data-quality gate inside the command refused
three windows, so there is no out-of-sample number to report.

| Window start | Windows | What blocked it |
|---|---|---|
| 2023-01-01 | 41 | ARB starts 81 days late (84.89% coverage), POL has no bars |
| 2024-01-01 | 8 | POL starts 267 days late (36.35% coverage) |
| 2025-01-01 | 6 | SEI starts 317 days late (11.86% coverage) |

A pair that lists after the window starts has no history for the in-sample fit.
The gate refuses the whole run, which is the correct behaviour: a coverage of
36% is not a sample.

## What has edge

Nothing yet. There is no out-of-sample result, so no pair has shown an edge
after costs. The cost model is in place and tested: taker fees, linear slippage
with a floor, a cap and a stress multiplier, funding from the realised rate or
the conservative adverse rate, and borrow for a spot leg.

## What to do next

1. Backfill the late listings, or start every window at or after the last
   listing date in the universe.
2. Re-run this command with frozen parameters and the null.
3. Only then read the drawdown and the kill line.

Until then, no claim of edge is supported.

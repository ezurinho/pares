# Walk-forward report, 2026-12-10

Paper only. `live_enabled` is false. No order path was used or added.

## Data quality first

`pares verify-data` ran on the lake at 04:15 UTC. All 73 series pass the
admission gate: coverage is 100% or better per series, no duplicates, no gaps
above the limit, no flat bars, no non-positive prices. The report is
`data/quality/20261210T041559Z.json`.

## The full-universe start was blocked

The 2023-01-01 start fails the coverage gate because three declared symbols
listed later. The gate is correct: a window cannot fit a symbol that has no
history yet.

| Window start | Windows | What blocked it |
|---|---|---|
| 2023-01-01 | 41 | ARB starts 81 days late (84.89% coverage), POL has no bars |
| 2024-01-01 | 8 | POL starts 267 days late (36.35% coverage) |
| 2025-01-01 | 6 | SEI starts 317 days late (11.86% coverage) |

## The late-listing sub-universe

The slice is declared in `config/subuniverses/late-listings.yaml`: ARB, POL and
SEI, start `2025-11-15`. The command is

```
pares walkforward --subuniverse config/subuniverses/late-listings.yaml --windows 4
```

**Backfill ran on 2026-12-10.** It added 21 or 22 bars to each series, up to the
current bar (the ARB spot series gained 22). It did not move a single start
date: the venue has no bars before a listing. The lake starts stay at
2023-03-23 (ARB), 2024-09-24 for the POL perp and 2024-09-04 for its spot
series, and 2025-11-14 (SEI). Funding history is thinner: the venue publishes
89 days, from 2026-09-12.

The slice produced **no result**. Every window stopped at the universe rule,
which runs once per window and is not part of the slice:

| Symbol | Reason | Number at 2025-11-15 | Rule |
|---|---|---|---|
| SEI | listed too late | 0.69 days before the start | 365 days |
| ARB | ADV too low | 21.61 M USD | 25 M USD |
| POL | ADV too low | 5.23 M USD | 25 M USD |

SEI passes 365 days on 2026-11-14. That leaves 25 days of lake data, less than
one 180-day in-sample window. **No out-of-sample number exists for these three
symbols under the current rules. The volume floor still blocks ARB and POL.**

The run now stops with exit code 1 and writes no report when every window has
no selection. Before this change it wrote a zero-trade report and said "no OOS
edge", which claimed a test that never ran. The slice is kept because it names
the block instead of hiding it: when the lake and the ADV grow, the same file
runs.

## The real out-of-sample number

The full universe starts on `2025-11-15`, the first day every declared symbol
has a full bar. The raw output is in
`docs/reports/walkforward-full-2026-12-10.md`. Plan: 4 windows, IS 180 days,
OOS 30 days, step 30 days, frozen parameters, full costs, funding and stops.

**One window traded.** Window 0 found two pairs and traded 38 times. Windows 1
to 3 found no pair that passed the screen, so they hold no position and no
mark. The active horizon is 30 days, not four months: the run has one OOS
window with a result and three without one.

| Window | OOS | Symbols | Pairs in the shortlist | Trades | Net USD |
|---|---|---:|---:|---:|---:|
| 0 | 2026-05-14 → 2026-06-13 | 15 | 2 | 38 | -281.41 |
| 1 | 2026-06-13 → 2026-07-13 | 14 | 0 | 0 | 0.00 |
| 2 | 2026-07-13 → 2026-08-12 | 15 | 0 | 0 | 0.00 |
| 3 | 2026-08-12 → 2026-09-11 | 15 | 0 | 0 | 0.00 |

| Metric | Value |
|---|---:|
| Net after costs | **-281.41 USD** |
| Return | -1.41% |
| Sharpe (annualized) | -7.16 |
| Max drawdown, plan-wide | 1.69% = 338.43 USD |
| Trades | 38 |
| Hit rate | 23.68% |
| Fees / slippage / funding | 147.52 / 29.53 / -10.18 USD |
| Gross before costs | -94.19 USD |
| Pairs in window 0 | XRP–AVAX, SOL–AVAX (15 symbols) |

The strategy is **not** better than chance. It sits at percentile 50.0% of the
random-pairs null (p = 0.505) and 42.0% of the null that also randomizes entries
and sides (p = 0.584). The bootstrap 95% Sharpe interval is [-9.14, 4.10] and it
contains zero. BTC buy-and-hold returned -20.19% over the same span, so the
market fell and the strategy lost less, but a loss with no measured edge is
not a result to promote.

The kill criteria fail: 38 closed trades of 40, 30 out-of-sample days of 60, and
a net/costs ratio of -1.50 against 2.00. The drawdown passes: 338.43 USD of the
1,000 USD budget. The window table quotes the window MTM peak (337.41 USD); the
drawdown line above is the plan-wide figure, measured from the equity peak. They
are two measures of the same loss, not two losses.

## Limits

- **No edge after costs.** The net is negative and the null cannot be told apart
  from the strategy. This is the whole finding.
- **The synthetic control fails on this plan** (the planted pair is selected in
  1 window of 4, the minimum is 2). The report is marked diagnostic: the engine
  is not certified by the control on a 4-window plan.
- One active window of four. Longer windows need more lake history after
  2025-11-15.
- Funding has no realized coverage in this span (0 of 74 events); the
  conservative adverse rate is used.

## What to do next

1. Backfill SEI, ARB and POL before their lake start, and raise the ADV sample
   with older data. Then the sub-universe slice can run.
2. Run the 41-window reference plan once the lake covers 2023 with every
   declared symbol. The synthetic control certifies that shape; this one does
   not.
3. Do not promote any variant on this report. No number here supports a claim of
   edge.

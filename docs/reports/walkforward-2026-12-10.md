# Walk-forward report, 2026-12-10

Paper only. `live_enabled` is false. No order path was used or added.

**With this data and these costs, the pair strategy has no edge.** Over the
out-of-sample span 2023-06-30 to 2026-11-11 it lost **930.04 USD (-4.65%)** on
206 trades. Gross before costs was **+39.63 USD**; fees, slippage and funding
took **969.68 USD**. The kill line failed on both counts: drawdown measured
**1,006.18 USD** from the equity peak against the 1,000 USD budget, and net
over costs was **-0.96** against the required 2.00. The result is not better
than chance: null p **0.545** for random pairs and **0.574** for random entries
and sides. Bitcoin returned **+193.54%** over the same window, so the loss is
the strategy's, not the market's. The loss survives a halving of the fee and
slippage assumptions and grows at double costs. No variant is promoted.

## Data quality first

`pares verify-data` ran on the lake at 04:15 UTC. All 73 series pass the
admission gate: coverage is 100% or better per series, no duplicates, no gaps
above the limit, no flat bars, no non-positive prices. The report is
`data/quality/20261210T041559Z.json`.

## Why the full universe cannot start in 2023

Six of the 23 declared symbols listed after the lake start, so the coverage
gate refuses every window that starts before 2025-11-14.

| Window start | Windows | What blocked it |
|---|---|---|
| 2023-01-01 | 41 | ARB starts 81 days late (84.89% coverage), POL has no bars |
| 2024-01-01 | 8 | POL starts 267 days late (36.35% coverage) |
| 2025-01-01 | 6 | SEI starts 317 days late (11.86% coverage) |

That gate is correct. A window cannot fit a symbol that has no history yet.

## The widest sample: 17 symbols from the lake start

`config/subuniverses/lake-full.yaml` keeps the 17 symbols whose perp series
start on 2023-01-01. No start date is invented: 2023-01-01 is the first day of
the lake. The run is 41 windows, IS 180 days, OOS 30 days, step 30 days,
out-of-sample 2023-06-30 → 2026-11-11, with frozen parameters, full costs,
funding and stops.

| Metric | Value |
|---|---:|
| Net after costs | **-930.04 USD** |
| Return | -4.65% |
| Sharpe (annualized) | -2.00 |
| Max drawdown, plan-wide | **1,002.36 USD** = 5.01% of the capital |
| Trades | 206 |
| Hit rate | 38.35% |
| Costs: fees / slippage / funding | 727.91 / 145.75 / 96.02 USD |
| Gross before costs | 39.63 USD |
| Windows with a trade | 4 of 41 (504 out-of-sample days, ends 2024-11-15) |

The strategy made **39.63 USD before costs over three and a half years**. The
three costs took **969.68 USD** (fees 727.91, slippage 145.75, funding 96.02).
The screen found no pair to trade in 37 of the 41 windows, so the whole loss
comes from four windows in 2024.

## Turnover: the costs are 24 times the edge

| Per trade | USD |
|---|---:|
| Gross | 0.19 |
| Fees | 3.53 |
| Slippage | 0.71 |
| Funding | 0.47 |
| **Cost** | **4.71** |
| **Net** | **-4.51** |

206 trades over 504 out-of-sample days is 0.41 trades a day. The average
notional is 1,766.76 USD per leg. The edge is **0.54 basis points per round
trip**; the cost is **13.32 basis points**. One basis point is 0.01%.

Only 96 trades (46.6%) made money before costs, and the median trade lost
2.03 USD gross. A few winners carry the +39.63 USD.

**Break-even.** At 4.71 USD of cost per trade, the average trade must earn
4.71 USD gross. It earns 0.19. The screen needs **24.5 times more gross per
trade**, or **24.5 times fewer trades** with the same total gross: about 8
trades in three and a half years instead of 206. In threshold terms, the
signal must reject 24 of every 25 trades it now accepts.

## What a real edge would need

To survive these costs, a pair signal must clear all of these:

1. **Gross at least 13.3 bps per round trip** at the current turnover, with a
   null test that rejects chance at the 5% level. Today: 0.54 bps and p
   0.545 / 0.574.
2. **Or costs near the edge.** All-in cost must fall to 0.54 bps per round
   trip. The measured cost here is 13.3 bps, and that includes fees, slippage
   and funding. No retail venue removes all three. That path is closed.
3. **Or a rarer, larger dislocation.** The screen must enter only when the
   expected reversion covers several times the round-trip cost. Cutting
   turnover 25 times is not a parameter tweak; it is a different signal.
4. **Or more evidence.** The edge must be measured after these costs, against
   the null, on a sample with more than one market regime. Four active
   windows are not enough to prove a positive result either.

### Cost sensitivity: zero, 0.5x, 1x, 2x, 3x and 5x

The same 41 windows, with the fee and slippage assumptions multiplied. Funding
and borrow are unchanged. A zero multiplier is not legal in the cost model
(the scale must be positive), so the zero row is the 0.001x run: fees and
slippage fall to 2.07 USD, the nearest measured point to no cost. Every
sensitivity run skips the null and uses 100 bootstrap repeats; the base run
uses 100 null reps and 1,000 bootstrap repeats. Each scale reselects the pairs,
so the trade count and the active horizon move with the cost: this is not a
pure cost effect on one fixed trade list.

| Fees and slippage | Net USD | Return | Sharpe | Max drawdown | Trades |
|---|---:|---:|---:|---:|---:|
| 0x (0.001x minus fees) | -251.44 | -1.26% | -0.50 | 4.94% | 461 |
| 0.5x | -711.99 | -3.56% | -1.51 | 4.96% | 244 |
| 1x (base) | -930.04 | -4.65% | -2.00 | 5.01% | 206 |
| 2x | -984.72 | -4.92% | -2.33 | 5.13% | 143 |
| 3x | -996.66 | -4.98% | -2.38 | 5.10% | 106 |
| 5x | -999.15 | -5.00% | -2.71 | 5.11% | 76 |

**Cost it can bear: none.** The 0.001x run (measured net -253.51 USD) pays
2.07 USD of fees and slippage and 102.75 USD of funding. Remove the fees and
slippage and the same 461 trades still lose **251.44 USD** with no fee at all:
funding alone is a cost here.
The break-even point on these 461 trades is a rebate of 251.44 USD, about 0.55
USD per trade, not a fee the run can pay. Above 1x the gross rises (357.36 USD at 3x, 507.38 USD
at 5x) because the screen takes fewer trades, but the net stays near the 1,000
USD drawdown budget and never recovers.

The result is negative at every scale. The 0.5x run trades more (244 against
206) because the cost filter admits more signals when costs are cheaper, so
the loss does not fall by the full fee cut. At 0.001x the filter admits 461
trades and the gross turns negative before any cost is paid: the signal is
weak when it is not hidden by the cost bar.

### Null and bootstrap

| Null | Reps | Net percentile | p (net) |
|---|---:|---:|---:|
| Random pairs | 100 | 46.00% | 0.545 |
| Random entries and sides | 100 | 43.00% | 0.574 |

The strategy is **not better than chance**: it sits below the middle of both
nulls. The block bootstrap 95% Sharpe interval is [-3.89, 1.63] and it holds
zero. BTC buy-and-hold returned 193.54% over the same span (MaxDD 32.31%), so
this is not a falling market that dragged the strategy down.

### Kill criteria

| Criterion | Result | Detail |
|---|---|---|
| Minimum closed trades | pass | 206 of 40 |
| OOS days | pass | 504 of 60 |
| Maximum drawdown | **fail** | 1,006.18 USD of 1,000.00 USD, from the peak |
| Net/costs | **fail** | -0.96 of 2.00 |

The drawdown crosses the 1,000 USD budget by 6 USD. The net/costs ratio is
negative.

## The late-listing slice

`config/subuniverses/late-listings.yaml` names ARB, POL and SEI from
2025-11-15. It produced no result:

| Symbol | Reason | Number at the start | Rule |
|---|---|---|---|
| SEI | listed too late | 0.69 days | 365 days |
| ARB | ADV too low | 21.61 M USD | 25 M USD |
| POL | ADV too low | 5.23 M USD | 25 M USD |

SEI passes 365 days on 2026-11-14, which leaves 25 days of lake data. The run
exits 1 and writes no report when every window has no selection.

## Limits

- 17 of 23 symbols. The six late listings are outside this sample.
- Four active windows of 41. A 206-trade loss over 504 out-of-sample days is a
  real result, but it is not a test of every market regime.
- No realized funding coverage in this span (0 of 856 events); the conservative
  adverse rate is used.
- The synthetic positive control **passes** on this plan: 79 trades, +3,460.22
  USD on a planted edge. The engine can recover an edge, so the negative result
  is not an engine failure.

## What to do next

1. Do not promote any variant. The edge is negative at every cost level.
2. If the screen is kept, test it on the six late listings once their history
   allows a window, in case the 17-symbol sample is the wrong crowd.
3. Re-run this plan after the lake grows, and keep the 41-window shape so the
   control keeps certifying the engine.

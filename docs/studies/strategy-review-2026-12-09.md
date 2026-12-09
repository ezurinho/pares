# Strategy review: data gate, costs and OOS evidence

Generated: 2026-12-09 · paper only · `live_enabled=false` · no order path.

This review separates three things that are easy to mix:

1. what the code can prove on the current checkout;
2. what the published walk-forward already showed;
3. what remains unknown.

It does not promote a pair, a parameter or a live route.

## 1. Current data audit

The local lake in this checkout contains:

- 22 OKX spot series, one timeframe (`1h`);
- 24 hourly bars per series, from 2026-12-01 00:00 to 2026-12-01 23:00 UTC;
- no perp series;
- no funding series.

The admission gate now runs before any screen or walk-forward. Each series
passes the internal 24-bar checks: 100% coverage inside its own span, 0 gaps,
0 duplicate timestamps, 0 non-positive prices, 0 flat bars and 0 outliers.

That is not enough for the study window. For a 30-day in-sample window starting
2026-12-01, each series has 24 of 744 required bars: **3.23% coverage**. For the
reference 180-day in-sample plus 30-day OOS window, each series has 24 of 5,040
bars: **0.48% coverage**. The gate fails closed and the walk-forward stops
before the screen.

The exact failure is:

```text
window coverage 3.2258% below 99.50%
series ends 2592000000 ms before the window
```

The gate writes its JSON report to `data/quality/`. A failed series is not
analyzed.

## 2. Published OOS evidence

The last complete study used a 3.9-year OKX perp lake that is not in this
checkout. Its result is still the only OOS evidence for the strategy:

- plan: 41 windows, IS 180 days, OOS 30 days, step 30 days;
- active horizon: 24.4 OOS days before the portfolio drawdown kill;
- 195 closed trades;
- net: **-977.18 USD** (-4.89%);
- Sharpe: **-19.22**;
- max drawdown: **1,004.02 USD** (5.01%);
- fees: 615.37 USD; slippage: 123.13 USD; funding: -13.18 USD;
- net/costs: **-1.30**, below the required 2.0;
- kill criteria: OOS days, drawdown and net/costs all fail.

The null benchmark also lost money, but its median was less negative than the
strategy: the strategy sat at the 2nd percentile of the random-pair null. That
does not create an edge; the strategy still lost money after costs. The
diagnostic run without the kill covered 12 windows and lost 47.48%. Both runs
say the same thing.

**Verdict: no OOS edge after costs. No pair or parameter is promoted.**

## 3. What the code now enforces

### Data quality before analysis

`check_window_coverage()` compares distinct bars in the requested window with
the bars that window requires. `load_market()` runs both the series checks and
the window check, and stores the results with the market data. The walk-forward
command prints the report, writes it to `data/quality/`, and exits 1 when any
series fails. Missing bars, a short window, duplicate timestamps, non-positive
prices, flat bars, grid misalignment and missing funding all fail closed.

### Frozen walk-forward

Beta, mu and sigma are estimated in the in-sample window and applied unchanged
to the OOS window. A signal at bar `t` is filled at the open of bar `t+1`.
Future bars cannot change an entry decision.

### Full costs

Every operation pays four taker fills, linear slippage with a floor and a cap,
and funding. Conservative funding charges the adverse rate to both legs when an
interval is not fully covered. The stress run doubles slippage. Borrow is zero
for the perp-perp study by construction; `CostModel.borrow_micro()` exists for a
spot short leg, but the current engine does not run spot shorts. That limitation
is stated here instead of hidden.

### Risk

Position size is capped by per-pair gross exposure and by the stop-risk budget.
The portfolio has a drawdown kill. A new per-pair realized drawdown limit blocks
a pair for the rest of the window after it loses its configured budget. The
portfolio kill still runs above the pair limit.

### Pair selection and regime

The screen runs only on the in-sample window. A BTC regime gate blocks a window
when BTC is down more than 20% over 30 days. The gate uses only in-sample daily
closes. It is a risk filter, not a return forecast.

## 4. What works

- The data gate rejects a one-day lake for a 30-day or 180-day study.
- The walk-forward freezes parameters and fills at the next open.
- Costs are explicit and are charged on every fill.
- The portfolio and per-pair drawdown controls are in the engine.
- The positive control still checks that the engine can recover a planted edge.

## 5. What does not work

- The pair strategy has no net edge in the published OOS run.
- The current lake cannot reproduce that run: it has one day of spot bars and no
  perp or funding data.
- Funding coverage in the old lake was poor; most intervals used the
  conservative assumption.
- Stops are evaluated at the close and filled at the next open. There is no
  intrabar stop.
- The regime gate is new and has not been validated on a full OOS lake.

## 6. Next steps

1. Backfill OKX perp bars and funding for the full 2023-01-01 to 2026-11-11
   range.
2. Run `pares verify-data` and require a pass before any study.
3. Rerun the 41-window walk-forward with the new gate and per-pair limit.
4. Report the result even if it is negative. Do not tune until it looks good.

This is paper research. There is no live execution path, no API key with trading
permission and no order route.

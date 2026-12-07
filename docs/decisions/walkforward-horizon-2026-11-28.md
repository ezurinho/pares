# OOS walk-forward horizon amendment

Date: 2026-11-28. Condition: paper only. It doesn't change the gate or the universe.

## What happened

The full run of 41 windows showed that the drawdown kill is activated in window 0: the
strategy is left with 24.4 effective OOS days and the other 40 windows are flat.
Comparing that result against a null or a BTC that runs through all of 2023-06-30 →
2026-11-11 mixes two horizons and makes the percentile not interpretable.

## Decision

The primary comparison uses the **active horizon**: from the first OOS start to the kill
timestamp (or the last mark if there is no kill). The null, the bootstrap, the stress,
the delay and BTC are cut to the same horizon. The 41 planned rows are retained in the
report to make it visible where the strategy stopped.

This is a methodological amendment after observing the kill, not a threshold
optimization: no variants were tested nor the gate changed. It is documented here so
that the report does not read as if the database has gone through 41 active windows.

## Diagnostics without kill

A diagnostic variant was run with The null percentiles are 25% (pairs) and 10% (entries
and sides), with p 0.762 and 0.905: the diagnosis also does not exceed chance. It is not
a pre-registered variant, its 20 repetitions are few for a fine p-value and it does not
replace the primary verdict; It just confirms that the problem is not just the kill.

## Consecuencia

The verdict is read on 1 active window of 41 and 24.4 OOS days. The kill does not comply
for OOS days, drawdown and net/costs; the net is negative. No variant is promoted.

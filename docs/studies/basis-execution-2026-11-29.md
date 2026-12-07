# Execution of basis dislocations — separate review

**Date:** 2026-11-29. **Mode:** paper, `live_enabled=false`. **Status:** read-only
diagnostic; It is not a strategy, a pre-registration or a confirmatory cohort. It is not
mixed with carry, pair walk-forward or queuing rules.

**Update (2026-11-29):** Added a separate OKX public historical order book probe. He
measured 43/43 events; the measured cost is greater than the volume model and the
negative conclusion holds. See
[`basis-execution-book-2026-11-29.md`](basis-execution-book-2026-11-29.md). Font
coverage, cost and license are evaluated in
[`okx-l2-source-2026-11-29.md`](okx-l2-source-2026-11-29.md).

## Pregunta y veredicto

Are 50–300 bp dislocations executable? The price alone does not answer it: it would be
necessary to see the spread and the depth. The local lake does not have L2, quotes or
prints, so this review measures quote volume, ADV per leg and tick, and applies the
project's `CostModel`. OKX's public historical order book was measured in a separate
probe (linked study): confirms that the cost is higher than the model. **Not proven
enforceable.** The 4bp floor is optimistic at $2k and clearly insufficient at $25k; The
verdict depends on the size and there is no chance of fill.

## Datos y muestra

- 46 sets of 1 hour (1,456,220 bars); column `trades` is empty in all,
there are no 1 m or L2, quotes or prints in the lake. The `open` is a print, not an
executable quote. The historical book was obtained separately, from OKX, and is
documented in the linked study.
- 43 `hourly_both` events with `50 <= |basis| <= 300` pb: 3 highs and 40 lows.
It is not the high-only queue table (5 full; 3 OOS: AVAX/DOGE/XRP); Their medians do not
mix.
- Of the 43, 12 do not have 25 complete days of ADV and 21 of the 31 measured are
below the 25 M USD perp floor; With this trailing proxy, **33/43 would not have passed a
25 M USD filter**. The walk-forward window filter was not applied, so the sample is not
the walk-forward universe.
- The canonical queue snapshot was generated with 727,530 aligned bars and 30,317
daily lines. The execution evidence uses that event snapshot and the local lake;
`source_sha256` identifies the inputs. Playback with the current lake is detailed below.

## Playback with current lake (2026-11-29)

The sample was reprocessed with the current lake, without overwriting the canonical
evidence:

| Check | Canonical | Current Lake |
|---|---:|---:|
| Barras alineadas | 727.530 | 727.852 |
| Filas diarias | 30.317 | 30.340 |
| Eventos `hourly_both` | 67 | 67 |
| Eventos filtrados 50–300 pb | 43 | 43 |
| Altas / bajas de eventos | — | 0 / 0 |
| Field differences by event | — | 0 |
| Liquidity and model | — | identical |

The 43 events, their fields, the liquidity per leg and the cost model are identical;
There are no number changes to update. The new run is in
[`basis-execution-2026-11-29-current.json`](../evidence/basis-execution-2026-11-29-current.json)
and the comparison with hashes and `run_id` in
[`basis-execution-2026-11-29-current-comparison.json`](../evidence/basis-execution-2026-11-29-current-comparison.json).
The comparator is
[`tools/basis_execution_compare.py`](../../tools/basis_execution_compare.py); checks all
67 queue events and 43 execution events field by field. The `source_sha256` changes
because it includes the lake, the queue evidence and the instrument snapshot; The lake
provided 322 bars and 23 lines daily. Your `run_id` includes `generated_at`, so the
content identity relies on the file hashes and `source_sha256`, not the `run_id`.
`data_gaps` remains at 1,456,220 1-hour bars, 46 files, 69 parquet and no L2; that
figure counts raw rows of the parquet, while the 727,852 aligned bars count 23 series,
not the same denominator. The published tables remain the canonical snapshot; the
current bullfight is a reproduction, not a new source of truth.

## Volume and ADV per leg

| Metric (43 events, 50–300 bp) | Spot | Perp | Spot/perp (median per event) |
|---|---:|---:|---:|
| Median quote volume at entry time | 1.04M | 9.65M | 14.5% |
| medium trailing ADV (31 with measured ADV) | 2.28M | 15.71M | 14.1% |
| Medium High Side Volume (3 Events) | 14.06M | 43.83M | 34.6% |
| Medium Low Side Volume (40 events) | 0.93M | 8.40M | 13.6% |

The last column is the median of the spot/perp ratios **per event**, not the quotient of
medians; the median ratio for volume is 10.8% (all), 32.1% (high), and 11.0% (low), and
that for ADV is 14.5%, 14.7%, and 16.8%. The median per event is the one used in the
text because it is not dominated by extreme events.

The spot is the thin leg in **43/43** events. They are not dead hours: the median
percentile of spot volume at the entry time is **0.913**; The problem is structural
(spot finer than perp), not that the dislocation occurs with little volume. The project
universe measures the perp ADV for each symbol; If that value were applied to the spot
leg, it would overestimate its liquidity. This probe applies the ADV of each leg.

At project size ($2k per leg, 10% of 20k), the median total slippage is **4.63 bps**
versus the floor of 4 bps; 18/31 events exceed the floor and the p75 is 6.79 bp. At $25k
it rises to **37.36 bp** (26/31 above the floor) and at $100k it rises to **113.25 bp**
(28/31). Of the 22 events with net positive using the floor, 1/22 at $2k, 10/22 at $25k
and 14/22 at $100k become non-positive. The measured low side (29 events) has 4.70 bps
at $2k (62.1% above the floor) and 37.56 bps at $25k; the measured high side (2 events,
AVAX/DOGE; ARB has no ADV) remains at 4.00 bps at $2k, 4.12 bps at $25k and 7.50 bps at
$100k. The asymmetry is the thesis: the side without *borrow* has 2 liquid measures
(AVAX/DOGE) and 1 without ADV (ARB), but there are 3 events; the side with *borrow* is
40/43.

## Tick

In events, 18/43 (42%) have tick >1 bp: 18/40 on the low side and 0/3 on the high side;
median spot 0.85 bp and maximum spot 8.48 bp (8.54 bp in the perp, SOL in both). For
those events, 1 bp per fill is less than one tick: the floor is not representable. The
tick used is that of the current snapshot applied to the event price; the historical
tick may differ. On the high side the tick is <1 bp; the high side problem is not the
tick, it's that there are only 3 events.

## Participation

The quote volume is notional traded, not depth. Capacity at 1% is an upper bound;
participation is calculated on the volume of the entire hour, is ex post, includes
post-open flow and is not available upon entry. At $2k, the bottleneck leg has a median
share of 0.19% (p90 2.33%), 8/43 events are above 1%, and 8/43 are at 1% capacity below
$2k. At $25k the median is 2.40%, 18.6% of events exceed 10% and 1/43 events exceed
100%. At $100k the median is 9.61%, 48.8% exceed 10% and 7/43 exceed 100%. Capacity is
not independent of size: the 4 bp floor is only plausible for a small and liquid trade.

## Order book

The local lake does not have L2. The separate probe downloaded OKX's public historical
order book (400 levels, 72/72 files) and measured all 43 events: median total spread
7.40 bps; medium depth at 10 bp $2,152; round-trip median proxy 18.42 bps at $2k, 87.04
bps at $25k and 150.70 bps at $100k. In the common sample the volume model gave 4.63,
37.46 and 113.25 bp; the book is worse in the median and in 76.7–93.5% of events. At
$2k, 21/43 are not $2k deep at 10 bps and 24/43 remain positive; at $25k, 11/42; at
$100k, 4/30. The detail, quality and limits are in
[`basis-execution-book-2026-11-29.md`](basis-execution-book-2026-11-29.md). The two legs
must be executed simultaneously; The historical book does not measure fill probability
or leg risk, and *borrow* is not modeled for the low side or funding for the perp.

## Conclusion

Dislocations of 50–300 bp are not proven to be executable, and the verdict depends on
the size. At $2k, the floor is not verified: 18/31 events exceed the model floor, 18/43
have tick >1 bp and 8/43 do not absorb $2k at 1%. The measured book is more expensive:
medium round-trip 18.42 bp, 21/43 without $2k depth at 10 bp, 34/43 without $2k at 5 bp
and 24/43 with net positive; the p25 of the net is −33.07 bp. The 2 highs with measured
ADV (AVAX/DOGE) remain on the floor; the third party (ARB) does not have ADV. In the 29
lows measured, 62% exceed the floor and 1/20 positive events become non-positive; the
floor is optimistic, but does not eliminate the majority of the 50/8. At $25k the floor
is clearly insufficient: on the low side, 10/20 positive events become non-positive and
the median slippage of the model is 37.36 bp; the book rises to 87.04 bp and only 11/42
remain positive. At $100k the book gives 150.70 bps and 4/30 positives. The 4 bp floor
is only a limit for a small, liquid and high trade; It is not a universal cost. This
does not prove that it is impossible: it eliminates the claim that it is executable.

The comparison with the band output and the 50/8 and 75/8 cells belongs to the queuing
study; here only the executability of the two legs is measured.

## What it doesn't do

It does not evaluate carry, funding or *borrow*; It does not download data, does not
write to the lake and does not generate orders. It does not measure the probability of
fill. The historical book is measured on the separate probe, which also does not
simulate fills. It is a liquidity diagnosis with quote volume, not a real execution
test. The forward experiment that would measure fills, tail, latency and leg risk is
designed in
[`preregistration-forward-execution.md`](../preregistration-forward-execution.md).

## Playback

```bash
./.tools/uv run python tools/basis_execution_probe.py \
  --json docs/evidence/basis-execution-2026-11-29.json
```

For playback with the current lake, the queue sample is first regenerated and then the
probe is run on that sample:

```bash
./.tools/uv run python tools/basis_tail_probe.py \
  --json docs/evidence/basis-tails-2026-11-29-current.json
./.tools/uv run python tools/basis_execution_probe.py \
  --tail-evidence docs/evidence/basis-tails-2026-11-29-current.json \
  --json docs/evidence/basis-execution-2026-11-29-current.json
```

The canonical evidence is
[`basis-execution-2026-11-29.json`](../evidence/basis-execution-2026-11-29.json). It
includes the 43 events, the detail per leg, ADV trailing, tick, participation and the
model with the `CostModel` of the project. The JSON is the canonical source and does not
include a table per symbol or the $1M notional: the first did not contribute to the
thesis and the second saturates the slippage limit.

The book test is reproduced with:

```bash
./.tools/uv run python tools/basis_execution_book_probe.py \
  --json docs/evidence/basis-execution-book-2026-11-29.json
```

Your evidence is
[`basis-execution-book-2026-11-29.json`](../evidence/basis-execution-book-2026-11-29.json);
It does not write to the lake and does not generate orders. Reproduction with the
current lake confirmed the same 43 events and fields, so the book evidence remains
anchored to the canonical sample; see
[`basis-execution-2026-11-29-current-comparison.json`](../evidence/basis-execution-2026-11-29-current-comparison.json).

`code_sha256` covers `basis_execution_probe.py`, `basis_execution_data.py` and
`probe_common.py`; `probe_sha256` is retained for compatibility. The four hashes are
recomputed from the root of the repository. `source_sha256` and `config_sha256` include
the file path, so they are played with the canonical checkout paths; `code_sha256` is
path independent.

The event input is the canonical queue snapshot
([`basis-tails-2026-11-29.json`](../evidence/basis-tails-2026-11-29.json)), generated
with 727,530 aligned bars and 30,317 daily rows. Replaying with the current lake
(727,852 and 30,340) did not change the 43 events or their fields, and the liquidity and
model are identical; the canonical evidence is preserved and the new run is separated in
[`basis-execution-2026-11-29-current.json`](../evidence/basis-execution-2026-11-29-current.json).

# OKX historical order book — spread and depth in all 43 events

**Date:** 2026-11-29. **Mode:** paper, `live_enabled=false`. **Status:** separate
read-only probe; It is not a strategy, a pre-registration or a confirmatory cohort. It
does not mix with carry, pair walk-forward or queuing rules. **Does not write to the
lake and does not generate orders.**

## Pregunta y veredicto

The central order is spread and depth. The book-walk, the round-trip and the comparison
with the model are secondary diagnostics so as not to read the spread as if it were the
total cost.

Are 50–300 bp dislocations executable? The execution study had measured volume, ADV,
tick and a cost model, but had no book. This probe obtains a public and historical OKX
order book source and measures spread, depth and book-walk in the same 43 events.

**There is a source and 43/43 events were measured.** The book does not rescue the
thesis: the median round-trip proxy is **18.42 bp at $2k**, **87.04 bp at $25k** and
**150.70 bp at $100k**; In the common sample the model gave 4.63, 37.46 and 113.25 bp.
At $2k, 21/43 events are not $2k deep at 10 bps and only 24/43 remain net positive after
30 bps of fees; at $25k it is 11/42 and at $100k it is 4/30. **The negative conclusion
remains**, now with a book instead of without a book. No impossibility is demonstrated:
fills, queuing, and post-entry execution are not modeled.

## Fuente

- `GET https://www.okx.com/api/v5/public/market-data-history`, `module=4`,
400 levels per side, `dateAggrType=daily`.
- `.tar.gz` files with NDJSON; snapshots and L2 updates. No API key, no
credentials and no writing: read only.
- Proven coverage: **72/72 files** for 36 symbol/day pairs and 43
events; **9,297.94 MB** transferred in streaming. Posting is normally T+3.
- 15 unique symbols: APT, ARB, ATOM, AVAX, DOGE, DOT, INJ, NEAR, OP, SEI, SOL,
SUI, TIA, TRX and XRP. Nothing was downloaded or cached in `data/lake`.
- Replay with the current lake confirmed the same 67 queue events and the
same 43 filtered, field by field; the book evidence remains anchored to that sample. See
[`basis-execution-2026-11-29-current-comparison.json`](../evidence/basis-execution-2026-11-29-current-comparison.json).
- The book was not regenerated.** The book probe does not read the lake: download files
OKX history and uses the 43 canonical events as input. The current run only verifies
that those 43 events and their fields did not change; It does not download the 9.3 GB
again.
- The coverage, cost and license of this source against Tardis, Crypto Lake,
CoinAPI and Kaiko are evaluated at
[`okx-l2-source-2026-11-29.md`](okx-l2-source-2026-11-29.md). The bottom line is that
OKX covers all 43 events, but no L2 historical sources resolve fills, queuing or
latency.

### Cadencia y unidades

Old files bring snapshots every **60 s**; those of 2026, every **900 s**. The probe
rebuilds the book with the last snapshot ≤ timestamp of the event and updates up to that
timestamp, with a replay window of 15 min + 5 s. An event is `stale` if the snapshot
exceeds 15 min or if the update lag exceeds 5 min.

Spot sizes are in base currency. Those in **SWAP** are in contracts: multiplying them by
the uncorrected price would have underestimated the depth of the perp. The probe uses
the `contract_value` (`ctVal`) from the local instrument snapshot and applies it only to
the SWAP leg:

| Symbol | ctVal (base/contract) | Symbol | ctVal (base/contract) |
|---|---:|---|---:|
| APT | 1 | ARB | 10 |
| ATOM | 1 | AVAX | 1 |
| DOGE | 1.000 | DOT | 1 |
| INJ | 0,1 | NEAR | 10 |
| OP | 1 | SEI | 10 |
| SOL | 1 | SUI | 1 |
| TIA | 1 | TRX | 1.000 |
| XRP | 100 | — | — |

The `ctVal` is the current instrument snapshot; historical value may differ. It is a
unit limitation, not a price correction. Without this multiplier, TRX was showing a few
dollar depth at 5 bps and the $2k walk only filled a fraction; With the multiplier, the
perp is in comparable units and the TRX round-trip is completed at $2k. The bug was
detected when comparing the SWAP book with the spot and was corrected before this
evidence.

## Method

For each event, the two legs are reconstructed in the input timestamp:

- Spread** of each leg and **total spread** (spot + perp) in bp.
- Depth** at ±5, ±10 and ±25 bp, measured on the entry side of each leg;
The bottleneck is the minimum of the two legs.
- Book-walk** for $2k, $25k and $100k: walking market orders asks (buy)
or bids (sale); slippage of the average price against the mid. It is a lower limit: if
the visible book is not enough, the walk remains incomplete.
- Entry total**: slippage of the entry side of spot + perp, in one
pasada.
- Round-trip proxy**: round trip with **both sides** of each book (purchase and
spot selling, perp buying and selling), not just the entry side. It is not a real exit:
there is no future book and no queue.
- Net** = gross basis of the event − 30 bp of fees − round-trip proxy. The
`gross_bp` comes from the event (entry minus exit) and can be negative even if
`|entry_basis|` exceeds 50 bp if the exit reverts; The book does not recalculate it, it
only provides the cost. The fees come from the execution studio.

It is not written to the lake, it is not cached to disk and no orders are sent. The
probe is deterministic for the same snapshot of files and instruments. It is not
completely autonomous: it takes the events and the `gross_bp` from the execution
evidence, and the lake bars for `mid` vs `open`; The book is downloaded from OKX.

## Calidad

| Check | Result |
|---|---:|
| Eventos medidos | 43/43 |
| Archivos | 72/72 |
| `stale` | 0 |
| `invalid` | 0 |
| `crossed` | 0 |
| Snapshot age mediana | 59.994 ms |
| Snapshot age p75 / p90 | 899.991 / 899.996,8 ms |
| Update lag mediano | 20 ms |
| Update lag p90 / maximum | 297.2 / 999ms |
| Updates by event, median | 4,186 |
| Levels per side, median | 400 (min 110 bid / 105 ask) |
| `mid` vs `open` absoluto, mediana | 1,54 pb |
| `mid` vs `open` absolute, p90/max | 5.87 / 103.87 bp |

The snapshot age has two regimes: old files are ~60 s and files from 2026 are ~900 s;
That's why p75 is 899.991 ms. Still, **0 stale events**: the 15 min window covers the
cadence of 2026. The update lag is milliseconds, not minutes.

The maximum of `mid` vs the book is wide and the `open` on the bar is not a quote. It is
kept as event `ok` because the book is not crossed or stale; is a warning that `open` is
not the mid executable. The ATOM event 2025-10-11 00:00 has a snapshot that matches the
target (0 ms old) and the update is 12 ms later in spot and 2 ms in perp; It is accepted
as near-target and does not change the result (see extremes).

## Resultados

### Spread

| Court | n | Medium | p25 | p75 | p90 | Maximum |
|---|---:|---:|---:|---:|---:|---:|
| Todos | 43 | 7,40 | 3,21 | 11,92 | 18,87 | 227,04 |
| Alto | 3 | 3,52 | 3,21 | 8,64 | 11,72 | 13,76 |
| Bajo | 40 | 7,41 | 3,43 | 11,39 | 20,07 | 227,04 |

The median total spread is 7.40 bp, but the tail is thick: the p90 is 18.87 bp and the
maximum is 227.04 bp. The high side has a low spread (3.52 bps), but there are only 3
events.

### Profundidad

Depth of the **bottleneck** (minimum of spot and perp) on the entry side:

| Umbral | Mediana | p25 | p75 | < $2k | < $25k | < $100k |
|---|---:|---:|---:|---:|---:|---:|
| ±5 pb | 630 | 19 | 1.548 | 34/43 | 42/43 | 43/43 |
| ±10 pb | 2.152 | 782 | 6.383 | 21/43 | 41/43 | 42/43 |
| ±25 pb | 11.159 | 5.430 | 21.996 | 4/43 | 33/43 | 39/43 |

At 10 bps the median is **$2,152**, just above $2k; **21/43 do not absorb $2k** at that
threshold. At 5 bp the median falls to $630 and 34/43 do not absorb $2k. At $25k, 41/43
don't have $25k at 10 bps. Depth is not independent of size: the project operates near
the edge of what the visible book offers.

### Costes

| Notional | Entry completo mediano | Round-trip mediano | Round-trip completo | Neto mediano | Neto positivo |
|---:|---:|---:|---:|---:|---:|
| $2k | 8,57 pb (43/43) | 18,42 pb | 43/43 | +6,68 pb | 24/43 |
| $25k | 39,09 pb (43/43) | 87,04 pb | 42/43 | −57,59 pb | 11/42 |
| $100k | 68,67 pb (36/43) | 150,70 pb | 30/43 | −116,89 pb | 4/30 |

The round-trip at $2k has p25 12.96 bp and p75 29.41 bp; at $25k, 50.07/132.25 bp; at
$100k, 106.65/254.58 bps. The net at $2k has p25 −33.07 bp and p75 +46.04 bp: the
positive median hides a large dispersion. At $25k the p75 is already −0.38 bp: most
events do not cover fees and costs. At $100k only 30/43 have a complete round-trip; the
remaining 13 are incomplete lower bounds. The `Entry total` is a single pass: at $100k
36/43 complete; The median of those 36 is 68.67 bp and that of the 43 entries, including
7 incomplete quotes, is 91.00 bp. It is not used for the net.

### Comparison with the model

The execution study volume model uses ADV and participation; The book measures depth and
spread. In the common sample:

| Notional | n | Libro, mediana | Modelo, mediana | Libro − modelo | Libro < modelo |
|---:|---:|---:|---:|---:|---:|
| $2k | 31 | 21,43 pb | 4,63 pb | +15,15 pb | 6,5 % |
| $25k | 30 | 89,96 pb | 37,46 pb | +43,55 pb | 23,3 % |
| $100k | 21 | 171,32 pb | 113,25 pb | +67,24 pb | 19,0 % |

The book is **worse than the model in the median** and in the vast majority of events.
The difference grows with size: +15 bp at $2k, +44 bp at $25k and +67 bp at $100k. The 4
bp floor is closer to the model than the book; It is not a universal cost.

### By side

| Lado | n | Spread mediano | Profundidad 10 pb | Round-trip $2k | Neto $2k positivo | Round-trip $25k | Neto $25k positivo |
|---|---:|---:|---:|---:|---:|---:|---:|
| Alto | 3 | 3,52 pb | 6.276 | 11,01 pb | 3/3 | 49,59 pb | 0/3 |
| Bajo | 40 | 7,41 pb | 1.802 | 19,64 pb | 21/40 | 89,60 pb | 11/39 |

The high side is deeper and cheaper at $2k, but there are 3 events and at $25k all 3 are
negative. The low side, which is 40/43 of the sample, has a median depth of $1,802 at 10
bps and a round-trip of 19.64 bps at $2k. The asymmetry is not enough to declare the
high side executable: the sample size is 3 and there is no OOS.

### Extremos

- INJ 2023-11-30 12:00:** spread 227,04 pb, round-trip 237,34 pb, neto −449,68
bp at $2k; its `gross_bp` is already negative, so the net is not just cost. It is the
maximum of spread and of `mid` vs `open` (103.87 bp). Wide, uncrossed book; `open` is
not a quote.
- ATOM 2025-10-11 00:00:** snapshot matching the target (0 ms old)
and 12 ms of `after_target` in spot (2 ms in perp); spread 17.05 bp, round-trip 100.91
bp, net −95.52 bp at $2k. It is accepted as near-target; the event is expensive, not a
false positive.
- SOL 2025-01-19 22:00:** spread 1,17 pb, round-trip 1,56 pb, neto +149,85 pb a
$2k. It is the cheap and liquid extreme; does not represent the median.
- TRX 2026:** after correcting contracts, the four events have round-trip
26.93, 28.46, 14.95 and 11.51 bp at $2k; none remains incomplete by units.

## Interpretation

1. 1. **The book confirms that the cost is higher than the model.** At $2k per
median round-trip (18.42 bp) quadruples the model (4.63 bp in the common sample). At
$25k and $100k the gap is 44 and 67 bp. The model is not a conservative limit.
2. 2. **$2k is not free, but it has a subset.** 24/43 events left
positive at $2k; the net median is +6.68 bp. It is a fragile result: p25 −33.07 bp,
21/43 without $2k depth at 10 bp and 34/43 without $2k at 5 bp. It does not authorize
treating the 43 as executable.
3. 3. **$25k and $100k do not hold up.** At $25k only 11/42 positive and 41/43 without
depth at 10 bp; at $100k 4/30 positive and 30/43 with full round-trip. Project size
($2k) is the only regime where the question remains open, and yet with spread and tail.
4. 4. **The high side is not a robust exception.** Your 3 events are positive to
$2k, but negative at $25k and $100k; n=3 does not allow generalization.
5. 5. **Impossibility is not demonstrated.** The probe measures historical book, not fills:
There is no queue, latency, partials, *borrow* or funding. What it eliminates is the
assertion that the 4 bp floor is a realistic cost or that the volume model is
sufficient.

## Limits

- 400 levels per side.** Depth beyond level 400 is not observed;
the book-walk may be incomplete and is a lower bound.
- Snapshots every 60 s or 900 s.** In 2026 the snapshot can be up to 15 min;
It has been replayed with updates, but the initial book is old. There is no guarantee of
capturing an exact book in fast markets.
- Entry only.** The cost is measured in the timestamp of the event; it is not simulated
exit. The round-trip proxy uses both sides of the same book, not a future book.
- No probability of fill.** It is assumed that a market order crosses the
levels; there is no queue, priority, latency or partial fills. The visible book is not
all the liquidity.
- A single venue.** It is not compared to other exchanges nor is the risk of
leg between venues.
- Historical units.** The `ctVal` and the tick are the current ones; there may be
changed. The correction of contracts is necessary, but it does not guarantee that the
historical value is identical.
- Without funding or borrowing.** The net uses 30 bp of fees and the gross basis; no
It includes funding of the perp, *borrow* of the spot, or cost of capital.
- Ex post selection.** The 43 events are already identified queues; is not a
shows OOS nor the walk-forward universe.
- T+3 and public API.** There is no API key; files may take time to
be published and the provider may change the format.

## Playback

```bash
./.tools/uv run python tools/basis_execution_book_probe.py \
  --json docs/evidence/basis-execution-book-2026-11-29.json
```

Downloads ~9.3 GB in streaming, takes 10–15 min and does not write to the lake. The
canonical evidence is
[`basis-execution-book-2026-11-29.json`](../evidence/basis-execution-book-2026-11-29.json).
Includes the 43 events, the detail per leg, depth, walks, round-trip, comparison with
the model, quality, `entry_total_complete_bp` (36/43 at $100k) and `contract_values` of
the 15 symbols.

Probe tests:

```bash
./.tools/uv run pytest tests/unit/test_basis_execution_book_probe.py -q
```

`code_sha256` covers `basis_execution_book_probe.py`, `basis_execution_data.py` and
`probe_common.py`; `source_sha256` covers queue evidence, execution evidence and
instrument snapshots. The hashes are recomputed from the root of the repository.

## What it doesn't do

It does not evaluate carry, funding or *borrow*; It does not download data to the lake,
it does not cache, it does not write to `data/lake` and it does not generate orders. It
does not measure fill probability nor simulate the output. It is a probe of the
historical microstructure of a venue, not a test of real execution. The forward
experiment that would measure fills, tail, latency and leg risk is designed in
[`preregistration-forward-execution.md`](../preregistration-forward-execution.md).

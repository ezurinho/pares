# Basis on tails and large dislocations — separate evaluation

**Date:** 2026-11-29. **Mode:** paper, `live_enabled=false`. **Status:** read-only
exploratory diagnostics; **not** it is a strategy, a pre-registration or a confirmatory
cohort. **The line is closed as an operable hypothesis**; The study remains as negative
evidence. It does not mix with the carry or the walk-forward of pairs.

**Rules status.** None are pre-registered. The daily queue (2.5σ · 10 d) is a
conventional definition, not pre-registered. The hourly dislocation **50 bp · 8 h** is
an **exploratory and post-hoc** choice: it comes out of a sensitivity grid and the
evidence recalculates that it is the lowest threshold with a positive mean on that
horizon (`hourly_selection.smallest_positive_threshold_bp`). Your positive average **is
not confirmation**. The variant of **exit by band (±10 bp) or 24-h cap** is also
exploratory and post-hoc; its positive median in the holdout is reported as a finding,
not as confirmation. None of these cells are pre-registered.

## Question and verdict

The previous evaluation ruled out the **unconditional** rule of always being on basis,
but left open the question of whether a conditional rule on large queues or dislocations
can pay the **34 bp** round trip. The answer with current data is:

- Daily queues:** **no**. The average convergence is too small compared to
34 bp, even with thresholds of 2–3 robust deviations and horizons of 5–20 days.
- Time dislocations with fixed horizon:** **there is no robust evidence of
that cover 34 bp**. The 50 bp/8 h cell was chosen after seeing the grid, it depends on
few events and outliers; the median holdout is negative and the implementable side
without *borrow* has five events in almost four years.
- Output by band or hour limit:** the 50 bp/±10 bp/24 h variant **does allow
positive aggregate median** in the holdout (+8.17 bp) and with stressed cost (+4.17 bp),
but it is not confirmation: the paired contrast by entry has a median of 0.0 bp (average
+7.21 bp, 17/35 positive), the low side (33 of 35 events, requires *borrow*) remains at
0.0 bp, the high side has 3 events (the fixed 50/8 has the same 3 with median +37.32 bp,
better than +23.31 bp of the band), the hit rate is 51.4% and the result disappears with
entries of 35–40 bp. **Not pre-registered**: the line is closed as an operable
hypothesis. The median holdout leaves only +8.17 bp of cushion over 34 bp (breakeven
cost 42.17 bp); an additional slippage of 8.17 bp round trip takes it to zero. The 75 bp
cells have higher medians, but 1 event on the high side and almost all the result is on
the low side with *borrow*.

None of these rules are added to the carry. Basis remains a risk metric, not an accepted
PnL source; the tail line is closed as an operable hypothesis.

The execution review of the 50–300 bp is documented separately in
[basis-execution-2026-11-29.md](basis-execution-2026-11-29.md).

## Why is it not carry

The probe evaluates **basis convergence only**: it does not use funding, it does not
model *borrow* and it does not touch `src/pares/carry.py`, its pre-register or its
collector. The 34 bp are four taker fills (30 bp) plus the slippage floor (4 bp); They
do not include funding, borrowing or size impact. It is a test of the basis execution
hurdle, not the carry.

## Data and quality

- 23 OKX symbols with spot and perp; 727,530 hour bars aligned and 30,317
daily observations (00:00 UTC).
- Project quality gate over the 46 price series: **46/46 pass**;
minimum coverage 99.994%, maximum gap 1 bar and 0% flat bars.
- The extreme daily basis observed is −312.2 bp (TRX, 2026-10-31). The events
larger ones were revised as clockwise dislocations; The historical book was measured
separately in OKX, but there is no fills/queue model to confirm that they are executable
to the slippage floor. The local volume/ADV is used only as a proxy in the [execution
studio](basis-execution-2026-11-29.md) and the book in the [order studio
book](basis-execution-book-2026-11-29.md).
- Full window: 2023-01-01 to 2026-11-29. Retrospective holdout:
2025-01-01 to 2026-11-29. It is neither a prospective OOS nor a pre-registration.

**Snapshot and reproduction.** The canonical queuing evidence was generated on a lake
with 727,530 aligned bars and 30,317 daily queues. The local lake grew to 727,852 bars
and 30,340 rows. It was reprocessed with that lake: the **67 `hourly_both` events and
the 43 filtered ones are the same**, without additions or deletions and with identical
fields; liquidity and the execution model do not change either. The canonical evidence
is preserved; the new run is in
[`basis-tails-2026-11-29-current.json`](../evidence/basis-tails-2026-11-29-current.json)
and the comparison in
[`basis-execution-2026-11-29-current-comparison.json`](../evidence/basis-execution-2026-11-29-current-comparison.json).
The primary tables do not change; the sensitivity grids and minimum coverage are changed
slightly by the 322 new bars (n ±1–3), and are reported in the new run. The affected
cells are 8 daily, 10 hourly and 2 band, listed with their deltas in
`tail.changed_sensitivity_deltas` of the report:

| Grid | Affected cells | Largest absolute net median delta |
|---|---:|---:|
| Daily | 8 | 0.10 bp |
| Schedule | 10 | 0.19 bp |
| Band | 2 | 0.05 bp |

The `source_sha256` identifies each snapshot; the published tables are still the
canonical snapshot and the current run is a reproduction, not a new source of truth.

## Executability

The execution review has its own studio:
[basis-execution-2026-11-29.md](basis-execution-2026-11-29.md). Measure both legs, ADV
per leg, tick and slippage at $2k/$25k/$100k. The lake does not have L2, quotes or
prints; A separate probe measures OKX's public historical order book and confirms that
the cost is higher than the model
([basis-execution-book-2026-11-29.md](basis-execution-book-2026-11-29.md)). Their
medians do not mix with those of the queuing rules.

## Rules evaluated

The three families report with their complete grid; The probe does not freeze any as a
confirmatory specification.

1. 1. **Daily queue (exploratory, conventional).** Median and MAD of the 90 days
**previous** (minimum 30), at the daily close of 00:00 UTC. Signal if `|z| >= 2,5`; You
enter at the close of the next day and exit 10 days later. Direction towards the median:
high basis → short basis; low basis → long basis. The 2.5σ · 10 d cell is conventional
and is not pre-registered; the 2.0/2.5/3.0σ × 5/10/20 days grid is reported complete.
2. 2. **Time displacement with fixed output (exploratory, post-hoc).** Signal yes
`|basis| >= 50 pb` at closing time; You enter **open the following hour** and leave 8
hours later. The direction is also towards zero.
3. 3. **Time dislocation with exit by band or stop (exploratory,
post-hoc).** Same signal and input. It is released in the **open after the first closing
with `|basis| <= 10 pb`**, or in the 24-hour open if the band is not played. Band and
stop are conventional, not pre-registered; the 5/10/20 bp × 8/24/48 h grid and the
35/40/50/75 bp entry thresholds are reported complete.

In all three rules there is one position per symbol at a time, with no overlaps. Since
the block is recalculated on each run per side, the high and low n do not add up to the
n of both sides. Both sides, high and low, are reported. The low side requires short
spot/long perp and therefore *borrow*; the high side is long spot/short perp. None
include funding.

## Election status 50 bp · 8 h

The time cell was **not** frozen before looking at the results and has no
pre-registration. The probe reports 4 thresholds × 3 horizons × 3 sides (36 cells) and
the net mean increases monotonically with the threshold:

| Threshold | 4h | 8am | 24 hours |
|---:|---:|---:|---:|
| 35 bp | −22.27 (n=437) | −21.75 (n=378) | −22.14 (n=300) |
| 40 bp | −13.45 (n=198) | −10.09 (n=171) | −10.68 (n=141) |
| **50 bp** | +4.57 (n=78) | **+15.57 (n=67)** | +18.92 (n=50) |
| 75 bp | +34.54 (n=35) | +58.39 (n=28) | +78.91 (n=21) |

Average net in bp (n), base cost 34 bp, both sides. The medians are negative in all 35
and 40 bp cells; at 50 bp they go to +1.39 bp with 8 h and +6.64 bp with 24 h, but
remain at −3.37 bp with 4 h.

Two readings are supported by this table and the probe cannot separate them:

- Plausible hypothesis:** large dislocations converge more than
They are difficult to operate, and the monotonous gradient suggests this.
- Selection:** the reported cell is the one with the lowest threshold with a positive mean in
a grid with 36 cells; The gradient can also come from a few extreme events and from
having chosen the cut after seeing the result.

What the table does **not** support is confirmation. The 50 bp/8 h cell has a mean
+15.57 bp, but median +1.39 bp and 53.7% positive events: the bilateral sign test gives
p ≈ 0.63, indistinguishable from a coin. In the 2025–2026 holdout the median is −13.14
bp with 40.9% positive. At 75 bp/8 h the sign test is nominally significant (23/28, p ≈
0.001), but there are 28 events chosen after seeing the grid and the high side—the only
one without *borrow*— has 2 events in the sample and 1 in the holdout (compared to 5 and
3 at 50 bp/8 h). To treat any of these cells as a hypothesis would have required a new
pre-registration, with the frozen cell and prospective data; It was not done and the
final revision closes the line.

## Results

### Daily queues

| Rule 2.5σ · 10 d | n | Average gross | Net 34 bp average | Median net | Positives |
|---|---:|---:|---:|---:|---:|
| Both sides | 801 | +1.45 bp | **−32.55 bp** | −33.34 bp | 0.2% |
| High side | 447 | +1.60 bp | −32.40 bp | −32.73 bp | 0.0% |
| Low side | 461 | +0.98 bp | −33.02 bp | −33.99 bp | 0.4% |

Holdout 2025–2026, both sides: 417 events, gross +2.26 bp, net **−31.74 bp** and median
−33.26 bp. Full sensitivity (2.0–3.0σ; 5–20 days) leaves the mean net between −33.2 and
−31.7 bp. **No variant comes close to the hurdle.**

### Time Dislocations

The following numbers describe the cell **post-hoc** 50 bp · 8 h. They are not a
confirmatory result: the cell was chosen by its mean within the grid and that selection
is documented above and in `hourly_selection` of the evidence.

| Rule 50 bp · 8 h (post-hoc) | n | Average gross | Net 34 bp average | Median net | Positives |
|---|---:|---:|---:|---:|---:|
| Both sides | 67 | +49.57 bp | **+15.57 bp** | +1.39 bp | 53.7% |
| High side | 5 | +76.64 bp | +42.64 bp | +37.32 bp | 100% |
| Low side | 64 | +48.86 bp | +14.86 bp | +0.23 bp | 51.6% |

The aggregate result is misleading:

- The **5 best** events add up to **1,230.8 bp**, more than the total of
**1,043.2 bp**; the rest adds up to −187.6 bp. It is a tail result, not a repeatable
rule.
- The bilateral sign test on 36/67 positives gives p ≈ 0.63: the proportion
of winners is indistinguishable from a coin. The positive mean comes from the size of a
few events, not the frequency.
- In the 2025–2026 holdout, both sides: 44 events, average +12.38 bp but
**median −13.14 bp**, only **40.9%** positive; The 5 best add up to 1,039.5 bp compared
to a total of 544.5 bp (the rest −495.0 bp).
- With the stress cost of 38 bp, the median net of the 50 bp/8 h rule is
**−2.61 bp** and only 47.8% of the events remain positive.
- The sign changes in 50 bp/8 h: 35 bp/8 h gives −21.75 bp on average and 40 bp/8 h gives
−10.09 bp, while 50 bp/8 h gives +15.57 bp. The monotonicity with the threshold is the
part that keeps the question open, and is also what produces the cell selection.
- The high side, which does not require *borrow*, has **5 events in almost four years**.
The low side, with 64 events, would require short spot/*borrow*, not modeling.

### Output by band or hour limit

The 50bp rule with a fixed exit at 8h is not the only way to close the dislocation. This
variant waits for the basis to return to a band of ±10 bp and exits in the following
open; If it doesn't return within 24 hours, it goes to the top. Band and cap are an
exploratory choice, not a pre-registration, and the grid is reported complete.

| 50 bp · band 10 bp · 24 h cap | n | Average gross | Net 34 bp average | Median net | Positives |
|---|---:|---:|---:|---:|---:|
| Complete sample | 57 | +59.79 bp | +25.79 bp | **+15.24 bp** | 65.0% |
| Holdout 2025–2026 | 35 | +62.68 bp | +28.68 bp | **+8.17 bp** | 51.4% |

The holdout was already used for the fixed exit rule and is reused here; It is not a
clean OOS. The aggregate median holdout remains at +8.17 bps after 34 bps, but the
breakdown by side shows that the result is on the high side:

| Side | n full | Medium full net | n holdout | Median net holdout | Positive holdout |
|---|---:|---:|---:|---:|---:|
| High (without *borrow*) | 5 | +23.31 bp | 3 | +23.31 bp | 100% |
| Low (with *borrow*) | 53 | +11.78 bp | 33 | −0.00 bp | 48.5% |

The high side has only 3 events in the holdout; The low side, which is 94% of the events
and requires short spot/*borrow*, remains at median 0.0 bp and 48.5% positive. The
typical improvement is not demonstrated on the implementable side without *borrow*, and
the positive addition is not an operable signal.

The median length of stay is 6 hours (7 hours in the holdout); 7 of 57 events reach the
24-hour limit (7 of 35 in the holdout).

**The paired contrast does not show typical improvement.** With the same inputs of the
band, the fixed output at 24 h leaves mean +0.50 bp and the band +8.17 bp, but the
paired difference (the cost cancels) has mean 0.0 bp (mean +7.21 bp; 17/35 positive, 7
ties; p ≈ 1.0 with ties as non-positive). With the inputs from the fixed output, the
band leaves +4.08 bp compared to −2.05 bp, but the paired difference once again has a
median of 0.0 bp (mean +7.24 bp; 15/32 positive, 6 ties; p ≈ 0.86). The 5 best deltas
add up to 190.2 bps of 252.5 bps (75.3%), so the positive mean is also tailed. The
aggregate median rises, but there is no improvement in the typical trade: the positive
average comes from the tail and from the band releasing the block earlier and allowing
different entries.

But the average is not robust. In the full sample, the top 5 total 1,177.2 bp of 1,470.3
bp (80.1%); In the holdout, the top 5 add up to 1,139.7 bp compared to a total of
1,003.9 bp, so the rest add up to −135.9 bp. The best event contributes 681.5 bp and the
worst loses 79.7 bp. The success rate is 18/35 (51.4%; bilateral sign test p ≈ 1.0),
indistinguishable from a coin.

With the stress cost of 38 bp, the mean/median net is +21.79/+11.24 bp in the full
sample and **+24.68/+4.17 bp in the holdout**; the positives remain at 65.0% and 51.4%.
The median withstands the stress, the average continues to depend on the tail: in the
stressed holdout the top 5 add up to 1,119.7 bp out of a total of 863.9 bp.

**Band and cap sensitivity.** Median net holdout, both sides, in pb:

| Band | 8am | 24 hours | 48 hours |
|---:|---:|---:|---:|
| 5 bp | −13,14 | +0.50 | −0.95 |
| 10 bp | −13,14 | **+8.17** | +4.08 |
| 20 bp | −3.98 | −2.27 | +0.11 |

Only four of the nine cells remain positive and the reported cell (10 bp, 24 h) is the
best in the holdout: that is selection, not confirmation. With the entry threshold fixed
at 50 bp, varying it confirms the dependency:

| Entry | n full | Full median | n holdout | Median holdout | Positive holdout |
|---:|---:|---:|---:|---:|---:|
| 35 bp | 366 | −25.45 bp | 309 | −27.34 bp | 7.4% |
| 40 bp | 156 | −22.00 bp | 120 | −24.35 bp | 16.7% |
| **50 bp** | 57 | **+15.24 bp** | 35 | **+8.17 bp** | 51.4% |
| 75 bp | 23 | +53.12 bp | 13 | +52.79 bp | 92.3% |

The variant does not rescue the 35–40 bp entries. At 75 bp the median is stronger
(+52.79 bp) and 92.3% of the 13 holdout events are positive (p ≈ 0.003), but it is still
an extreme cell chosen after viewing the grid; the breakdown by reported cell side is
above.

**It is not the only one nor the strongest.** The 75 bp cells have a higher aggregate
median in the holdout: 75 bp/8 h leaves +46.77 bp (n=17, 82.4% positive, p ≈ 0.013), 75
bp/24 h +51.13 bp (n=13, 92.3%, p ≈ 0.003) and the band 10/75/24 +52.79 bp (n=13, 92.3%,
p ≈ 0.003). But the 75 bp cells—fixed and band—have only 1 high-side event in the
holdout; the fixed ones add 16/12 of the low side and the band 75/10/24, 12. That side
requires *borrow*; the 10/50/24 band retains 3 events on the high side. None are
confirmation: all are post-hoc, with few events and no *borrow* model. Band 50 is not
the only one nor the strongest: the fixed 50/8 has the same 3 high events with median
+37.32 bp, better than +23.31 bp of the band; Compared to the 75 bp cells, the band
retains 3 highs, but that does not make it a candidate. None of these cells are
pre-registered: post-hoc selection and lack of fills/queue model close the line; the
historical book was measured separately.

## Critical review: why the line is closed

The evaluation provides a useful negative result, not a candidate. The unconditional
analysis already showed that the average amplitude of the basis (~5.3 bp) is six times
smaller than the cost of 34 bp; The daily queues confirmed this (average net −32.55 bp
and no variant near the hurdle). The hourly part does not find a robust rule either: the
fixed cell 50 bp/8 h has a median of +1.39 bp and holdout −13.14 bp, and the band exit
leaves +8.17 bp of aggregate median in the holdout, but not an improvement on the
typical trade. The marginal value is the negative: it closes the hypothesis register, it
does not open a candidate.

**Selection.** The 50 bp threshold was chosen after viewing a 36-cell grid; the 10/24
band cell, conventional but not pre-registered, turns out to be the best of the 9
band/cap cells at 50 bp in the holdout; the 75 bp cells were looked at next. The holdout
had already been used for the fixed rule and is reused here. Without pre-registration or
search correction, an isolated positive is exactly what selection produces.

**Execution.** The base cost is a floor: 30 bp of fees and 4 bp of slippage (1 bp per
fill × 4 fills). The median holdout leaves +8.17 bp, so the break-even cost is 42.17 bp;
about 2 bp more slippage per fill takes it to zero. With 38 bp of stress, only +4.17 bp
remains. The execution review ([separate study](basis-execution-2026-11-29.md)) shows
that the floor is not a universal cost: the spot is the thin leg and the tick exceeds
the floor in part of the events. The low side, which is 33/35 on the band and 40/43 in
this sample, is already at 0.0 bp on the band; the high side has 3 events.

| Cell (high side) | n high | Medium high | High balance |
|---|---:|---:|---:|
| fixed 50/8 | 3 | +37.32 bp | 71.32 bp |
| band 10/50/24 | 3 | +23.31 bp | 57.31 bp |
| fixed 75/8 | 1 | +46.77 bp | 80.77 bp |

Without *borrow*, the fixed 50/8 is the best reference, not the 50 band: with the same 3
events, its high median is +37.32 bp versus +23.31 bp. But 3 post-hoc events do not
support a pre-registration. Band 50 does not improve the side without *borrow*; its
+8.17 bp aggregate mixes 3 highs and 33 lows with *borrow* and different entries. With
*borrow* and execution modeled, the baseline is 75/8 per sample size (17 events, 1
high/16 low, equilibrium 80.77 bp); 75/24 and band 75 have slightly more than the median
(13 events, balance 85.13/86.79 bp) but less sample. The closure is current, not
permanent; There is no candidate now and no cells are pre-registered. The negative
conclusion holds; the band's positive no.

**Simpler alternative.** The defensible alternative is not to look for a rule: stick
with the unconditional analysis and the basis as a risk metric. If you want to reopen
the question, the minimum is a single frozen cell, an execution model (book/ADV/borrow),
and a prospective sample; not another grid or another reused holdout. The probe is kept
as an archived diagnosis; It is not expanded or used as a search engine.

This study is the canonical source of the decision. The decision is to **adjust
downwards**: keep the study as negative evidence and close the line as an operable
hypothesis; do not pre-register the band or the 75 bp cells.

## Reading

1. 1. **Daily queues do not cover 34 bp.** The average convergence signal is
few bp; the cost is six times higher. Increasing the threshold or horizon does not
change the sign.
2. 2. **The fixed output at 8 hours does not cover the typical trade; band output improves
the median added, but does not confirm an edge.** The 50 bp/8 h cell has median +1.39 bp
and holdout −13.14 bp. The 50 bp/±10 bp/24 h variant raises the median to +15.24 bp
(holdout +8.17 bp) and keeps it positive with 38 bp (+4.17 bp), but the paired contrast
per entry has a median of 0.0 bp, the low side (33 of 35 events) remains at 0.0 bp, the
high side has 3 events, 51.4% correct, the mean depends of five events, the result
disappears with entries of 35–40 bp and only four of nine band/top cells remain
positive. No pre-registration: post-hoc selection and lack of fills/queue model close
the line; the historical book was measured separately.
3. 3. **The result is not implementable as is.** The queuing probe does not
used ADV; the execution patch adds a volume and tick proxy, but there is no fills/queue
model or *borrow*. The historical book was measured separately in the [order
book](basis-execution-book-2026-11-29.md) study; The 4 bp floor is not a universal cost
and both legs must be executed simultaneously.

4. 4. **Edge is not declared nor a line is opened.** The band variant is not
pre-registration: 75 bp cells have a higher median in the holdout, but almost all of
their results are on the low side with *borrow*, and none have a fills/queue model. The
line is closed as an operable hypothesis; It is not added to carry or walk-forward.

## Decision

- No** a queue basis rule is incorporated into the carry.
- No** dislocation cells are pre-registered: the 50/±10/24 band and the
75 bp cells are ruled out as candidates. Post-hoc selection, reused holdout, and lack of
fills/queue model do not support pre-registration; the historical book was measured
separately.
- The execution review does not demonstrate executability**: the detail is in
[running studio](basis-execution-2026-11-29.md); The historical book measures spread and
depth, but not fills/tail, so the 4 bp floor remains as a limit for a small and liquid
trade, not as a confirmed cost.
- Carry pre-registration is not modified nor is its cohort activated.
- The basis is preserved as a risk metric and as a separate diagnosis.
- The queue line is closed** as an operable hypothesis; the study is
preserved as negative evidence. The closure is current, not permanent. If reopened, the
first cell to review is 75/8 (17 events, balance 80.77 bp), with run data
(book/ADV/borrow) and a prospective sample; This grid is not pre-registered now and is
not reused.

## Playback

```bash
./.tools/uv run python tools/basis_tail_probe.py \
  --json docs/evidence/basis-tails-2026-11-29.json
```

For playback with the current lake:

```bash
./.tools/uv run python tools/basis_tail_probe.py \
  --json docs/evidence/basis-tails-2026-11-29-current.json
```

The probe is read-only: it does not download data, it does not write to the lake and it
does not send orders. The canonical evidence is
[`docs/evidence/basis-tails-2026-11-29.json`](../evidence/basis-tails-2026-11-29.json);
includes rules, quality, results by family and side, sensitivity and events. The
per-band variant lives in `primary.hourly_band`, `band_sensitivity` (band × cap),
`band_threshold_sensitivity` (entry threshold) and `band_exit` fixes the reported cell
and its permanence, `band_selection` documents that the chosen cell is the best holdout
median and `primary.hourly_band.confirmatory = false` prevents reading it as
confirmation. The JSON marks the fixed time cell with `design.hourly =
"exploratory_post_hoc"`, `primary.hourly.confirmatory = false` and `probe_sha256` ties
the evidence to the version of the probe that generated it.

The execution review has its own command and evidence in [the execution
studio](basis-execution-2026-11-29.md).

The tail evidence `source_sha256` fixes the snapshot at 727,530 bars. The run with the
current lake (727,852) reproduced the same 67 `hourly_both` events and the same 43
filtered ones, without highs or lows; only the sensitivity grids and minimum coverage (n
±1–3 and net median deltas of up to 0.19 bp) change. For the published issues, the
frozen snapshot is preserved; the current run is at
[`basis-tails-2026-11-29-current.json`](../evidence/basis-tails-2026-11-29-current.json).

# Basis and funding carry — evaluation and decision

**Date:** 2026-11-29. **Mode:** paper, `live_enabled=false`. **Status:** separate line
**pre-registered and not active**; no capital, historical strategy or order path is
opened.

## Pregunta y veredicto

Is it advisable to open basis/funding carry as a separate line, knowing that the funding
coverage is short and that it needs its own pre-registration?

**Yes for a separate line of prospective research; not for a historical backtest nor for
a tradable strategy.** If “open” means allocating capital or promoting a strategy, the
answer is **no** with the current evidence. If it means studying carry with frozen rules
and forward collection, the answer is **yes**, in paper and with pre-registration
[`docs/preregistration-basis-carry.md`](../preregistration-basis-carry.md).

The reason is twofold: the basis alone does not cover the costs, and the funding made
only exists for 89 days of OKX (2 full OOS windows out of 41). That is enough to justify
a prospective observation, not to affirm edge.

## Cobertura de funding

Measurement on `data/lake/okx/perp/*/funding.parquet` at 2026-11-29:

| Hecho | Valor |
|---|---:|
| OKX Series with funding | 23 |
| Ventana | 2026-08-31 04:00 a 2026-11-28 16:00 UTC |
| Days | 89.5 total; 89.3 in the 8-hour series |
| Contratos 8 h | 20 series × 269 pagos = 5.380 |
| Contratos 4 h | 3 series (POL, SEI, TIA) × 538 pagos = 1.614 |
| Series with positive average rate | 17/23 |
| Tasa anualizada mediana | 2,3 % |
| Tasa anualizada media | 1,1 % |
| Rango anualizado | −20,0 % (TRX) a +6,2 % (UNI) |
| Gate BTC, control | 2026-06-02 a 2026-11-28, 179 d, 4,0 % anualizado, 83 % positivo |

In the 41 OOS windows of the design, **2 have full funding, 1 partial and 38 none**; in
the SIs, **0 complete, 2 partial and 39 none**. Gate only covers BTC. There is no OKX
funding before 2026-08-31—nor in January–August 2026—: any previous number would be an
assumption, not historical evidence.

The persistence of the sign is high (0.65–0.84 between consecutive payments; AR(1)
0.29–0.67), but the regime changes: in the last 30 days, 11 of 23 series have a negative
average rate. That allows for a prospective rule, not an extrapolation of the 89 days.

## Basis only: does not cover costs

Daily basis `perp/spot − 1` on OKX, 2023-01-01 to 2026-11-28, 23 symbols:

| Metric | Average per symbol | Pooled (30,317 days) |
|---|---:|---:|
| Media | −3,70 pb | −3,23 pb |
| Mediana | −3,29 pb | −2,63 pb |
| Amplitud media absoluta | 5,66 pb | 5,25 pb |
| Standard deviation | 6.32 bp | 6.77 bp |
| Days with positive basis | 27% | 28.2% |
| Half-life AR(1) mediana | 1,16 d | — |

The round trip taker is **30 bp of fees** (spot 10 bp per side, perp 5 bp per side)
**plus 4 bp of minimum slippage**, 34 bp. The average amplitude of the basis is ~5.3 bps
and its half-life is one day: a convergence trade would have to capture more than six
times the average signal just to tie. **The unconditional rule of always being on basis
does not cover costs.** No queue rules or large dislocations were tested in this
evaluation, so it is not declared that all basis is out of the question. A separate
study tested them later: the daily queues also do not cover 34 bp and the hourly offsets
with fixed output did not give a robust rule. The 50 bp/8 h cell is post-hoc and its
positive mean is not confirmation. An exit per band (±10 bp) or 24 h cap leaves the
aggregate median positive in the holdout and with stressed cost, but the paired contrast
per entry has a median of 0.0 bp, the low side (33 of 35 events) remains at 0.0 bp, the
high side has 3 events (the fixed 50/8 has the same 3 with median +37.32 bp, better than
+23.31 bp of the band), It is 51.4% correct and depends on five events. The median
leaves only +8.17 bps over 34 bps. The execution review does not demonstrate that the 4
bp floor is a real cost: the median spot/perp ratio per event is 14.5% (ratio of medians
10.8%), 18/43 events have a tick >1 bp and the model with ADV per leg gives 4.63 bp at
$2k and 37.36 bp at $25k; 33/43 are left out of an ADV trailing filter with the proxy
and there is no L2. The 75 bp cells have a higher median, but almost all of their
results are on the low side with *borrow*. **Not pre-registered**: the queue line is
closed as an operable hypothesis and the study remains as negative evidence. The
reopening reference is 75/8 (17 events, balance 80.77 bp), conditional on execution
data; is not a current candidate and the closure is not permanent. See [basics on tails
and dislocations](../studies/basis-tails-2026-11-29.md). Basis is retained as a carry
risk metric, not as a primary PnL source.

## Static carry of the 89 days

Descriptive exercise, not strategy: long spot / short perp with the same notional in the
23 series, from the beginning of coverage until 2026-11-28, without selection or
rebalancing. basis PnL = `basis_entrada − basis_salida` (short basis); The positive
funding is collected by the short perp. The common window starts at 08:00 UTC for all
series; The 08:00 funding payment is not counted because the position is opened at that
close.

| Componente | Media | Mediana | Positivos |
|---|---:|---:|---:|
| Basis | −0,028 % | −0,012 % | 6/23 |
| Funding | +0,227 % | +0,559 % | 17/23 |
| Bruto | +0,198 % | +0,586 % | 16/23 |
| Net with 34 bp | **−0.142 %** | **+0.246 %** | 13/23 |
| Net with 38 bp (stress) | −0.182% | +0.206% | 13/23 |

The negative tail is in TRX (−5.41% gross), ATOM (−1.51%), POL (−1.39%) and TIA
(−0.26%); the positives range from BCH (+0.41%) to UNI (+1.45%). The net mean is
negative and the median is barely positive: **there is no evidence of a net edge**. The
89 days are a regimen, not an OOS sample.

## Lectura

1. 1. **Funding is the only economic candidate.** The basis is too small
versus cost; The carry lives off the funding rate and its persistence.
2. 2. **Cover prevents a historical backtest.** With 2/41 complete windows,
any funding Sharpe prior to 2026-08-31 would be invented. The conservative walk-forward
model does not serve to affirm a carry edge: it measures the cost of not having data.
3. 3. **The recent result does not justify capital.** Negative average net (−0.14%)
and median of +0.25% in 89 days do not compensate for the risk of basis, negative
funding and concentration.
4. 4. **It does justify a separate line of observation.** It is a different economy
of the pairs (basis, funding, two legs spot/perp), with risks and own data; mixing it
with pair selection would contaminate both. Pre-registration limits the search: the
cohort prospectively validates a post-hoc rule, it is not a blind confirmation.

## Decision

- A historical funding backtest is not opened nor is the model used
conservative as if it were realized.
- No** an unconditional basis strategy is opened: it does not pass the hurdle of
costs. The daily queues don't pass it either. In hourly dislocations, the fixed output
only shows a positive mean in a post-hoc cell (50 bp/8 h); the exit by band leaves a
positive aggregate median in the holdout, but the paired contrast by entry does not show
typical improvement, it is based on 3 events on the high side, the low side remains at
0.0 bp and the average depends on outliers; without confirmation. The separate study
documents the detail and closes the line: no dislocation cell is pre-registered; 75/8
remains only as a reference for reopening conditional on execution data.
- Yes** a separate line is left **pre-registered, prospective, paper and without
capital** (the carry one; the tail one closes). Not active: the first valid observation
begins when the collector exists and the activation is recorded with the
pre-registration hash; The 89 days remain as a diagnosis and do not count as OOS.
- The line is closed if it does not meet the pre-registration criteria; it doesn't even tune
is mixed with the walk-forward of pairs.

## What is not done

- Synthetic funding is not used nor a gap is filled with the conservative rate
to present it as done.
- The funding threshold is derived from the cost hurdle, not from a search on
the 89 days. The basis stop is a fixed risk control, not a cost parameter. The observed
section is not used to choose the variant.
- A second strategy is not added to the peer walk-forward or shared
capital, kill or ledger with it.
- The basis table uses the 23 symbols that survive in the current lake, not a
point-in-time universe; the negative sign does not change, but the level is not
representative of the entire period.
- The result is not promoted to operational paper or production: `live_enabled=false`.

## Measurement playback

The numbers come from the Parquet lake, without new downloads:

- Prices: `data/lake/okx/{spot,perp}/<symbol>/1h.parquet`, closings aligned by
`open_ts`; basis in pb = `(perp/spot − 1) × 10.000`, daily sample at 00:00 UTC.
- Funding: `data/lake/okx/perp/<symbol>/funding.parquet`, `rate` for payment and
`funding_ts`; annualization uses the observed interval (8 h or 4 h), not a fixed
assumption.
- Carry: `[2026-08-31 08:00, 2026-11-28 16:00)` UTC window, with the last mark
at 15:00; cost 30 bp of fees + 4 bp of minimum slippage; stress 38 bp. Does not include
borrowing (long spot) or capital financing.

The operational detail and frozen rules are in the pre-registration. This document
decides **if** the line is opened; the paper collector lives in `src/pares/carry.py` and
does not activate the cohort on its own.

```bash
./.tools/uv run python tools/basis_carry_probe.py \
  --json docs/evidence/basis-carry-2026-11-29.json
```

The probe is read-only: it does not download data, it does not write to the lake and it
does not send orders. The JSON is the canonical evidence (`run_id`, inputs, config and
pre-registration hashes): [evidencia](../evidence/basis-carry-2026-11-29.json). The
tables in this document are a summary.

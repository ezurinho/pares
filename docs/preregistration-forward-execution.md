# Pre-registration — Forward execution experiment with OKX public channel `books`

**ID:** `forward-execution-okx-books-2026-11-29` **Status:** `preregistered`; **not
activated**. There is no capture, data, orders or license purchased. **Date:**
2026-11-29. **Mode:** paper, `live_enabled=false`. **Relationship:** Separate peer
walk-forward and carry line. It does not share capital, kill, ledger or
pre-registration. It is a measurement of execution, not a strategy. **Origin:**
recommendation 3 of [`okx-l2-source-2026-11-29.md`](studies/okx-l2-source-2026-11-29.md)
and limits of
[`basis-execution-book-2026-11-29.md`](studies/basis-execution-book-2026-11-29.md).
**Nature:** prospective and **non-blind**. The historical result is known; This document
freezes what is measured, how it is decided and what is not going to be looked for. It
does not rewrite the historical result: it decides whether the closed line is reopened
for a driver.

## 1. The question and the result that would change the conclusion

The current conclusion is negative: 50–300 bp dislocations **are not proven executable**
at $2k. The historical book gives a median round-trip proxy of **18.42 bp** and a median
net of **+6.68 bp**, with only **24/43** positive events and a p25 of **−33.07 bp**; At
$25k there are 11/42 positives and at $100k, 4/30. The line was closed as an operable
hypothesis and 75/8 remained as a reopening reference conditional on execution data.

This experiment produces that execution data. Does not send orders: measures **public
ledger**, **public prints** and **feed latency**, and simulates counterfactual fills
with a declared queue model. The primary question is not whether the strategy wins, but
whether the forward execution cost is **materially lower** than the historical proxy to
reopen the line.

> **Conclusion change rule.**
>
> **Reopen for a pilot (maker route, primary).** With the 40 historical events
> long-basis and at least 40 episodes T2 long-basis, policy maker (P1), with
> counterfactual fills, should reduce the median total cost by **≥10 bp** versus
> at **49.64 historical long-basis bp** (30 fees + 19.64 round-trip). Is
> i.e. total cost ≤**39.64 bp** and round-trip ≤**14.64 bp** with maker fees
> 25 bp. Additionally: one-sided 95% lower limit of the reduction **>4 bp**;
> pure execution improvement, median `delta_exec_P1_i = round_trip_hist_i −
> round_trip_P1_pes_i`, ≥**5 bp** with lower bound 95% >**0 bp**; completion
> ≥**95%**, one-leg-only ≤**5%**, leg-loss p95 ≤**5 bp**, adverse markout p95
> ≤**5 pb**, stable latency at 50/150/400 ms, transportable T1/T2 and `net_P1`
> median ≥**+15 bp** with ≥**60%** of the 40 long-basis positive events.
>
> **Reopen taker only (secondary route, if the maker fails).** Reduction of
> round-trip ≥**10 bp** (round-trip ≤**9.64 bp**), with unilateral lower limit
> **97.5%** >4 bp; completion ≥**95%**, one-leg-only ≤**5%**, leg-loss p95
> ≤**5 bp**, median `net_P0` ≥**+15 bp** and ≥**60%** positive; without markout or
> queue, which are from P1. It is a sequential test: the taker route is only evaluated if
> the maker does not comply.
>
> **Confirm the negative and close.** `delta_all_in` median ≤**0 bp** **y**
> `delta_exec_P0` median ≤**0 bp**, or completion <**80 %** in both policies,
> or one-leg-only >**15 %** in both, or leg-loss p95 >**15 bp** in both, or `net_P1`
> and medium `net_P0` ≤**0**.
>
> **No change.** Any other results. The line is still closed, the proxy
> history remains and the question remains open.

The 10 bp threshold is not arbitrary: it is the reduction that takes the total
long-basis cost from 49.64 to 39.64 bp and, **with a constant cost in the objective**,
allows **25/40** historical events to remain positive (62.5%), compared to 21/40 (52.5%)
with the current cost. Of those 10 bps, up to **5 bps** come from the fee taker→maker
change; that's why the taker path (same 30 bp) is tested separately and `delta_exec_P1`
is required as a co-primary: it isolates the pure execution improvement. You cannot
demand more: with the 30 bp of historical fees, even with zero execution cost, only
**28/40** events exceed the floor; With the 25 bp of P1 the ceiling rises to **30/40**
(75%), but the goal of 60% is below both. 70% is the 30 bp sample ceiling, not an
achievable goal. `net_P1`'s +15 bp threshold is a conservative gate; As an illustration,
if the forward cost were constant at the target, the projection would be +18.33 bp. The
projected p25 remains negative (≈−12.9 bp), so the reopening is for a **pilot with risk
control**, not an edge declaration. Section 10.2 is the standard; This block is the
summary.

## 2. Starting point and why forward is needed

The 43 canonical events are in
[`basis-execution-2026-11-29.json`](evidence/basis-execution-2026-11-29.json): 15
symbols, 31 dates, 36 symbol/day pairs, and 72 book files. The book probe measured
43/43, without `stale`, `invalid` or `crossed`, and 9,297.94 MB. The sample is **40
long-basis** (cheap perp: long perp / short spot) and **3 short-basis** (expensive perp:
short perp / long spot).

| Sample | n | Round trip $2k | Net $2k | Positives | p25 net |
|---|---:|---:|---:|---:|---:|
| All | 43 | 18.42bp | +6.68bp | 24/43 | −33.07 bp |
| Long basis | 40 | 19.64bp | +6.39 bp | 21/40 | −37.77 bp |
| Short basis | 3 | 11.01 bp | +19.69 bp | 3/3 | +12.89 bp |

*Short-basis n=3: median and p25 descriptive, not generalizable.*

The long-basis sample is the primary one: 40/43 events and a single inventory address.
The 3 short-basis cannot be generalized and do not decide. The 19.64 bp long-basis
round-trip includes the four fills (spot and perp entry and exit) and the 30 bp fees are
added separately: the median historical total cost is **49.64 bp**.

The limit of the historical book is not the price: it is that **it does not contain
fills, queue, latency or leg risk**. The probe reconstructs the book at the entry
timestamp and walks the levels, but assumes that a market order crosses everything
visible at that instant. It doesn't say whether a maker command on touch would have been
filled, how long it would have waited, or what would have happened to the opposite leg.
That can only be measured forward.

## 3. What it measures and what it doesn't

| Category | Item | How to obtain |
|---|---|---|
| **Measured** | Spread, depth, mids, book-walk, divergence between legs, prints, feed latency | `books`, `bbo-tbt`, `trades`, local timestamps |
| **Measured** | Cost realized for each simulated fill, fees, markout, naked exposure | Calculation on previous data |
| **Inferred** | Fill counterfactual, queue position, fill time | Declared queue model and latency scenarios |
| **Assumed** | Order latency (50/150/400 ms), maker timeout (5 s), VIP0 fees | Frozen, unmeasured parameters |
| **Not measured** | Real fills, real order latency, MBO, hidden liquidity, borrowing, funding, PnL strategy, other venues | Out of reach |

The experiment **does not prove that a real order would have been filled**. A fill is an
inference: given the book and the observed prints, and given a queue model, the order
would have been filled at such a time and at such a price. The conclusion is limited to
that inference. That is why the decision uses the **pessimistic** tail scenario and not
the optimistic one.

## 4. One-page layout

### 4.1 Capture arms

| Arm | Trigger | Windows | n expected | Paper |
|---|---|---|---:|---|
| **T0** | Random time, 1 per symbol/day, stratified by UTC time | 30s | ~2,700 in 180 d | Negative control and calm cost baseline |
| **T1** | Hourly close with `50 ≤ abs(basis) ≤ 300` pb, both books fresh | 5 s before to 30 s after | ~5 in 180 d; ~10 in 365 d | Transportability and timing of the rule |
| **T2** | `50 ≤ abs(basis) ≤ 300` pb crossover with persistence ≥1 s, outside the T1 window, cooldown 60 min per symbol | 30s | 36–180 in 180 d (assumed) | Primary cost, tail and leg sample |
| **T2x** | Crossing of `abs(basis) > 300` pb with persistence ≥1 s, same freshness and cooldown | 30s | is reported separately | Exploratory layer; does not decide |

T2 counts 50–300 bp crossovers; the primary minimum is **40 T2 long-basis episodes**.
Crosses >300 bp go to **T2x**, an exploratory stratum that does not enter the primary
sample. T2 is not the operating rule: it is a broader sample of **liquidity in
dislocation**. T1 validates that time events are not systematically different.
Transportability is evaluated **by policy**: `round_trip_P1` for the maker route and
`round_trip_P0` for the taker, each with its own pooled median T1 vs T2; policies are
not mixed. If T1 is >5 bp more expensive, T1 is used; if >5 bp cheaper, T2 is used; if
it is within ±5 bp, the **more expensive** distribution of the two is used for the
primary gate, and pooled remains as the descriptive sensitivity. The detail by symbol is
descriptive and does not change the choice. With <8 T1 long-basis, the transportability
of the corresponding policy is `unverified` and that route is not reopened.

### 4.2 Policies

| Politics | Entry | Output | Fees | Paper |
|---|---|---|---:|---|
| **P0 taker** | IOC to market on both legs | IOC to market, immediate | 30bp | Forward replica of the historical proxy; control |
| **P1 maker** | Post-only in the touch of both legs, timeout 5 s | Taker IOC on completion or cancellation | 25bp | Candidate for cost reduction |

Both are measured in the **same window and the same book**. The round trip is immediate:
it opens and closes within the window, with no holding period. PnL of the strategy,
funding or borrowing is not measured; The execution cost is measured, which is
subtracted from the historical gross. The exit is a **measurement settlement**, not the
strategy exit rule.

### 4.3 Sizes and directions

- $2k per leg**: primary. It is the size of the project (10% of 20k).
- $25k per leg**: secondary; robustness of size.
- $100k per leg**: exploratory; only depth and book-walk.
- Long basis**: primary (40/43).
- Short basis**: descriptive (3/43); does not decide.

## 5. Source and capture

### 5.1 Endpoint and channels

- Production public WebSocket: **`wss://ws.okx.com/ws/v5/public`**. The port
8443 stopped accepting connections on **2026-10-31**; only 443 remain. No private
endpoint is used and no `login` is sent.
- Continuous `bbo-tbt` for all 30 instruments (15 symbols × spot + swap): 1
cheap tick-by-tick level to detect T2 and calculate basis.
- `books` on demand and in time windows: 400 levels, initial snapshot and
increments every **100 ms**.
- Continuous `trades` for all 30 instruments: public prints with `px`, `sz`,
`side` (taker side) and `ts`. It is the source of truth for the queue and for validating
the workbook.
- Daily `GET /api/v5/public/instruments`: `ctVal`, `tickSz`, `lotSz`, `minSz`.
- `GET /api/v5/public/time` every 30 s: clock offset.

### 5.2 Integrity of the book

`books` sends a full snapshot of 400 levels and then increments every 100 ms. Each
message brings `action` (`snapshot`/`update`), `seqId` and `prevSeqId`. The field
`checksum` was deprecated on **2026-06-23** and always has a value of 0: **not used**.
Integrity is based only on sequence:

| Case | Action |
|---|---|
| `prevSeqId == last_seqId` | Apply the increase |
| `asks: []` and `bids: []` with `seqId == prevSeqId` | Heartbeat; it's not gap |
| `prevSeqId != last_seqId` | Discard the book, re-subscribe and mark `resync` |
| `seqId < prevSeqId` | Sequence reset; re-subscribe and dial `reset` |
| Gap within ±5 s of placement | Episode `invalid`; does not enter the sample |
| Crossed book or without bids/asks | Episode `invalid` |

If `books` is not updated for >2 s but `bbo-tbt` or A still book without prints is
`quiet`, not `stale`.

### 5.3 Limits and subscriptions

- 480** `subscribe`/`unsubscribe`/`login` requests per connection per hour.
- 3** connections per second per IP; exponential backoff.
- The connection is closed if there is no data within 30s; `ping` is sent and waited
`pong` every 20 s.
- T1 windows are subscribed 5 s before closing time; T0 and T2, low
demand. The budget is <300 requests/hour; a token bucket is used and the count is
recorded.
- `books-l2-tbt` and `books50-l2-tbt` are not used: they require VIP4 and are not the
requested channel. `books` is public and sufficient for 400 levels at 100 ms.

### 5.4 Clock and latency

- The host uses NTP/chrony. Every 30 s the offset is measured against
`/api/v5/public/time` with 20 samples; the median and MAD are recorded.
- If `|offset| > 10 ms` or MAD > 5 ms, the capture is paused: the data
latency are not interpretable.
- The latency of the feed is `recv_local − msg.ts − offset`, in ms. It is reported
p50/p90/p99 per channel and instrument. It is a measurement **of the feed**, not of the
order.
- Order latency is a **scenario**, not a measurement: 50, 150 and 400 ms.
The base case is 150 ms; the asymmetry between legs is stressed with 150/300 ms and
300/150 ms. If the decision label changes between 50 and 400 ms, the result is
`latency_sensitive` and is not reopened.

### 5.5 Data, lake and license

- Capture writes only to `data/paper-exec/` (ignored by git, same as
`data/`). **Does not write to `data/lake`**: The collector does not import the lake
writer and has a guard that aborts if the route resolves within `lake_dir`.
- Derived metrics and one JSONL are saved per episode; the continuous feed lives
in a ring buffer in memory. Raw ±2s
- There are no API keys, no private channel, no order endpoints, no `live_enabled`
different from `false`. The collector cannot send orders because it has no order code or
credentials. The T0/T1 schedule is generated with a fixed seed (`schedule_seed`) and
hashed before capture.
- The OKX license is for personal, non-commercial use; API Agreement 9.4
prohibits publishing or redistributing the data. The capture is internal, paper and
without redistribution; raw files are not committed. Before activating, confirm with OKX
that the continuous capture of public data for internal investigation is acceptable. If
the answer is negative, the experiment is not activated.

### 5.6 Minimum registration contract

| Archive | Minimum fields |
|---|---|
| `episodes.jsonl` | `episode_id`, `arm`, `symbol`, `direction`, `policy`, `t_signal`, `feed_lag_ms`, `quality_flags`,
| `fills.jsonl` | `episode_id`, `leg`, `phase`, `ts`, `px`, `qty_native`,
| `manifest.json` | `run_id`, `started_at`, `ended_at`, `endpoint`, `schedule_seed`, `schedule_sha256`,

## 6. Episodes and life cycle

### 6.1 Definitions

- Basis:** `(mid_perp / mid_spot − 1) × 10.000`, with mids of `bbo-tbt`.
- Freshness:** both BBOs with age ≤250 ms and skew between legs ≤250 ms.
- T2:** `50 ≤ |basis| ≤ 300` bp for ≥1,000 continuous ms, with both books
fresh; 60 min cooldown per symbol. The same episode is not repeated.
- T2x:** `|basis| > 300` bp for ≥1,000 continuous ms, with the same freshness
and cooldown; exploratory stratum, does not enter the primary sample.
- T1:** at closing time, `50 ≤ |basis| ≤ 300` pb, with the same criteria
freshness; entry in the first update of `books` after the closure.
- T0:** pre-generated random time, without basis condition; serves as control
negative and baseline.
- Long basis:** cheap perp (`basis < 0`): long perp / short spot.
- Short basis:** expensive perp (`basis > 0`): short perp / long spot.

### 6.2 Cycle

1. 1. **Signal** at `t_signal` (close time or T2 crossing).
2. 2. **Subscription** to `books` and `trades` of both legs; the snapshot is expected.
3. 3. **Decision** in `t_decision`, when the book is complete and fresh. If he
snapshot arrives >2 s after the trigger, the episode is `late_book` and is excluded.
4. 4. **Placement** in `t_decision + L`, with `L` of the stage. The state of the
book at that moment (not the last one received), because the order would arrive at the
exchange at that moment.
5. 5. **Input** according to P0 or P1; Fills, partials and time are recorded.
6. 6. **Immediate exit** upon completion of both entry legs, or upon cancellation by
timeout. The output is IOC to market on both legs.
7. 7. **Unwind** if one leg is left bare: the pending order is canceled and
closes the full leg to the market after 250 ms of grace.
8. 8. **Closing** of the episode: all fills, cost, quality and
the hashes. An episode is `complete` only if input and output fill ≥99% of the notional
target on both legs.

### 6.3 Pre-registered exclusions

Episodes with: sequence gap, crossed book, `stale`, `late_book`, subscription error or
clock offset >10 ms are excluded and reported as such. `would_cross` in P1 is **not** an
exclusion: it is a valid no-fill and counts in the denominator of completion and
one-leg-only. There are no discretionary exclusions or repeating an episode to “make it
better.” An excluded episode is not replaced.

## 7. Simulator

### 7.1 Units and rounding

- Spot:** `sz` in base currency; notional = `sz × px`.
- SWAP:** `sz` in contracts; base = `sz × ctVal`; notional = base × `px`. It is used
the `ctVal` of the instruments snapshot frozen on activation.
- Queue unit:** `Q`, `A0` and `V` are expressed in the **native unit** of the
book: SWAP contracts, spot basis. `Q_native = notional / px / ctVal` in SWAP and
`Q_native = notional / px` in spot. Every notional is rebuilt as `Q_native × ctVal × px`
(SWAP) or `Q_native × px` (spot).
- Size:** `Q_native` is rounded down to `lotSz`, with minimum `minSz`.
The residue is recorded; if it exceeds 1% of the target, the episode is `size_residual`.
- Price:** is rounded to `tickSz`; a post-only order that would cross is rejected.

### 7.2 Reconstruction of the book

One local book is maintained per instrument: snapshot of 400 levels +
`seqId`/`prevSeqId` increments. Quantity changes are applied (0 = remove level) and the
price order is validated. `checksum` is not used. The book is rebuilt from the most
recent snapshot if there is a gap or reset; If the gap occurs in the placement window,
the episode is invalidated. The temporal resolution of the book is 100 ms; that of the
prints is 1 ms. This difference is reported as uncertainty.

### 7.3 P0 — IOC taker

In If it runs out, the fill is partial and the rest is canceled (`IOC`). The outlet does
the same on the opposite side. If one leg is full and the other is not, the full leg is
closed to the market after 250 ms: this is the leg risk of P0. There is no queue model:
P0 is the replica of the historical book-walk with latency and two legs.

### 7.4 P1 — post-only maker

In `t_place`, a post-only order is placed on the best bid (buy) or best ask (sell). If
the price crosses the spread at that moment, it is rejected (`would_cross`): it is a
valid no-fill and counts in completion. If not, the queue in front is calculated:

- `A0` = quantity displayed at that price in the reconstructed book, in the unit
native.
- `Q` = order size in **same native unit** (`Q_native` from 7.1).
- Prints with `px == p` and `side` opposite (an aggressor `sell` hits the bid)
They consume the tail. Prints on the same side do not count. Your `sz` already comes in
the instrument's native unit.
- `V(t)` = cumulative volume executed on `p` from `t_place`, in unit
native.

Three scenarios are reported:

| Scenario | fill rule | Interpretation |
|---|---|---|
| **Pessimistic** | `V(t) ≥ A0 + Q`, or trade-through | No cancellation is assumed ahead; conservative fill scenario |
| **Central** | FIFO with proportional cancellations | approach; diagnosis only |
| **Optimistic** | `V(t) ≥ Q` | We are at the front of the line; optimistic fill scenario |

The **pessimistic** scenario is the one you decide. If the pessimistic does not fill but
the optimistic does, the result is `queue_model_dependent` and it is not reopened by the
maker route. If the optimist does not fill either, the maker route is impossible in that
episode. The trade-through (best ask ≤ `p` for a buy, best bid ≥ `p` for a sell) fills
in the rest: the price crossed the level. The timeout is 5s; When you win, the rest is
cancelled. A partial fill is recorded and, if the other leg did not fill, an unwind is
done.

The central stage is not used to decide; It is included to show how much the result
depends on the cancellation hypothesis. The model is not intended to replicate the match
engine: there is no MBO or individual order priority.

### 7.5 Latency and leg sequence

- Base scenario: both legs at 150 ms.
- Stress: 50 ms, 400 ms and asymmetry 150/300 ms.
- The order is placed at `t_decision + L`; the book that is used is the state
captured at that moment, not the one known in `t_decision`. This is how the effect of
latency is measured, it is not corrected.
- Feed latency is reported separately; does not add to `L`. If p99 of the feed
exceeds 250 ms, the episode is marked `feed_latency_high` and is not included in the
decision.
- If the decision label changes between 50 and 400 ms, `latency_sensitive`.

### 7.6 Fees and cost

- P0: spot taker 10 bp + perp taker 5 bp, per side; 30 bp per round trip.
- P1: maker input 8 + 2 = 10 bp; taker output 10 + 5 = 15 bp; 25 bp per round
trip. If a maker order is rejected and replaced, no fee taker is assumed: `would_cross`
is recorded and there is no fill.
- The cost is measured as **implementation shortfall** against the decision mid:
`cost_usd = −PnL_realizado_del_round_trip` (the position remains flat), and `cost_bp =
cost_usd / notional_objetivo × 10.000`. Includes spread, impact, mid latency drift,
partial fills, unwind and fees.
- `round_trip_bp = cost_bp − fees_bp`; It is comparable to 19.64 bp
historical. `cost_bp` is comparable to the historical 49.64 bp.
- The `alpha × notional / ADV` model is not used: the cost is measured, not modeled.

### 7.7 Leg risk

For each leg, the fill and middle are recorded at that moment. If one leg is full and
the other is not:

- `naked_ms` = time from the first fill to the unwind or the fill of the other
leg.
- `naked_mark_bp` = PnL of the full leg against the mid during the window
naked, with position sign.
- `leg_loss_bp = max(0, −naked_mark_bp)`; PnL with sign is also reported.
- `unwind_bp` = market closing cost of the full leg, against its mid.
- `leg_loss_total_bp` = `leg_loss_bp + unwind_bp`, about the target notional.

The total cost already includes the unwind; `leg_loss_total_bp` is a **diagnosis** to
know how much of the cost is leg risk, it is not added twice. For P1, the adverse
markout is also measured at 1 s and 10 s: `adverse = (px_fill − mid_{fill+Δ}) / px_fill
× side`, with `side=+1` for buy and `−1` for sell; positive if the mid moves against.
The p95 of the adverse values ​​is reported; It does not add to the cost.

## 8. Metrics

### 8.1 Primary

| Metric | Definition | Usage |
|---|---|---|
| `delta_all_in` | Median of `C_hist_i − C_fwd_i`, with `C_hist_i = 30 + round_trip_hist_i` and `C_fwd_i = 25 + round_trip_P1_pes_i` (see 10.1) | Economic effect of the maker route; you decide |
| `delta_exec_P1` | Median of `round_trip_hist_i − round_trip_P1_pes_i` | Co-primary; isolates the execution of the fee maker |
| `delta_exec_P0` | Median of `round_trip_hist_i − round_trip_P0_i` | Route taker; decide the secondary route |
| `net_P1` / `net_P0` | Medians of `gross_i − C_fwd_i` and `gross_i − (30 + round_trip_P0_i)` | Net gate by route |
| `completion` | `complete` episodes / valid episodes | Operational gate |
| `one_leg_only` | Episodes with one leg with fill >0 and the other with 0% / valid; the partials in both are reported separately | Operational gate |
| `leg_loss_p95` | 95th percentile of `leg_loss_total_bp` | Leg risk gate |
| `markout_1s_p95` | 95th percentile of adverse markout at 1 s in P1 | Adverse selection gate |

### 8.2 Secondary

- `round_trip_P0` and `round_trip_P1` (median, p25, p75, p95).
- `cost_bp` total and by component (spread, impact, latency, unwind, fees).
- `fill_time_ms` and `queue_ahead_usd` in P1.
- `book_age_ms` in placement and `feed_lag_ms` per channel.
- `naked_ms`, `naked_mark_bp`, `unwind_bp`.
- `depth_10bp_usd` and `depth_5bp_usd` at the time of entry.
- By symbol, by UTC time, by side and by size.
- `T1` vs `T2` and `T0` vs `T2`, by policy (P0/P1).

### 8.3 Quality

| Checkup | Threshold/action |
|---|---|
| Sequence gaps | Anyone within ±5 s of the placement invalidates the episode |
| cross book | Invalid |
| `stale` | Invalid if there are prints/BBO in the window |
| Clock offset | >10 ms pause capture |
| Feed p99 | >250 ms mark `feed_latency_high` |
| `book_trade_mismatch` | >5% of prints without resizing in 200 ms → P1 `invalid_for_queue` |
| `would_cross` P1 | It registers; is not filled |
| `late_book` | Snapshot >2 s after trigger: excluded |
| `invalid_for_queue` | >20% of P1 episodes without book-print consistency: P1 not interpretable |

## 9. Sampling, power and duration

- T1:** 43 events in 1,397 days (2023-01-03 to 2026-10-31) ≈ **0.031/day**
(≈11.2/year); long-basis, 40 ≈ 0.029/day. In 180 days ~5 are expected; in 365, ~10.
- T2:** there is no direct historical rate; The planning assumption is
**0.2–1.0/day**, for intraday crosses of 50–300 bp. In 180 days, 36–180; at 365, 73–365.
T2x (>300 bp) is counted separately and does not enter the rate or the minimum.
- 7-day pilot:** measures only the T2 rate **long-basis**, gaps, offset and
latency; **does not analyze costs**. If the rate is <0.25/day, the catch is set at 365
days; if it is ≥0.25/day, in 180 days. It's a sample size decision, not a look at the
result.
- Minimum:** 40 valid T2 **long-basis** episodes, **≥20 symbol-days**, and 8
T1 long-basis. If 180 days is not reached, it is extended once to 365. If 365 is not
reached, the status is `incomplete`; It doesn't get any longer. The minimum of 8 T1
usually requires the extension to 365, because ~5 are expected in 180 days. If the
long-basis rate is <0.11/day, even 365 days do not reach 40: the design terminates
`incomplete` and is not reopened.
- Power of the effect:** with the historical dispersion of the round-trip long-basis
(IQR 16.50 bp; σ≈12.2 bp) and n=40, the standard error of the median is ≈2.4 bp and the
95% CI ≈±4.7 bp. An effect of 10 bp **in the round-trip** is ≈2× the width of the CI;
the approximate power is 70% for 10 bp and 90% for 12 bp. If the forward dispersion is
lower (σ≈8 bp), the power increases. It is a **screening**, not a confirmatory trial.
The calculation assumes 40 independent episodes; with clustering the SE of the median
rises. With 40 episodes in 10 symbol-days, the SE is ≈4.8 bp and the lower 10 bp CI ≈2.0
bp, not >4. That is why ≥20 symbol-days are required and the design effect is reported;
if the cluster-robust IC does not exceed the threshold, the label is `incomplete` or
`no_change`, not `reopen`. The 70% power is for an effect of **10 bp in the round-trip**
(execution); With 5 bp fee, it is equivalent to 15 bp all-in. The minimum gate of 10 bp
all-in (5 bp run) is borderline; The design is intended for 7–10 bp of execution, which
implies 12–15 bp all-in (see 10.1).
- Statistical sequence:** the maker path is first tested with a limit
one-sided lower than 95%. Only if it fails is the taker tested with 97.5%. It is a fixed
sequential test; there is no alpha inflation from looking at two routes.
- Without looking at the result:** at 7, 30 and 90 days only quality and
operation. The cost analysis is done at closing (180/365 days) or upon reaching 40 T2,
whichever occurs later.

## 10. Decision rule

### 10.1 Re-pricing

For each of the 40 long-basis events:

```
C_hist_i        = 30 + round_trip_hist_i        # total historical cost
C_fwd_i         = 25 + round_trip_P1_pes_i      # coste total forward maker
delta_all_in_i  = C_hist_i − C_fwd_i            # = 5 + delta_exec_P1_i
delta_exec_P1_i = round_trip_hist_i − round_trip_P1_pes_i
delta_exec_P0_i = round_trip_hist_i − round_trip_P0_i
net_P1_i        = gross_i − C_fwd_i
net_P0_i        = gross_i − (30 + round_trip_P0_i)
```

`C_fwd_i` is taken from the measured distribution of episodes T2 (or T1 if
transportability demands), bootstrapped from 10,000 resamples **grouped by symbol-day**
on both sides. If the 40 T2 episodes come from less than 20 symbol-days, the sample is
`incomplete`. The median of `delta_all_in`, `delta_exec_P1` and `delta_exec_P0`, their
one-sided 95% lower limit, the median of `net_P1` and Medians are not added: the
projection is event by event. The bootstrap is the decision unit; `net_P1` is a
descriptive bridge, not the primary test. The maker reopening requires that
`delta_all_in` passes the economic gate **and** that With clustering, a 5 bp run effect
may be borderline; the design is intended for an effect of 7–10 bp. If the effect is 5
bp, the result may be `no_change`, not `reopen`. The taker route uses `delta_exec_P0_i`
and `net_P0_i`; It is not evaluated with the fee maker.

### 10.2 Tags

| Tag | Conditions | Effect |
|---|---|---|
| `reopen_maker` | `delta_all_in` mediate ≥10 bp; 95% lower limit >4 bp; `delta_exec_P1` median ≥5 bp and 95% lower limit >0 bp; completion ≥95%; one-leg-only ≤5%; leg-loss p95 ≤5 bp; markout p95 ≤5 bp; stable latency; T1/T2 conservative; `net_P1` mediate ≥+15 bp and ≥60% positive | Reopen for a maker pilot, paper, with risk control |
| `reopen_taker` | Only if maker fails: `delta_exec_P0` median ≥10 bp; lower limit 97.5% >4 bp; completion ≥95%; one-leg-only ≤5%; leg-loss p95 ≤5 bp; median `net_P0` ≥+15 bp and ≥60% positive; stable latency; T1/T2 conservative; without markout or queue (they are from P1) | Reopen for a taker pilot |
| `confirmed_closed` | `delta_all_in` median ≤0 bp **and** `delta_exec_P0` median ≤0 bp; or completion <80% on both policies; or one-leg-only >15% in both; or p95 leg-loss >15 bp in both; or medium `net_P1` and `net_P0` ≤0 | Confirm the refusal and close the line |
| `no_change` | Everything else | The line is still closed; the proxy is maintained; the question remains open |
| `incomplete` | <40 T2, <20 symbol-days or <8 T1 at day 365 in the evaluated policy; or `transportability_unverified` | There is no conclusion; does not reopen |

Precedence: `incomplete` > `confirmed_closed` > `no_change` > `reopen_*`. A failed gate
is not compensated for by a better one. The most favorable label is not chosen.

### 10.3 What does **not** change the conclusion

- A positive result with completion <80% or one-leg-only >15%.
- A result that only works with the tail-optimistic scenario.
- A result that only works at 50 ms latency.
- A result driven by the 3 short-basis events.
- A result of a single symbol or a single UTC time.
- A result of $25k or $100k that is not repeated at $2k.
- A result with adverse markout >5 bp: the fill maker is cheap but
selected.
- A T2 is not transportable to T1 without a sufficient T1 sample.
- A positive `net_P1` with very negative p25: it is not edge robust; ace
very much, pilot with controlled risk.

### 10.4 Illustrative examples

| Scenario | `delta_all_in` | Completion | One-leg | Leg p95 | Tag |
|---|---:|---:|---:|---:|---|
| Cheap and reliable maker | 11.6bp | 96% | 2.5% | 4bp | `reopen_maker` |
| Maker expensive or incomplete | 4.6bp | 72% | 18% | 8bp | `no_change` (pending taker) |
| Intermediate | 8.6bp | 88% | 8% | 7bp | `no_change` |

The numbers are illustrative, not data. The first case meets the 10 bp threshold and the
gates; with 5 bp fee, `delta_exec_P1` is 6.6 bp and passes the co-primary. The second
fails for cost and queue in the maker route, but is **not** tagged `confirmed_closed`:
the taker route was not evaluated; `no_change` remains until P0 fails as well. The third
improves but does not reach the threshold.

## 11. Controls and falsification

1. 1. **Negative control T0.** In hours without dislocation, the cost should be low and
stable. If T0 is more expensive than T2, the simulator or capture is wrong; T2 is not
interpreted.
2. 2. **Synthetic positive control.** A book with known fills is injected
(levels, queue, prints and trade-through) and the simulator must recover the fill, the
price and the cost. If not, the simulator is not calibrated.
3. 3. **Determinism.** The same raw and the same seed must give the same fill and the
same cost. It is run twice and hashes are compared.
4. 4. **Book-print consistency.** A print in `p` must reduce the displayed size
in `p` (unless reset). A mismatch >5% invalidates P1 in that episode; P0 is still valid.
5. 5. **Fault injection.** `seqId` gaps, heartbeats, resets,
cross books and clock offsets; the collector should mark them, not silently repair them.
6. 6. **Anchor P0.** If the round-trip P0 moves >5 bp away from the historical 19.64,
investigate before interpreting P1: it may be that the living book is deeper, thinner or
that the latency weighs.
7. 7. **No search for variants.** Timeouts, queues, fees, symbols, etc. are not tested.
hours or alternative sizes to “pass” the period. A variant is another pre-registration.

## 12. Trials and multiplicity

- 1 sequential confirmatory family with 2 routes:** maker (P1) at 95%; taker
(P0) at 97.5% only if the maker fails. Both at $2k, long-basis, pessimistic scenario.
- 3 exploratory:** $25k, short-basis, $100k; T2x (>300 bp) is a stratum
exploratory, not a trial. They don't decide.
- The timeout (5 s), the latency scenarios (50/150/400) and the
queue (pessimistic/central/optimistic) are **fixed**, not a grid. The central and the
optimistic are diagnostic.
- There is no sweeping of thresholds, seeds, windows or symbols. The trial count is
**1 family with 2 routes + 3 exploratory**; It is not presented as 4 confirmatory.

## 13. Activation

This document **is not activated now**. Capture does not start until
`docs/evidence/forward-execution-activation.json` exists with:

- `preregistration_id` and `preregistration_sha256` from this file;
- `activated_at`, `commit`, `collector_run_id`, `first_capture_ts`;
- `endpoint` (443), `subscription_plan_sha256`, `schedule_seed`,
`schedule_sha256`, `instruments_sha256`, `config_sha256`, `code_sha256`;
- `clock_offset_ms`, `clock_mad_ms`, `lake_write_guard: true`,
`orders_enabled: false`, `live_enabled: false`;
- `pilot_t2_per_day` and the chosen duration (180/365).

Before activating you must: implement the collector; pass the book, queue, units and
path guard tests; do a 24-h dry-run without writing; checkclockoffset; confirm the
license with OKX; and freeze this file. It is not edited after activation: a rule, fee,
timeout or threshold change requires a new pre-registration with another ID.

## 14. Limits

- Counterfactual fills.** No actual orders; the fill is an inference from the
book and prints under a tail model. It does not prove that an actual order would have
been filled.
- Queue without MBO.** Individual orders and cancellations are not visible; I have
pessimistic scenario is conservative, not a strict limit (there may be hidden liquidity
or pro-rata rules). The central one is an approximation.
- 400 levels and 100 ms.** Beyond level 400 you cannot see; the book-walk is a
conservative estimate. The resolution of the book is 100 ms; that of the prints, 1 ms.
- One venue.** The leg risk between venues and the borrowing of the venue are not measured.
spot. The short spot leg requires borrowing, which is not tested.
- No funding or tenure.** The round trip is immediate; funding is not measured,
borrow or PnL of the strategy.
- Fees VIP0.** If the account changes tier, the cost changes; pre-registration
uses `config/costs.yaml` fees and freezes them.
- Transportability.** The 2026–2027 forward cost applies to events
2023–2026; It is a counterfactual bridge, not a rewriting of history. If T1 and T2
differ, the most expensive distribution is used **per policy** (P1 for maker, P0 for
taker).
- Sample.** 40 T2, ≥20 symbol-days and 40 historical events give a screening,
not a definitive proof. The tail is still thick and the projected p25 is negative. If
the long-basis rate is <0.11/day, 365 days does not reach 40 episodes and the status is
`incomplete`.
- License.** The continuous capture of public data for internal research
is not confirmed in writing; It is a precondition, not an assumption.

## 15. Relationship to evidence and what each output would mean

- `reopen_maker`:** the forward cost falls ≥10 bp and the gates pass. The
line is reopened for a pilot paper, not for production. The historical result is not
rewritten: forward evidence that the proxy was conservative is added. 75/8 is evaluated
in a separate pre-registration; This experiment does not reopen the rule by itself.
- `reopen_taker`:** the maker route does not pass, but the taker does. It reopens a
taker pilot; the conclusion about the maker queue is negative.
- `confirmed_closed`:** the forward cost does not improve or the execution is not reliable.
The negative conclusion is confirmed with forward data and the line is closed; no
variants are sought.
- `no_change`:** the cost improves somewhat but not enough. The line continues
closed, the proxy remains and the question remains open. It is not presented as
validation.
- `incomplete`:** there is no sample or it is not transportable. There is no conclusion; No
is reopened or closed due to a partial result.

## 16. Sources

- OKX API v5, order book `books`: snapshot of 400 levels and increments every 100
ms; `seqId`/`prevSeqId`. <https://www.okx.com/docs-v5/en>
- OKX API v5, `trades`: `sz` in base currency for spot and in contracts for
SWAP/FUTURES; `side` is the taker side; `count` adds matches.
<https://www.okx.com/docs-v5/en>
- OKX, WebSocket port 8443 discontinuation: public since 2026-10-31, only 443.
<https://www.okx.com/docs-v5/log_en>
<https://www.okx.com/en-gb/help/okx-websocket-port-8443-discontinuation-announcement>
- OKX, order book checksum deprecation: since 2026-06-23 the field is 0; wear
sequence. <https://www.okx.com/help/okx-order-book-channels-checksum-field-deprecation>
- OKX, WebSocket limits: 480 subscribe/unsubscribe per connection per hour; 3
connections per second per IP. <https://www.okx.com/docs-v5/en>
- OKX Historical Data Terms and API Agreement 9.4: personal non-commercial use; No
redistribute or publish. <https://www.okx.com/help/historicaldata-terms-and-conditions>
<https://www.okx.com/en-us/help/okx-api-agreement>
- Project evidence:
[`basis-execution-2026-11-29.json`](evidence/basis-execution-2026-11-29.json),
[`basis-execution-book-2026-11-29.json`](evidence/basis-execution-book-2026-11-29.json),
[`okx-l2-source-2026-11-29.md`](studies/okx-l2-source-2026-11-29.md),
[`basis-execution-book-2026-11-29.md`](studies/basis-execution-book-2026-11-29.md),
[`basis-execution-2026-11-29.md`](studies/basis-execution-2026-11-29.md).

## 17. What was not done

No data was downloaded, no WebSocket connection was opened, no collector was deployed,
no license was purchased, and no command was sent. It was not written in `data/lake`.
This document is a pre-registration of design; activation and capture are later and
separate steps.

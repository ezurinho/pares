# Pares — Proposed roadmap

*Updated: 2026-11-29 · proposal; #2 and #3 closed, #4 and #5 with two runs:
the current one is [stability-2026-11-29](studies/stability-2026-11-29.md) with
a 5 d gate; the earlier one remains historical with an
[errata](studies/stability-2026-11-28-errata.md). #12 closed.*

Current checkout note: the local lake is one day of spot bars and has no perp
or funding data, so the 2023-2026 study cannot be rerun here. The gate now
blocks that run. See [the strategy review](studies/strategy-review-2026-12-09.md).

Starting state: Phase 1 closed (3.9-year lake, quality gate PASS), a read-only
dashboard at `127.0.0.1:8088`, per-window pair selection (Phase 2, first step)
and a first OOS walk-forward with costs, funding and a null. There is no ledger.
The walk-forward died in window 0 and the diagnostic run without the kill also
showed no edge; see [the study](studies/walkforward_okx_perp_2023-01-01_41w.md).

**Baseline under the design rule (2026-11-28).** The `instruments` snapshot fixes
each perp's `listTime`: on 2023-01-01 APT has 74 d and OP 214 d, so they do not
meet the 365 d listing rule. The full filter over the 23 declared symbols —
listing ≥365 d, 30 d perp ADV ≥25 M USD and spot+perp — leaves **13 symbols**:
APT, OP, SUI, SEI, TIA, INJ, ARB and POL fail the listing rule; TRX (18.2 M) and
UNI (21.7 M) fail ADV; BCH enters at the edge (25.17 M). The funnel over those 13
gives **78 pairs → 73 with ρ ≥ 0.50 → 16 with p(EG) ≤ 0.05 → 9 with q ≤ 0.10 → 6
pass OU → 3 pass ADF+KPSS → 1 flagged by β → 2 pairs**:

| Pair | q(BH) | half-life |
|---|---:|---:|
| SOL–ADA | 0.011 | 4.1 d |
| AVAX–DOT | 0.043 | 3.5 d |

The previous baseline (15 symbols, 8 d cap) gave 4: SOL–ADA, AVAX–DOT, NEAR–UNI
and ETH–XRP. With the design universe and the same cap, 3 remain: SOL–ADA,
AVAX–DOT and ETH–XRP; NEAR–UNI drops because UNI fails ADV, not because of the
statistical gate. With the operable 5 d cut, 2 remain.

The order is **by value for answering the project's question**: is there a net
edge after costs, out of sample, that survives multiple-testing correction? The
effort is for one person with an agent: **S** ≤ 1 day, **M** 2–5 days, **L** > 1
week.

| # | Idea | Effort | Depends on | In the design? | New here? |
|---|---|---|---|---|---|
| 1 | OOS walk-forward with costs and benchmark | L | 2, 3 | §7.2, §13 | no |
| 2 | Close the statistical gate | S–M | — | §7.1 | no |
| 3 | Universe by liquidity and listing | M | — | §7.1.1 | no |
| 4 | Funnel calibration: null and power | S | 2 | no | **yes** |
| 5 | Selection stability and sensitivity | S | 2 | no | **yes** |
| 6 | Cluster/factor risk | M | 1, 3 | §16 (partial) | partial |
| 7 | Deflated Sharpe / Reality Check | S–M | 1 | no | **yes** |
| 8 | Funding: coverage and break-even | S–M | 1 | §4.3 | no |
| 9 | Cost-aware ranking + 1 m | M–L | 1, 8 | §7.1.8 | no |
| 10 | Dynamic β (Kalman/rolling) | M | 1 | no | **yes** |
| 11 | Structural breaks and regime | M | 1 | §7.3 | partial |
| 12 | Selection panel in the UI + API | S | — | no | **yes** |
| 13 | Run manifest + nightly screening | S | — | §5.2 (partial) | partial |
| 14 | SQLite ledger + replay + paper trading | L | 1 | §5.2, §13 | no |
| 15 | Exploratory: baskets, basis-carry, cross-venue | M–L | 1 | §13.1 (Johansen) | pre-registered (prospective) |

---

## 1. OOS walk-forward with costs and benchmark

**Before running.** A pre-registration (`docs/preregistration.md` or JSON) with
the hypothesis, thresholds, universe, number of trials and commit; it is
committed before looking at OOS and is not touched afterwards.

**What.** Iterate the 41 design windows (IS 180 d, OOS 30 d, 30 d step) from
2023-01-01. In each one: run `screen` with IS data only; freeze β (from daily
closes) and μ/σ **from the IS hourly spread**; compute z = (s_h − μ_IS)/σ_IS on
the hourly spread; simulate entries and exits with four fills per trade, taker
fees, slippage, funding and time-stop/stop/breaker. **The fill happens at the
next bar's open** (or with a one-bar delay), never at the close of the bar that
generated the signal; delay sensitivity is reported. Full metrics (gross/net
PnL, Sharpe, Sortino, MTM MaxDD, Calmar, hit rate, holding, turnover,
net/costs, IS vs OOS half-life) and four comparisons: BTC buy-and-hold
portfolio; null benchmark with random timestamps and sides; **random selection
of N pairs from each window's candidates**, with the same N as the strategy and
the same rules and costs; and block bootstrap. Kill criteria with a minimum
sample.

**Why.** This is the project's question. Without OOS and costs, the 2 pairs are
an in-sample hypothesis; with 41 windows, a null benchmark and bootstrap they
become a defensible or discardable verdict. Everything else feeds or audits
this step.

**Acceptance criterion.** A report with 41 windows, base and stress columns, the
null benchmark percentile, bootstrap CI and verdict; a no-lookahead test that
mutates the future without changing any decision; same seed ⇒ same result bit
for bit; the entry bar is after the signal; the pre-registration is committed
before the first run.

**First run (2026-11-28).** The base died in window 0: 1 of 41 active windows,
24.4 OOS days, **-977.18 USD (-4.89 %)** and 195 trades. The nulls sit at the
2 % / 1 % percentile (p 0.980 / 0.990) and BTC loses 4.15 % over the same
stretch. The diagnostic without the kill covers 12 windows and loses 47.48 %,
also worse than the null. Verdict: no OOS edge; no variant is promoted. The
pre-registration was added in the same commit as the engine, after the first
run: it does not meet the "before looking at OOS" criterion and is declared as
a limitation.

## 2. Close the statistical gate

**What.** Four decisions, with measured evidence and a proposed default. They
go into `config/strategy.yaml`, not into constants.

| Decision | Options | Evidence | Proposed default |
|---|---|---|---|
| Hurst | Corrected estimator (Anis–Lloyd, DFA), or remove it | R/S at n=180 gives H≈0.62 in white noise and ≈0.98 in AR(0.95); H<0.5 rejects even white noise and contradicts HL ≤ 30 d | Remove it until a corrected estimator exists; declare that in the report |
| ADF/KPSS | Accept the cap, lengthen the IS, or loosen KPSS | ADF/KPSS-only pass rate 92.2 % with HL 1 d, 72.1 % with 5 d, 46.8 % with 8 d, 6.4 % with 30 d | Absolute cap 8 d; operable 5 d cut (≥70 % ADF/KPSS-only power), documented; revisit lengthening the IS in the walk-forward |
| Direction | Require bidirectional, choose by lower p, or report | On the candidates: ETH–XRP 0.233 fails at 10 %; SOL–ADA 0.099 and NEAR–UNI 0.089 are at the edge; AVAX–DOT 0.004 | Report `reverse_eg_p` and flag direction-dependent pairs; do not require bidirectionality yet |
| β | Exclude, or trade at reduced size | With the 8 d cap, SOL–LTC (70 %) and SOL–LINK (31 %) survive; with the 5 d cut SOL–LTC fails HL and SOL–LINK fails β | Exclude from the shortlist and review the reduced-size variant in OOS only |

**Closed 2026-11-28.** The four decisions are in
[`docs/decisions/gate-2026-11-28.md`](decisions/gate-2026-11-28.md) and in
`config/strategy.yaml`: Hurst `off`; operable HL 5 d (absolute ADF/KPSS cap
8 d); EG A→B with `reverse_eg_p` reported and `direction_dependent` flagged,
without requiring bidirectionality; divergent β excluded. Reference run: 13
symbols (design universe), 2023-01-01 + 180 d, **2 pairs** (SOL–ADA,
AVAX–DOT); NEAR–UNI drops because of UNI's ADV and ETH–XRP because of its
7.9 d HL. The set belongs to that window: in the 2026-11-29 stability run with
the 5 d gate and per-window universe, SOL–ADA appears in 1/41 windows and
AVAX–DOT in 1/41; neither reaches 30 %, so it is not frozen as a stable
portfolio.

**Why.** The walk-forward inherits these rules and would otherwise produce a
precise answer to the wrong question. It is cheap and changes which pairs OOS
can see.

**Acceptance criterion.** A decision note with the measurement behind each
trade-off and the values in `config/strategy.yaml`; no hidden threshold.

## 3. Universe by liquidity and listing

**Closed 2026-11-28.** `pares instruments` stores a versioned snapshot of OKX
`instruments` (spot and perp: `listTime`, `tickSz`, `lotSz`, `ctVal`, funding
interval) with `valid_from`/`valid_to`; `pares screen` applies per window a
listing ≥365 d, 30 d perp ADV ≥25 M USD and spot+perp, and writes the universe
and each symbol's reason into the report JSON.

**How ADV is measured.** Over the first 30 days of the IS, with complete UTC
days (≥20 hourly candles) and dividing by 30: the lake starts with the first
window, so there are no prior 30 days. It is in-sample, like the rest of the
screening; the universe is frozen with the pairs before OOS.

**Honest sensitivity.** The 25 M cut depends on the month chosen. With the first
30 d of the IS, 13 symbols enter and the 5 d set has 2 pairs; with the 180 d
average, 11 enter (ATOM and NEAR drop) and the set remains 2; with the last
30 d of the IS, 8 enter (AVAX, LINK, DOT, ATOM and NEAR drop) and the set falls
to 1 (SOL–ADA; 2 with the 8 d cap). The 2-pair set is stable between the first
stretch and the average, but not against the last month. BCH enters at 25.17 M
(0.7 % margin): it is the most fragile symbol at the threshold, but it
contributes no pair to the set.

**Limitation.** The snapshot is from today: `listTime` is immutable, but
tick/lot/ctVal and the presence of instruments are today's values. Dead symbols
(LUNA, FTT) are neither in the lake nor in the snapshot; the universe is the 23
survivors. OKX does not publish the funding interval in `instruments`: the
snapshot stores the 8 h default and that field is not used by the filter; it
must be inferred from history when used for costs.

**Acceptance criterion.** The window reports which symbols enter and why; a
symbol whose first bar is the start of the lake is decided by `listTime`; the
universe is snapshotted. **Met:** the report carries `universe.decisions` with
`listed_days`, `adv_usd` and `reason`, and the snapshot carries
`valid_from`/`valid_to`.

## 4. Funnel calibration: null and power

**What.** Two cheap experiments:

- **Full null:** generate synthetic panels of 15–17 symbols with a **common
  market factor** plus idiosyncratic random walks (high correlation, no
  cointegration), or resample a factor model fitted to the real returns; pass
  each panel through the whole funnel — correlation, EG, OU, ADF/KPSS, β and
  BH — and count how many pairs pass. Independent walks do not work: ρ≈0 and
  the pre-filter removes everything, so the null would be vacuous. Repeat 200+
  times.
- **Power:** with 41 windows and the expected number of trades, simulate the
  Sharpe distribution under a range of edges and compute the minimum detectable
  effect at 80 % power; report the CI width.

**Why.** The first answers "does the gate invent pairs?": if more pairs pass on
random walks than the nominal q allows, the funnel has a hole and the 2 pairs
are worthless. The second answers "is the sample enough?": if the Sharpe CI is
±0.8, an edge of 0.5 cannot be distinguished from zero, and that is worth
knowing before building the engine.

**Acceptance criterion.** A report with the funnel's false-pass rate and the
power curve; if the minimum detectable effect exceeds the expected edge, say so
and adjust the design (more windows, more pairs, or nothing).

**First run (2026-11-28).** 100 panels with a common factor: 31/100 with at
least one pair, 88 passes, 6/100 with 4 or more and all q ≤ 0.06. The
independent-walk placebo gives 0 pairs with ρ. Detection power falls from 83 %
(HL 1–2 d) to 27 % (4 d) and 13 % (8 d).

## 5. Selection stability and sensitivity

**What.** Run the screening over the 41 IS windows and measure: how many windows
each pair appears in (persistence), Jaccard between adjacent windows, β and
half-life dispersion, and a small grid over `min_corr` (0.4/0.5/0.6), `q`
(0.05/0.10/0.20) and maximum HL (10/30/60 d). Report which pairs survive
everything.

**Why.** Two pairs in one window can be an artifact of that window. If adjacent
windows share nothing, the system is a random pair generator and the
walk-forward will measure noise precisely. It is cheap (41 × 13 s ≈ 9 min) and
gives the earliest signal on whether building the engine is worth it.

**Acceptance criterion.** A persistence table and sensitivity map; an explicit
"stable pair" rule (for example, appears in ≥ 30 % of windows).

**First run (2026-11-28, historical pre-universe).** 41 windows, 15 fixed
symbols and HL ≤ 30 d: 34 distinct pairs, none in ≥ 30 % of windows (maximum
3/41). It is kept in
[`stability-2026-11-28-errata.md`](studies/stability-2026-11-28-errata.md) only
as a comparison; it is not the persistence of the current set.

**Second run (2026-11-29, 5 d gate and per-window universe).** 41 windows, 23
declared symbols and the listing/ADV filter at the start of each IS (effective
union 21; first window 13). Result: 54 distinct pairs, **none in ≥30 %**
(maximum DOT–ARB 4/41, 10 %; 4/18 = 22 % of the windows where it was tested),
29/41 empty windows and a maximum of 19 pairs in one window. Of 202 tested
pairs, 148 never passed; 8 combinations from the union were never tested.
SOL–ADA 1/41, AVAX–DOT 1/41, NEAR–UNI 0/41 and ETH–XRP 0/41. Jaccard between
non-empty neighbours 0.24; the null produced at least one pass in 29/100 panels
(93 passes). Persistence remains negative. Details are in
[`stability-2026-11-29.md`](studies/stability-2026-11-29.md).

## 6. Cluster/factor risk and portfolio construction

**What.** Cluster by return correlation during selection; cap pairs per cluster
and per leg (max 1–2); measure the variance explained by PC1; compare
dollar-neutral against beta-neutral; report the effective number of independent
bets.

**Why.** 73 of 78 pairs pass the pre-filter and PC1 explains 70.8 % in that
window (correlation matrix of the 13 symbols, 179 daily returns): two pairs can
be two bets on the same factor. Without this cap, MaxDD and kill #3 are
underestimated, and "dollar-neutral" stops being neutral in a crisis.

**Acceptance criterion.** Across the 41 windows the portfolio never exceeds the
per-cluster cap; the report shows effective bets, not only the number of pairs.

## 7. Deflated Sharpe / Reality Check

**What.** Count the implicit trials (pairs × windows × thresholds) and report
the Deflated Sharpe Ratio or Hansen's Reality Check/SPA against the "no skill"
null, next to the annualized Sharpe.

**Why.** BH controls pairs within one window, not the whole search. With 41
windows, ~100 pairs and a threshold grid, the winning Sharpe is biased upward;
the deflated Sharpe puts a number on that bias. It is the difference between a
credible report and one that falls apart in the first review.

**Acceptance criterion.** The report declares the number of trials from the #1
pre-registration and the deflated p-value; a strategy that only passes without
deflation is rejected.

## 8. Funding: coverage and break-even

**What.** Implement the design's three layers and report PnL with each one;
compute the funding rate at which the edge is zero; measure how much the result
changes between the conservative and realized models in windows that have data.

**Actual coverage, measured in the lake:** OKX has funding from 2026-08-31 to
2026-11-28 (89 days, 23 series); Gate only has BTC, from 2026-06-02 to
2026-11-28 (179 days). **There is no OKX funding before 2026-08-31** (nor in
January–August 2026); Gate does have BTC from June. Of the 41 OOS windows, **2
have it complete, 1 partial and 38 have nothing**; none has the IS fully
covered (2 have it partial in their final stretch, 39 have none). The
conservative additive model is the only option for almost the whole backtest;
the realized column exists only in the final stretch and the Gate proxy only
for BTC.

**Why.** Funding can change the sign of the result. It is not an optional
contrast: it is the only way to cost the perp legs during almost the whole
backtest, and the report must state which part of PnL uses assumptions and
which uses data.

**Acceptance criterion.** Two columns with declared coverage and a break-even
table; if the conservative model kills the edge, say so.

## 9. Cost-aware ranking + 1 m slippage calibration

**What.** Implement the §7.1.8 ranking: expected net edge = expected cycle
amplitude (σ_spread × (z_entry − z_exit)) × size − fees − slippage − funding;
sort by that, not by q. Download 90 days of 1 m candles for the shortlist
symbols and calibrate slippage, time-stop and intrabar stop against the model.

**Why.** A pair with a 4 d half-life must cover ~6.5 USD round trip per 2,000
USD per leg; the q-value does not say whether the cycle gets there. The 1 m data
also answers whether the stop executes where the backtest believes it does.

**Download volume.** 90 days × 1,440 candles/day ÷ 300 per request ≈ 432
requests per symbol; ~4,300 for 10 perp symbols and ~8,600 including spot. The
full universe of 48 series is ~20,700; it can run overnight.

**Acceptance criterion.** The order by net edge differs from the order by q and
the report shows the breakdown; slippage model error measured against 1 m data.

## 10. Dynamic β (Kalman/rolling) vs static β

**What.** Estimate β with a Kalman filter or a 60/90 d rolling regression; use
it for the spread and the z; compare OOS against the 180 d static β with the
same selection, costs and benchmark.

**Why.** Fixed β is a pair's main fragility: the TLS check catches large
divergences, not slow drift. A moving β can reduce stops and OOS half-life.
Risk: more parameters, more overfitting; accept it only if it improves OOS
after costs and against the null benchmark.

**Acceptance criterion.** A pre-registered OOS comparison (Sharpe, MaxDD, hit,
half-life) without tuning on OOS; if it does not improve, discard it and
document why.

## 11. Structural breaks and regime

**What.** CUSUM/Chow on the spread, rolling correlation and half-life (the
breaker specified by the design) and a regime label (BTC trend/volatility);
measure how many breaks occurred across the 41 windows and how early the
breaker detects them; calibrate thresholds.

**Why.** The worst pairs losses do not come from z noise; they come from a
structural break. The design's breaker is reactive (60 d window); measuring its
lead time and false positives is what turns it into a useful rule.

**Acceptance criterion.** A table of breaks and detections with lead time and
false positives; thresholds in config.

## 12. Selection panel in the UI + `/api/screen`

**Closed 2026-11-28.** `GET /api/screen` reads the JSON saved under
`data/reports/`: without a parameter it returns the latest run and the list of
windows; with `?window=<id>` it returns that one. The dashboard adds the **Pair
screening** panel with the funnel, β, β_TLS, q, half-life, ADF/KPSS and flags,
plus a selector for saved reports (window and market). An old report without a
`universe` block is shown as "not recorded", and if its per-pair β/dir flags
were not saved the panel says so; if no JSON exists, the panel says there is no
run. It recalculates nothing.

**What.** Read the screening JSON, expose `/api/screen` (latest window by
default, per window with `?window=`) and add a "Screening" panel to the
dashboard: count funnel, pair table with β, β_TLS, q, half-life, ADF/KPSS, flags
and a selector for saved reports (window and market); empty state when there is
no report.

**Why.** Today the research lives in the terminal and in JSON; the dashboard
shows prices, funding, basis and the network, but not the selection. Bringing it
into the UI lets pairs be reviewed and discussed without opening a shell, and it
is the natural "everything up to the interface" step. It adds no new statistics.

**Acceptance criterion.** The panel shows the latest window and matches the
JSON; without a report it says there is no run instead of inventing data.
**Met:** the API has tests for the latest window, selector, old report without
`universe`, corrupt JSON and empty state; the panel shows 73 pairs in the
reference window (2 in the shortlist) and 122 in the previous spot report.

## 13. Run manifest + nightly screening

**What.** Every run (screen and backtest) writes a manifest: `run_id`, git
commit, config hash, data hash, parameters, universe and timestamp; extend the
nightly timer to run `screen` on the latest window and archive it; a report
index.

**Why.** Reproducibility and a rolling archive. The quality report, screen,
stability and walk-forward already write `meta.evidence.run_id`, hashes and an
entry in `docs/evidence/runs.jsonl`; the report index and nightly timer are
missing. Without that rolling archive, comparing two runs remains more manual
than necessary.

**Acceptance criterion.** Two runs with the same inputs produce the same config
and data hashes and the same result (`run_id` differs by definition); the archive
shows the history and config of each run.

## 14. SQLite ledger + replay + paper trading

**What.** Append-only tables (`runs`, `pair_windows`, `signals`, `orders`,
`fills`, `cost_entries`, `position_state`, `equity_snapshots`, `kill_events`),
replay from `fills` and the accounting invariant; then the Phase 3 paper-trading
loop using the same selection/backtest code.

**Why.** It is the bridge from research to paper and the audit trail for every
decision. It only makes sense after OOS shows something; before that it is
infrastructure without a question.

**Acceptance criterion.** `Σ(PnL of fills) − Σ(costs) == Δ equity` at micro-USD;
replay reproduces the engine's curve.

## 15. Exploratory: Johansen/baskets, basis-carry, cross-venue

**What.** (a) Johansen on 2–3-leg baskets instead of pairwise EG; (b) spot–perp
basis and funding carry with the current lake; (c) Gate as a second source for
more symbols, to validate prices/funding and explore dislocations.

**Why.** Pairwise EG is fragile; a basket can be more robust and capture the
common factor that dominates correlation today. Basis/carry is another edge
line with data already in the lake. Cross-venue improves data quality and opens
a different question. High risk that there is no edge; that is why it goes last.

**Acceptance criterion.** A descriptive note with coverage and limits, plus a
prospective pre-registration; it does not require historical IS/OOS because
there is not enough funding, and it is not a production feature.

**Decision 2026-11-29.** The unconditional basis rule does not cover costs and
funding coverage is short, so there is no defensible historical backtest. Only
the carry line remains, prospective, paper, pre-registered and inactive,
separate from the pairs walk-forward, with its
[own pre-registration](preregistration-basis-carry.md); recent carry shows no
net edge. See [the evaluation](decisions/basis-carry-2026-11-29.md). Daily tails
and hourly dislocations with fixed exits did not produce a robust rule that pays
costs; a band exit leaves a positive aggregate median in the holdout, but the
paired contrast shows no typical improvement, relies on very few high-side
events (the fixed 50/8 has the same with a better median) and is not
confirmatory. The execution review does not confirm the 4 bp floor: the spot leg
is thinner, the tick exceeds the floor in some events and the model with
per-leg ADV worsens with size; with the trailing proxy, most would not have
passed the ADV filter (details in the study). **It is not pre-registered: the
line closes as an operable hypothesis and remains as negative evidence; 75/8
remains as a reopening reference conditional on execution data**:
[study](studies/basis-tails-2026-11-29.md). The forward experiment that defines
that data and the reopening condition is in the
[pre-registration](preregistration-forward-execution.md).

---

## Suggested execution order

Value order is not work order. To reach a verdict with the least risk of
building on sand:

1. **#13** (manifest, hours), **#4** (calibration) and **#5** (stability): #4 and
   #5 are already run and the result is that the selection is not stable; before
   #1, decide whether to add a persistence filter or lengthen the IS. The
   interface **#12** is already closed and does not depend on the verdict.
2. **#2** (gate decisions) and **#3** (universe): closed. The baseline went from
   4 to 3 with the 8 d cap and to 2 with the operable 5 d cut; the walk-forward
   inherits the per-window universe rule (13 in the reference window; 15 on
   2024-01-01), not a fixed universe.
3. **#1** (walk-forward with costs), with **#8** (funding) inside and **#6**
   (cluster) before trusting MaxDD; **#7** (deflated Sharpe) when closing.
4. **#9** (cost/1 m), **#10** (dynamic β), **#11** (breaks): improvements with
   OOS.
5. **#14** (ledger/paper) and **#15** (exploratory): after the verdict.

## What I would not do yet

Live paper trading, ML, high frequency, cross-venue arbitrage as a strategy,
more indicators, more symbols for their own sake, and optimizing thresholds on
OOS. All share the same problem: they add surface before there is an OOS verdict
on the core.

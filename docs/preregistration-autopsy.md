# Pre-registration closed — OOS walk-forward autopsy

**ID:** `autopsy-walkforward-okx-perp-41w-2026-11-29` **Status:** closed for reading.
The byte stamp is recorded when archiving; This document is not yet committed or sealed.
**Date:** 2026-11-29. **Mode:** paper, `live_enabled=false`. **Tree:** HEAD `0f78bca`,
with uncommitted local changes. **Evidence base:** walk-forward of 41 windows on
OKX/perp, since 2023-01-01, with IS 180 d, OOS 30 d, step 30 d. **Nature:**
pre-registration of **read later**, unblinded: the primary outcome already exists and is
known. This document is not intended to hide it; It freezes what is going to be read,
how it is decided and what is not going to be published, to prevent the autopsy from
leading to a search for the winning variant.

This pre-registration **does not authorize any new variants**. It only allows reading
and reconciling already saved artifacts. The walk-forward, screen, positive control,
null, bootstrap, stability or any combination of flags, seeds, costs, windows, universe
or kill are not executed again.

## 1. Object and frozen decision

The autopsy answers only one question:

> Is the negative result of the walk-forward explained by the machinery, by the
> accounting, by the kill, by the selection/sample or by the statistics of
>queue; or it simply remains a **no edge** within what the evidence
> allows you to distinguish?

You are not looking for a pair, a window, a threshold or a variant that will turn loss
into profit. It does not change the gate, the universe, the strategy or the kill. It
does not promote any variant to operational paper or production.

The autopsy is **valid** only if these conditions are met:

1. 1. The five diagnostics are run in the order D1 → D2 → D3 → D4 → D5.
2. 2. Each uses exclusively the artifacts listed in section 2.
3. 3. A missing diagnostic field is marked `blocked`; an absent input or with
distinct hash is marked `invalid_input`. None are replaced by a new run.
4. 4. The decision rules in this document are not changed after viewing the
results.
5. 5. The file is closed with the rule in section 6, not with an edit
retroactive pre-registration.

If D1 fails, the autopsy ends as `invalid_control`; if D2 fails, it ends up as
`invalid_accounting`. In both cases the result of the walk-forward is **not
interpreted**. If D3, D4 or D5 becomes `blocked`, the autopsy can be closed as
`incomplete`, but it does not become an edge conclusion.

## 2. Evidence allowed

Only these artifacts are allowed to be read. The SHA-256 hashes correspond to the copy
frozen on 2026-11-29; the file manifest should repeat them in full. There is no single
commit for all evidence: provenance is recorded by input.

| Role | Route | Bytes | SHA-256 |
|---|---|---:|---|
| OOS Base | `data/reports/walkforward_okx_perp_2023-01-01_41w.json` | 162,576 | `0070f326f2e8779381892b904a9766286bb85227f1765c68033d004f1af76468` |
| Diagnostic without kill, already existing | `data/reports/walkforward_okx_perp_2023-01-01_41w_nokill.json` | 1,318,533 | `b0dbe39296aff7d51b314a294b78e6ac5e8bee12785696812ca36fc05edace8d` |
| IS Stability and Calibration | `data/reports/stability_okx_perp_2023-01-01_41w.json` | 59,481 | `3733a3f5ed43ea63da62ae8118e2ba39c83102e6a114f207e7019734c60f56a9` |
| Positive engine control | `data/reports/controls/positive_control_7_41x180_30_30_b8bee96498.json` | 4,236 | `7c7f8b63816fb7897ed7c02252d6f71a352ccb77ae4197921b2a7d74026fff74` |
| Original pre-registration | `docs/preregistration.md` | 4,002 | `0fd91fab4c438d387f52c9e03812f479ee647a503712e0d4d33a6314aa4bc059` |
| Horizon amendment | `docs/decisions/walkforward-horizon-2026-11-28.md` | 1873 | `1d3489514b95d0467df2f2e873d398d406c9c539e83d9991b1cce19f507bc1df` |
| Readable base study | `docs/studies/walkforward_okx_perp_2023-01-01_41w.md` | 5.108 | `9dc2880348735121b4fbccf1048df8794497ae4bbb3e97ce564b5d402b95c443` |
| Stability study | `docs/studies/stability-2026-11-28.md` | 15,184 | `0c4e33bf8858e0633769cb81a76bddb41e0089846dc4ade97bd7b7f234fece08` |

Positive control is a machinery check, not a strategy trial. The no kill report is an
exploratory diagnosis already generated; **is not run again** and does not replace the
primary result. The stability report is an IS diagnosis; Your null and power reps are
not OOS trials.

The provenance declared by the artifacts themselves is:

- Base: `meta.commit = 671d8c3`, `meta.generated = 2026-11-28 22:31 UTC`.
- Without kill: `meta.commit = 671d8c3`, `meta.generated = 2026-11-28 23:15 UTC`.
- Stability: `meta.commit = 18edc12`, `meta.generated = 2026-11-28`.
- Control: without `meta.commit` or `meta.generated`; It is synthetic and its origin
It is the JSON itself and the tree code, not a commit that does not declare.
- Documents: copies of the working tree; your hash is the reference, not a
`meta.commit` which does not exist.

If a hash does not match, the file declares the global state `invalid_input` and the
detail `input_hash_mismatch`; it does not reconstruct the data from memory, from a log
or from a new run.

## 3. Reading rules

- The primary result is the **base run with kill**. The report without kill alone
feeds D3 as horizon and kill sensitivity.
- The best column, window, pair or seed is not chosen. All are reported
pre-existing columns of the base payload: base, slippage stress, two-bar delay and
funding done when it exists.
- Amounts are read from JSON in USD; accounting identities are checked
also in micro-USD when the payload exposes them. It is not rounded before comparing.
- Null percentiles and bootstrap intervals are read as they are
saved. No repetitions are added, no seed is changed, and no null is “improved” with a
subset of windows.
- A value `null`, `NaN`, absent or non-finite is reported as `blocked` with
detail `not_available`; It is not imputed and a new state is not created.
- The autopsy cannot conclude “edge” due to an isolated net positive. For
Even using the tag `edge_candidate`, **all** conditions in D5 must be met and D1/D2 must
be in `pass`.
- Any conclusion is limited to the 41×30 perp plan, the universe and the costs
frozen. It is not extrapolated to a spot, to another venue, to another universe or to a
future regime.

## 4. The five diagnoses

The five diagnoses are **reading**. None of them create a new trial, strategy variant,
or additional OOS result.

### D1 — Machine control and causality

**Question:** Does the engine that produced the walk-forward recover a planted edge and
respect fills and causality, or could the negative result be an artifact of the
machinery?

**Source:** only the saved positive control. The check or any fill/look-ahead test is
not run again; those results are already within `checks` of the control.

**Mandatory checks:**

- `passed = true` and `real_autopsy_interpretable = true`.
- `engine.fills_ok = true` and `engine.lookahead_ok = true`, in addition to the checks
with those same labels.
- The planted pair A–B was selected in most windows, with no pairs
outsiders in any shortlist.
- β and half-life recovered within the control tolerances.
- At least 10 trades, net positive after costs, positive stress, Sharpe
positive base and stress.
- Active kill without triggering and panel without edge with 0 trades.
- Check `Fills execute at the open of their own bar` is in `passed=true`:
each declared fill is the open of its own bar.
- Check `Future mutation changes no input` is in
`passed=true`: Future mutation does not change any input.

The control exposes these two results in both `engine.{fills_ok, lookahead_ok}` and
`checks`, with the aforementioned labels. Both are required; if either is missing, D1 is
`blocked`, not `pass`.

**Decision:** applies in this order:

- `blocked`: missing JSON, `passed`, `real_autopsy_interpretable`, `engine` or
any of the checks mentioned.
- `fail`: all fields are there, but some check is false.
- `pass`: All checks are true.

An `fail` leaves the global state at `invalid_control`; D2–D5 are not used to assert
anything about the edge. Repeating the control with another seed to “make it pass” is
not authorized.

### D2 — Accounting and cost attribution

**Question:** Is the reported net internally consistent and are costs fully attributed,
or does the loss include a sum, sign, or unit error?

**Source:** payload base; for stress, delay and funding performed, their `performance`
aggregates are used. Only its fields are read; the strategy is not recalculated.

**Mandatory checks:**

The accounting identity is unique:

```text
neto = bruto - fees - slippage + funding
costes = fees + slippage - funding
```

- Base, added:** `performance.base.trades.{gross_usd, fees_usd,
slippage_usd, funding_usd, net_usd}` must close with tolerance of **0.01 USD**.
- Base, windows:** for each `windows[i]` there must be `gross_usd`,
`fees_usd`, `slippage_usd`, `funding_usd` and `net_usd`, and the identity must close
with the same tolerance.
- Base, trades:** the sum of `trades[].{gross_usd, fees_usd, slippage_usd,
funding_usd, net_usd}` must match the base aggregate, and its count must match
`summary.trades` and `performance.base.trades.count`.
- Base, sum of windows:** the sum of `windows[].{trades, net_usd}` must
match `summary.{trades, net_usd}` within tolerance; a window with `error` does not add
silently.
- Stress, delay and funding:** Identity is only required in the aggregate of
`performance.<modo>.trades`, because those modes do not expose `windows[]` or
`trades[]`. Its lack of disaggregation is not a failure of D2.
- The four components must be present and with an explicit sign; the funding
Negative is a cost and positive is a rebuttal, it is not added twice.
- The breakdown is reported: gross, fees, slippage, funding, net and
net/costs. A difference is reported as `accounting_mismatch`, with the exact cell.

**Decision:** applies in this order:

- `blocked`: any of the required base fields are missing (`summary`,
`performance.base`, `windows[]`, `trades[]` or their amounts), or the
`performance.{stress, delay_2_bars, realized_funding}.trades` aggregate that D2 must
reconcile is missing.
- `fail`: the fields are there, but some required identity does not close within the
tolerance; `accounting_mismatch` is recorded with the exact cell.
- `pass`: all required identities close.

An `fail` leaves the global state at `invalid_accounting`; The autopsy does not issue an
edge verdict until the report is corrected, and the correction cannot be a new variant:
it must be a correction of the artifact or a new pre-registration.

### D3 — Kill and horizon

**Question:** Did the kill hide a strategy that would have been positive, or did it just
cut a loss that was already negative?

**Source:** base run with kill and diagnosis without kill **already existing**. A new
`--no-kill` is not running.

**Mandatory metrics:**

- Base: `summary.active_windows`, `summary.active_days`, `summary.active_end`,
`meta.plan.active_windows`, `meta.plan.active_end`, `summary.net_usd`,
`summary.net_return`, `summary.trades`, `summary.max_drawdown`, and `kill.{passed,
checks, reasons}`. `summary.active_end` is an **active kill date**, not a kill
timestamp; the payload does not save a kill timestamp.
- Base, windows: `windows[].{killed, trades, net_usd, max_drawdown_usd}`; HE
reports in which windows `killed` was activated.
- No kill: `summary.{active_windows, active_days, active_end, net_usd,
net_return, trades, max_drawdown}`, `kill.{passed, checks, reasons}`, and
`null.{random_pairs, random_all}.{p_value, sharpe_p_value}`, marked as exploratory
and with `reps`.
- Base difference → without kill and explanation of whether the kill changed the sign, only
the size or the horizon.

**Decision:** is applied in this order and a single tag is registered:

- `blocked`: any of the required fields from D3 are missing:
`base.summary.{active_windows, active_days, active_end, net_usd, net_return, trades,
max_drawdown}`, `base.meta.plan.{active_windows, active_end}`, `base.kill.{passed,
checks, reasons}`, `base.windows[].{killed, trades, net_usd, max_drawdown_usd}`,
`nokill.summary.{active_windows, active_days, active_end, net_usd, net_return, trades,
max_drawdown}`, `nokill.kill.{passed, checks, reasons}` or `nokill.null.{random_pairs,
random_all}.{p_value, sharpe_p_value, reps}`. A new diagnosis is not generated.
- `kill_sensitive`: `base.summary.net_usd <= 0` **and**
`nokill.summary.net_usd > 0`. Removing the kill changes the sign from non-positive to
positive. It is recorded as sensitivity; The non-kill variant is **not promoted nor used
as an edge.
- `kill_not_primary`: any other combination of signs with complete data:
base ≤0 and no kill ≤0; base >0 and no kill ≤0; or base >0 and no kill >0. In these
cases the kill does not convert a loss into a profit. The motif distinguishes the
specific combination.

Neither a magnitude difference nor a percentile of the null is used to change between
`kill_not_primary` and `kill_sensitive`: the label is only by the sign of the nets. The
significance is decided in D5, not here.

### D4 — Selection, sample and power

**Question:** Does the sample and pick allow us to distinguish an edge, or did the
walk-forward measure an unstable selection with very few windows and trades?

**Source:** IS stability and base walk-forward windows.

**Mandatory metrics:**

- Different pairs that happened at least once (`persistence_summary.passed`),
ratio per window in `persistence[].fraction`, maximum of that ratio and Jaccard between
non-empty windows. `persistence[].fraction` uses the denominator `persistence[].tested`
(windows in which the pair was tested), not 41; `windows` and `tested` are always
reported to avoid mixing denominators. Maximum persistence is calculated only on pairs
with `tested >= 2`: a single observation does not count as persistence.
- Windows with selection in the stability walk-forward
(`wf_power.windows = 11`), planned windows (`planned_windows = 41`), and actually active
windows of the base run (`summary.active_windows`). The three are not confused:
`wf_power.windows` feeds the power curve, it is not the number of active windows of the
walk-forward.
- Minimum detectable annualized Sharpe at 80% power
(`wf_power.min_sharpe_80`), its iid margin (`wf_power.ci_half_width`), the planned value
(`wf_power.planned.min_sharpe_80`) and the observed result. `ci_half_width` is not
presented as a bootstrap IC: it is not.
- Relationship between the minimum detectable and the observed result; is not recalculated
a new power curve.

**Decision:** applies in this order:

- `blocked`: missing `persistence_summary.passed`, `persistence[]` with
`{pair, windows, tested, fraction}`, `jaccard`, `wf_power.{windows, planned_windows,
min_sharpe_80, ci_half_width, planned.min_sharpe_80}`, `summary.{active_windows,
active_days}` or `performance.base.trades.count`. There is no new stability.
- `selection_unstable`: there is no pair with `tested >= 2` and
`fraction >= 0,30`; that is, the maximum eligible persistence is <0.30 or does not
exist. Not a single observation is counted as persistence.
- `sample_insufficient`: an eligible pair exists with `fraction >= 0,30`, but
the base run has `summary.active_days < 60` or `performance.base.trades.count < 40`,
which are the kill sample minimums already pre-registered.
- `selection_stable`: an eligible pair exists with `fraction >= 0,30` and the base
has `summary.active_days >= 60` and `performance.base.trades.count >= 40`. This tag does
not imply edge.

If `selection_unstable` and `sample_insufficient` are met, `selection_unstable` is
recorded and the second condition is recorded in the reason.

### D5 — Null, costs and statistical robustness

**Question:** Does the primary result outperform the nulls and survive costs, slippage,
delay and funding, or is the negative robust?

**Source:** base, stress, delay, funding with its declared coverage, integrated null,
bootstrap and BTC of the base payload. The saved values ​​are read; no repetitions are
added.

**Mandatory metrics:**

- `performance.base.trades.net_usd`, `performance.stress.trades.net_usd`,
`performance.delay_2_bars.trades.net_usd` and its `sharpe`; the cost fields are those of
D2. D5 does not repeat the accounting identity, it consumes the result of D2.
- `null.{random_pairs, random_all}.{p_value, sharpe_p_value}` and `reps` on the
same active horizon; `bootstrap.{sharpe_low, return_low, reps}`.
- `funding.{coverage, actual_events, events, realized_net_usd,
realized_delta_usd, break_even_8h_bps}`. A coverage of 0 is not “realized funding
available.”
- `benchmark.{label, start, end, total_return, sharpe, max_drawdown, net_usd}`
in the same section.
- `kill.{passed, checks}` and `summary.{active_days, trades, max_drawdown}`.

**Decision:** applies in this order:

- `blocked`: `performance.{base, stress, delay_2_bars}.trades.net_usd` is missing,
`null.*.{p_value, sharpe_p_value}`, `bootstrap.{sharpe_low, return_low}`,
`funding.{coverage, actual_events, realized_net_usd}`, `kill.{passed, checks}`,
`benchmark.*` or `summary.{active_days, trades, max_drawdown}`. It is not completed with
a new run.
- `no_edge`: `performance.base.trades.net_usd <= 0`, or
`performance.stress.trades.net_usd <= 0`, or `performance.delay_2_bars.trades.net_usd <=
0`. A result that disappears with either robustness is not edge, even if the base column
is positive.
- `edge_candidate`: only if **all** of these conditions are met:
1. 1. D1 and D2 are in `pass`.
2. 2. `performance.base.trades.net_usd > 0`,
`performance.stress.trades.net_usd > 0` and `performance.delay_2_bars.trades.net_usd >
0`.
3. 3. `null.random_pairs.p_value < 0,05`, `null.random_pairs.sharpe_p_value <
0.05`, `null.random_all.p_value < 0.05` y `null.random_all.sharpe_p_value < 0.05`.
4. 4. `bootstrap.sharpe_low > 0` and `bootstrap.return_low > 0`.
5. 5. `funding.coverage > 0`, `funding.actual_events > 0` and
`funding.realized_net_usd > 0`; with coverage 0 there is no funding made and the label
is not used.
6. 6. `kill.passed = true` with all its `checks[].passed = true`, and D4 is
`selection_stable`.
- `inconclusive`: base, stress and delay are > 0, but at least one fails
of conditions 3–6. It is not promoted or presented as edge.

`edge_candidate` does not authorize a new variant: it requires a separate prospective
pre-registration and does not change the gate or paper mode.

**Closing rule:** the autopsy verdict is D5, conditioned by D1/D2. D3 and D4 explain the
result; They can't change it. The most favorable label among diagnoses is not chosen.

## 5. Mandatory departure table

The autopsy report should include exactly this table, with one row per diagnosis and one
terminal decision:

| ID | Diagnosis | State | Evidence | Decision | Reason |
|---|---|---|---|---|---|
| D1 | Machine control and causality | `pass` / `fail` / `blocked` | control | | |
| D2 | Accounting and costs | `pass` / `fail` / `blocked` | base + variants | | |
| D3 | Kill and horizon | `kill_not_primary` / `kill_sensitive` / `blocked` | base + no kill | | |
| D4 | Selection, sample and power | `selection_stable` / `selection_unstable` / `sample_insufficient` / `blocked` | stability + base | | |
| D5 | Null, costs and robustness | `no_edge` / `inconclusive` / `edge_candidate` / `blocked` | base + null + bootstrap | | |

Allowed global states (single vocabulary):

- `invalid_protocol`: a new variant was run, a rule was edited later
to see results or an `blocked` was replaced with a made-up value.
- `invalid_input`: An entry is missing, its hash is not verified, or the copy was lost.
- `invalid_control`: D1 fails with full data.
- `invalid_accounting`: D2 fails with full data.
- `incomplete`: D3, D4 or D5 blocked; there is no edge conclusion.
- `closed_no_edge`: D1/D2 pass, D3–D5 are complete and D5 concludes `no_edge`.
- `closed_inconclusive`: D1/D2 pass, D3–D5 are complete and D5 concludes
`inconclusive`.
- `closed_edge_candidate`: D1/D2 pass, D3–D5 are complete and D5 concludes
`edge_candidate`; It is not a promotion or authorization to run variants.

Single precedence, top to bottom:

| Order | Condition | State |
|---:|---|---|
| 1 | new variant, rules edition or invented `blocked` | `invalid_protocol` |
| 2 | missing input, different hash or lost copy | `invalid_input` |
| 3 | D1 `fail` | `invalid_control` |
| 4 | D2 `fail` | `invalid_accounting` |
| 5 | D3, D4 or D5 `blocked` | `incomplete` |
| 6 | D1/D2 `pass` and D5 `no_edge` | `closed_no_edge` |
| 7 | D1/D2 `pass` and D5 `inconclusive` | `closed_inconclusive` |
| 8 | D1/D2 `pass` and D5 `edge_candidate` | `closed_edge_candidate` |

An `closed_*` requires that D3, D4, and D5 have a different label than `blocked`. If D3
is locked and D5 says `no_edge`, the global state is `incomplete`, not `closed_no_edge`.

## 6. File rule

### 6.1 Identity and route

- `autopsy_id`: `autopsy-walkforward-okx-perp-41w-2026-11-29`.
- File: `docs/evidence/autopsies/autopsy-walkforward-okx-perp-41w-2026-11-29/`.
- The directory is created only once and is not renamed. If you need a
correction, `...-v2` is created and the previous one is linked; the `v1` is not edited.
- The `autopsy_id` is not reused for another run or for other evidence.
- External Sealing:** This document cannot contain its own SHA-256 without
circularity. It is sealed by copying it to `preregistration.md` and recording its hash
to `manifest.json`; until then it is closed content, not a sealed file. An edit before
sealing requires an `v2`; after sealing, the copy is immutable.

### 6.2 File content

```text
autopsy-walkforward-okx-perp-41w-2026-11-29/
  preregistration.md        # byte-for-byte copy of this document
  report.md                 # readable autopsy, with the D1–D5 table
  diagnostics.json          # states, metrics and decision for each D
  manifest.json             # hashes, sizes, HEAD/provenance and state
  inputs/                   # copies of the section 2 artifacts
  checksums.sha256          # hashes of every file in the archive
```

- `inputs/` contains **byte-by-byte** copies of the section's JSON and Markdown
2. 2. No symbolic links are used or files are transformed.
- `manifest.json` must include: `version`, `autopsy_id`, `generated_at`,
`head_commit`, `worktree_dirty`, `input_provenance`, `control_code`, `mode: paper`,
`live_enabled: false`, `new_variants: false`, `trial_count: 0`, `input_provenance` is a
route map with there is no single `commit` invented. For control, `meta_commit` and
`meta_generated` are `null`, and `source` declare that it is synthetic and that its
reference is the hash of the JSON. For documents, `source` is `worktree`.
- `control_code` records the SHA-256 of the code that accompanies the control:
`src/pares/backtest/positive_control.py`, `src/pares/backtest/runner.py`,
`src/pares/backtest/walkforward.py`, `src/pares/backtest/costs.py` and
`src/pares/cli.py`. With the current copy they are
`624a52957b8986deb4577324373c983d2d3a73ac53f5dcdabf4bc4d4e46c532f`,
`4bb15d20f7ebd60de53818b53e588aea233c6000c72bef523067ea1d558cc74d`,
`1b5545f2339e9ba4692d12fd03f6f23b6857ddff1c3c46a508b69c7a797ed2a4`,
`bff8b2a5be1d0e7ea650afe9471175549c2e7f093d14574acf7ef378893465ad` and
`57b37711e13a42dff7847bacb957b49dad2974c78c6549056dbe077ce737f80e`. The control does not
declare `meta.commit`: these hashes are **code at file time**, not proof of what code
generated the JSON. If they are missing, `archive_complete=false` and D1 retain their
traceability only to the hash of the JSON and `engine`.
- `archive_complete` is `true` only if all inputs, outputs and copies
expected exist and `checksums.sha256` verifies. `interpretable` is `true` only for
`closed_*` states. An `invalid_*` or `incomplete` state is not interpretable even if the
file is preserved.
- `diagnostics.json` must include the five rows of the table, the values
numbers used, the decision and the reason. An `blocked` must name the missing field or
artifact; It is not filled with a new run.
- `checksums.sha256` uses paths relative to the file directory and covers
`preregistration.md`, `report.md`, `diagnostics.json`, `manifest.json` and `inputs/`.

### 6.3 Immutability and append-only

- File is **sealed** when `manifest.json` has an `status`
terminal of section 5 and its `preregistration_sha256` matches the copy
`preregistration.md`.
- `archive_complete=true` only if all expected inputs, outputs and copies
they exist and `checksums.sha256` verifies. An `invalid_input` cannot have
`archive_complete=true`: it is kept as a partial file, not a full file.
- `interpretable=true` only for `closed_*` states. The states
`invalid_input`, `invalid_control`, `invalid_accounting`, `invalid_protocol` and
- Closing does not mean that the result is favorable; an `incomplete` file
o `invalid_*` is retained for auditing, not deleted.
- No sealed files are overwritten. A later correction is made in
`...-v2` with `supersedes` and `superseded_by` in the manifests.
- The autopsy record `docs/evidence/autopsies/archive.jsonl` is
append-only. Each line contains `autopsy_id`, `closed_at`, `status`, `archive_complete`,
`interpretable`, `manifest_sha256`, `report_sha256`, `new_variants: false` and
`trial_count: 0`.
- This file is not written to `docs/evidence/runs.jsonl`: it is not a run
and should not alter the trials inventory. The existing total does not change.
- No credentials, personal data paths or secrets are saved in the
archive. The artifacts are made of paper.

### 6.4 What invalidates the file

The file is left in an inconclusive state and cannot be used as an autopsy if:

1. 1. An entry is missing, its SHA-256 does not match the table in section 2, or
lost the copy: `invalid_input`.
2. 2. A new variant was executed during the autopsy (walk-forward, control,
null, stability, or any alternative flag/seed): `invalid_protocol`.
3. 3. A decision rule, threshold, or diagnostic list was edited after
to see the results: `invalid_protocol`.
4. 4. An `blocked` was replaced with a made-up value or a new run:
`invalid_protocol`.
5. 5. D1 fails: `invalid_control`. D2 fails: `invalid_accounting`.

In those cases, the file is kept with that status and a new pre-registration is opened;
`autopsy_id` itself is not “fixed”.

## 7. Amendments and reproduction

This pre-registration is closed: it does not admit amendments that change the five
diagnoses, their sources, their thresholds or their decisions. Any change requires a new
document with another `autopsy_id`, written before looking at the new evidence. A later
amendment to choose a subset of windows, a more favorable null, or a no-kill variant is
not supported.

The playback allowed is **read**: verify hashes, open the JSON and repeat the D2 sums
over the same bytes. Not allowed:

```text
pares walkforward ...          # no flags, no seed
pares stability ...            # no new grid
pares positive-control ...     # the control is not repeated
```

It is also not allowed to change `config/`, the universe, the costs, the gate, the kill,
the seed, the number of repetitions or the OOS window to “see if it improves”. That run
would be another question and another pre-registration.

## 8. Known limits of this autopsy

- It is not a blind pre-registration: the base result has already been observed and is in the
artifacts. Freeze reading, not collecting.
- The diagnosis without kill is exploratory and has few repetitions; D3 does not
Treated as confirmation.
- `funding.coverage = 0.0` and `funding.actual_events = 0` in the base and in the without
kill: **there is no funding data made** in these artifacts. D5 cannot treat it as
available; the net uses the conservative model and the label `edge_candidate` is left
out by condition 5.
- The universe is the 23 surviving symbols of the lake, not a universe
full point-in-time.
- The autopsy does not turn an `no_edge` into proof that the market is
efficient nor that any pairing strategy can work. It just says what this evidence
concludes with this design.
- This document does not change the gate, the universe or the strategy; does not send
orders and does not activate `live_enabled`.

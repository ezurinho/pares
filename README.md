# Pares

Statistical arbitrage on crypto pairs. Paper only: there is no real execution
path in this repository, and `live_enabled` cannot be turned on without explicit
out-of-band approval.

The project is under construction. Today it has **Phase 1** (data), the read-only
dashboard, **window-based pair selection** and a first **OOS walk-forward** with
costs, funding and a null benchmark. The initial run shows no edge; the details
are in [docs/studies/walkforward_okx_perp_2023-01-01_41w.md](docs/studies/walkforward_okx_perp_2023-01-01_41w.md).

## What it does today

- Downloads 1 h spot and perp candles from OKX, plus a second source (Gate) for
  BTC as a cross-venue price control, with idempotent resume.
- Stores everything in an immutable Parquet lake (`data/lake/...`) with atomic
  writes and deduplication by `open_ts`.
- Runs a quality gate: coverage, gaps, duplicates, flat bars, grid alignment,
  *funding* (one missed settlement is tolerated) and cross-venue divergence.
  Outliers are measured and reported, but they do not block admission.
- Serves a local dashboard at `127.0.0.1:8088` with prices, funding, cross-venue
  basis and the state of every series.
- Draws the **pair network**: daily-return correlation across the 23 symbols,
  computed from the lake, with a ranking of the most coupled pairs.
- Serves the **pair selection** panel: funnel, table with β, β_TLS, q,
  half-life, ADF/KPSS and flags, and a report selector by window. It reads the
  screening JSON through `/api/screen`; if no run is stored, it says so.
- Next (planned): a **second independent OOS window** with the selection
  frozen and costs applied, plus a cross-window selection overlap table. The
  stability screen is in-sample only and says so in its report.
- Shows a **Saved reports** panel from `/api/reports`: how many saved reports
  have a verified manifest, how many are missing one, how many do not match and
  how many are legacy reports without provenance, with kind and trials per row.
  It reuses the evidence inventory and `manifest_status`, so the panel cannot
  disagree with `pares evidence inventory --check`.
- Selects pairs per window with the Phase 2 pipeline: daily-correlation
  pre-filter, Engle-Granger, OU fit with half-life, ADF/KPSS confirmation of the
  spread, a check of `β_OLS` against `β_TLS` and Benjamini-Hochberg correction
  across every pair evaluated. It writes a JSON with every pair and every stage
  to `data/reports/`.
- Filters each window's universe with the design rule: OKX `instruments`
  snapshot (`listTime`, tick, lot, `ctVal`), listing ≥365 d, 30 d perp ADV
  ≥25M USD and spot+perp available. The report includes the universe used and
  the reason for every exclusion.

No invented data: if a series does not exist, the dashboard says so.

![Pair network from the dashboard](docs/network.png)

*23 symbols and 54 links over 90 days, with the ranking of the most coupled
pairs.*

The screenshot is regenerated with `make screenshot`, with the dashboard
running; the first run downloads a headless Chromium (~280 MB) outside the
project.

## Getting started

Requires Python 3.12 or 3.13 and [uv](https://docs.astral.sh/uv/):

```bash
curl -LsSf https://astral.sh/uv/install.sh | sh
```

```bash
uv sync --extra dev                 # dependencies
uv run pares backfill --from 2023-01-01 --timeframe 1h
uv run pares verify-data
uv run pares instruments            # instruments snapshot for the filter
uv run pares screen --from 2023-01-01 --days 180
uv run pares serve                  # http://127.0.0.1:8088
uv run pytest
uv run ruff check .                  # the lint gate
```

`screen` applies the universe filter by default; `--no-universe-filter` runs
without it for diagnosis and `--snapshot` picks a specific snapshot. `pares
instruments --venue gate` stores the second snapshot (Gate does not publish
`listTime`; it is used for tick/lot/ctVal).

`make test`, `make lint`, `make verify`, `make screen` and `make serve` do the
same. The lint gate (ruff) is bug-focused: syntax errors, undefined names,
unused imports and bugbear patterns; formatting rules stay out on purpose. If `uv`
is not on `PATH`, the Makefile uses `./.tools/uv` when it exists.

`backfill` is resumable: it can be stopped and restarted without duplicating or
losing downloaded data. `--symbols BTC,ETH` limits the universe; `--venue gate`
changes the source.

### Nightly run

`deploy/systemd/` ships a user timer that refreshes the lake and runs the gate
again every night. It is what keeps the dashboard current without intervention:

```bash
mkdir -p ~/.config/systemd/user
cp deploy/systemd/pares-nightly.* ~/.config/systemd/user/
systemctl --user daemon-reload
systemctl --user enable --now pares-nightly.timer
systemctl --user list-timers pares-nightly.timer
```

The lake and reports live in `data/`, outside git: a clean clone starts with an
empty lake and fills it with `backfill`.

## Design

```
config/         settings, universe (23 symbols), costs, strategy
src/pares/
  venues/       OKX and Gate: limits, pagination, parsing
  lake/         atomic writer, range reader
  quality/      admission gate and report
  api/          read-only API for the dashboard
  evidence.py   inventory, freeze, hashes and run registry
  shadow.py     prospective cohorts and paper settlement
  backtest/positive_control.py  synthetic engine control
web/            build-free dashboard: HTML, CSS and native JS + uPlot
docs/evidence/  active freeze, historical archive and runs.jsonl
data/           lake, reports and ledger (outside git)
```

System rules, fixed in `config/strategy.yaml`:

| Rule | Value |
| --- | --- |
| Entry | `\|z\| ≥ 2.0` |
| Exit | `\|z\| ≤ 0.5` |
| Stop | `\|z\| ≥ 3.5` |
| Time-stop | 7 days |
| Simultaneous pairs | 5 |
| Drawdown kill | 1,000 USD (5 % of 20,000) |
| Statistical gate | Hurst off · HL ≤ 5 d (cap 8 d) · EG A→B · divergent β excluded ([detail](docs/decisions/gate-2026-11-28.md)) |
| Universe | listing ≥365 d · 30 d ADV ≥25M USD · spot+perp ([detail](docs/roadmap.md#3-universe-by-liquidity-and-listing)) |

Neutrality is dollar-neutral; beta is estimated on the IS window and frozen for
the OOS. Costs include maker/taker fees, slippage, funding and borrow
(`config/costs.yaml`).

## Roadmap

The follow-up ideas are ordered by value in [docs/roadmap.md](docs/roadmap.md),
from the walk-forward with costs to the selection panel on the dashboard. The
rest of the list is still a proposal; #1, #4 and #5 already have a first run and
#12 is closed.

## Studies

> Research records are frozen evidence: the pre-registrations, decision notes and
> studies below are preserved verbatim, including their original language,
> because their content hashes are part of the audit trail. The public README,
> roadmap, dashboard and repository metadata are in English.
>
> Commit identifiers cited inside these records are pre-rewrite identifiers.
> They are not part of any current branch; the frozen files and their trees are
> unchanged.

- [Stability 2026-11-29 (5 d gate and current universe)](docs/studies/stability-2026-11-29.md):
  41 IS windows with the listing/ADV filter per window, persistence, Jaccard,
  sensitivity, a common-factor null and power. The current run leaves 54
  distinct pairs, none in ≥30 % of the windows, 29/41 empty and 148/202 tested
  pairs that never passed; the JSON is in
  `data/reports/stability_okx_perp_2023-01-01_41w_universe.json`.
- [Earlier stability study (pre-universe, with errata)](docs/studies/stability-2026-11-28-errata.md):
  a historical run with 15 fixed symbols and HL ≤30 d; the original is kept for
  the pre-registration and the errata explains why it does not decide
  persistence.
- [Stability rerun 2026-11-29](docs/decisions/stability-rerun-2026-11-29.md):
  scope of the run with the 5 d gate, the negative result and its relation to
  the autopsy pre-registration.
- [Basis and funding carry 2026-11-29](docs/decisions/basis-carry-2026-11-29.md):
  a separate evaluation; the unconditional rule and daily tails do not cover
  costs and funding coverage is short, so the carry line remains prospective,
  paper, pre-registered and inactive with its
  [own pre-registration](docs/preregistration-basis-carry.md).
- [Basis in tails and dislocations 2026-11-29](docs/studies/basis-tails-2026-11-29.md):
  a separate diagnosis; daily tails do not pay 34 bp and hourly dislocations
  with a fixed exit are not a robust rule. A band exit leaves a positive
  aggregate median in the holdout, but the paired per-entry contrast shows no
  typical improvement, relies on very few high-side events (the fixed 50/8 has
  the same with a better median) and the low side has no cushion; it remains
  post-hoc and is not confirmation. The execution review does not confirm the
  4 bp floor: the spot leg is much thinner than the perp leg, a large share of
  events has a tick larger than a fill, and slippage with per-leg ADV grows with
  size; with the trailing proxy, most events would not have passed the ADV
  filter. The numbers are in the study. **It is not pre-registered: the line is
  closed as an operable hypothesis and remains negative evidence; 75/8 remains
  a re-opening reference conditional on execution data.** It is not mixed with
  carry.
- [Closed pre-registration of the walk-forward autopsy](docs/preregistration-autopsy.md):
  five read-only diagnostics on existing evidence, decision rules and an
  archive rule. It does not authorize new variants.

## Engine positive control

Before interpreting the real walk-forward, the engine must recover an edge we
know is there. The control builds a deterministic synthetic panel with a
cointegrated A–B pair (β=1, half-life 2 d), sends it through the **same screen**
and simulates it with the **same engine and costs**:

```bash
pares positive-control
```

The panel crosses the real pipeline, not a copy: instruments snapshot, universe
rules, `prepare_windows`, `daily_closes`, screen, `load_market` and the same
engine with kill enabled. By default it uses the real plan of 41 windows × 30 d
OOS, with 180 d IS and a 30 d step; `pares walkforward` also passes its effective
plan, its market and its `--kill/--no-kill` state, and the control runs
`run_study` with base, stress, delay and bootstrap. `--seed` repeats it with
another seed and `--no-save` avoids writing the JSON. The standalone command
uses the full plan by default.

The control requires A–B to pass the gate in most windows (and no foreign pair
to appear in any shortlist), β and the half-life to be recovered, at least 10
trades, net above costs, the kill not to fire and the result to remain positive
under stressed slippage. It checks that every fill is the open of its own bar
(not the close of the signal) and mutates every bar after the last entry,
requiring that **no** entry changes timestamp or z. The panel without the
planted edge must not select A–B or produce trades. The JSON is written to
`data/reports/controls/` and does not enter the trial inventory. Plans that are
not the 41×30 perp reference are marked as **diagnostic** and are not presented
as a certified autopsy.

If the control fails, `pares walkforward` stops before reading the lake and the
real autopsy **is not interpreted**. When it passes, the control result is
stored inside the walk-forward payload (`positive_control`) and printed in the
“Synthetic positive control” section of the Markdown, so the real report is
auditable together with the OOS. The control does not read the lake, does not
touch the evidence registry and does not send orders.

## Clean evidence (paper)

The evidence package does not change the gate, the universe or the strategy:

```bash
pares evidence freeze          # pins YAML, code and docs/preregistration.md
pares evidence verify          # detects configuration or code changes
pares evidence inventory       # counts trials and provenance in data/reports/
pares evidence inventory --check  # read-only drift gate; exits 1 on disagreement

# open a new cohort at the frontier, before the first OOS close
pares evidence shadow open --from "<cutoff-date>"
pares evidence shadow settle   # settles only after the window has closed
pares evidence shadow book     # prospective runs and rehearsals, separated
```

`inventory --check` computes the same inventory without writing `trials.json`
or `trials.md`, so it can run on a clean tree; it exits 1 when the registry and
the reports disagree.

`freeze` writes `docs/evidence/freeze.json` and a historical file in
`docs/evidence/freezes/`. Shadow requires the freeze to predate the OOS start
and no observed OOS bar at open; a past window can only be rehearsed with
`--allow-complete`, is marked as `rehearsal` and does not enter prospective
totals. Every new report stores hashes of the configuration, code, lake files
and pre-registration, and is recorded in the append-only
`docs/evidence/runs.jsonl` registry. Old reports without those hashes are shown
as having no provenance and are not filled in retroactively. Everything remains
in `paper`: there is no real order path.

Every walk-forward report also writes a manifest next to the JSON
(`<report>.manifest.json`) with the git commit, the config and source hashes,
the data fingerprints, the command line, the timestamp and the report hash. It
is rebuilt from the run, never edited; a changed config or report changes the
manifest.
The sidecar is the authoritative copy: `pares evidence inventory --check`
recomputes each report hash and compares the report's `meta.evidence` against
its manifest, so an edited report, a stale sidecar, or a report that declares
provenance without one fails the check instead of being trusted.

Reports that predate the manifest are not left without a way out:
`pares evidence manifests --check` lists them and exits 1, and
`pares evidence manifests --write` writes the missing sidecars from each
report's own `meta.evidence`, then verifies. A legacy report with neither
evidence nor a sidecar is `absent`, not missing, and stays readable.

## Carry paper (pre-registered)

The spot/perp carry line has its own pre-registration and does not share the
pair walk-forward. The collector is low-cost: it reads only the local lake, does
not download data, does not open positions and does not send orders.

```bash
pares carry status
pares carry collect --dry-run          # computes without writing
pares carry collect                    # preflight when there is no activation
```

While `docs/evidence/carry-activation.json` does not exist, marks go to
`data/carry/preflight/marks.jsonl` and are diagnostic, not cohort observations.
Activation is written only by an explicit command with `--confirm`:

```bash
pares carry activate --first-data-ts 2026-12-07T00:00:00Z --confirm
```

That command has not been run: the cohort remains `preregistered`. Activation
requires a Monday 00:00 UTC, a clean checkout, a pre-registration with a stable
hash and at least one series with funding coverage ≥95 %. With activation,
official marks go to `data/carry/cohort/marks.jsonl`; a mark before
`first_data_ts` is rejected. Every mark stores `funding_expected` and
`funding_actual` as payment counts in the daily window; the realized rate is
kept separately in `funding_rate_sum`. It also includes `run_id`, `commit` and
hashes of the configuration and lake files used. Every run leaves a manifest in
`data/carry/<phase>/runs/` and an entry in `docs/evidence/runs.jsonl`; preflight
runs are marked as not pre-registered. Because activation requires a clean
checkout, that registry must be committed before activating. If a run found a
`coverage_gap` because the lake did not yet have a price, a later run with the
real data completes it and records a `revision`; a complete mark is not
overwritten.

## Verified source limits

Checked against the live API, not against the documentation:

- OKX: 300 candles per request, 20 req/2 s, *funding* for 3 months.
- Gate: 999 points per request on spot, *funding* for 180 days (it limits the
  age of `from`, not the width of the range), 2,000 points on futures.
- The *funding* interval is not fixed: there are 4 h and 8 h contracts, so it is
  inferred from the data.

## Scope

This is research, not an investment recommendation. The system stops at
`paper` until the OOS and a live run on the VPS validate it.

## License

MIT. See [LICENSE](LICENSE).

## Download for Windows

GitHub Releases carries `Pares-*-windows-x64.zip`, plus `SHA256SUMS.txt`. It is
an unsigned preview of the paper-only CLI. Windows SmartScreen can warn because
no trusted certificate is configured.

Unzip the release and run it from that folder:

```powershell
pares.exe --version
pares.exe serve
```

The zip carries `web/` and `config.default/`; the packaged build uses the
default when no `config/` exists. That makes a fresh download runnable without
a checkout; copy it to `config/` only when you want to edit the settings.

The Windows release starts the packaged dashboard on a loopback port and
requires both `/api/health` and `/` before uploading. It does not need a
populated lake and does not place a trade.

### Upgrade and rollback

`pares.exe` is stateless: configuration stays in `config/`, data in `data/`
and evidence in the paths `config/settings.yaml` names. A `config/` directory
always wins over the shipped `config.default/`. Replace the old `pares.exe`
with the new one and keep those folders; an upgrade never rewrites a user
configuration. Back up `config/` and `data/ledger/` before a release that
changes the configuration shape. To roll back, keep the previous `pares.exe`
(or download the previous release) and run it against the same folders; a newer
schema may not open in an older build, so restore the backup if the rollback
must read data written by the newer version.

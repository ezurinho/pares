# Pre-registration — prospective spot/perp carry

**ID:** `carry-spot-perp-okx-2026-11-29` **Status:** `preregistered`; closed for
reading, collector pending and **not activated**. There is no open cohort or
observations: `docs/evidence/carry-activation.json` does not exist yet. **Date:**
2026-11-29. **Mode:** paper, `live_enabled=false`. **Relation to the project:** separate
line from peer selection. It does not share capital, kill, ledger or pre-registration
with peer walk-forward. **Evaluation that justifies opening it:**
[decision](decisions/basis-carry-2026-11-29.md).

**Nature:** pre-registration **non-blind**. The 89-day stretch has already been observed
to decide if the line deserves to open; the rules are frozen for the future cohort and
are not presented as validation for that tranche. The funding threshold is derived from
the cost hurdle, not from a search over 89 days.

## Hypothesis

A simple rule that maintains long spot/short perp on contracts with persistent positive
funding, collecting the realized funding and paying taker costs, produces positive net
PnL in a 180-day prospective cohort. The null hypothesis is that the net PnL is ≤ 0
after costs and that the result is explained by the single-window funding regime.

Edge is not stated due to the descriptive exercise of the previous 89 days: that section
is diagnostic and is outside the cohort. Synthetic funding is not used.

## Why is it a separate line

The carry has two spot/perp legs, basis and funding exposures, and a financing risk
different from the statistical arbitrage between two perps. Mixing it with pair
selection would change the universe, the kill and the walk-forward reading. This line is
evaluated alone and does not promote anything to production.

## Data and coverage

- OKX spot and 1h perp prices; OKX funding carried out by contract.
- Hedge rule:** a position is only opened if in the last 30 days at
At least 95% of the expected contract payments are present and the interval (4 h or 8 h)
is known. If a payment is missed during the holding, the position is marked
`coverage_gap` and is closed at the next open; It is not interpolated or replaced by the
conservative rate.
- The historical section from 2026-08-31 to 2026-11-28 (23 series, 89 days) is
diagnostic and **not** used as OOS. Gate BTC (179 days) is just a check that the rate
exists in another source, not a second universe.
- The cohort starts on the first Monday 00:00 UTC with the collector running and
this frozen pre-registration. Previous dates are not filled in.

## Verifiable activation

The state changes from `preregistered` to `active` only when
`docs/evidence/carry-activation.json` exists with:

- `preregistration_sha256`: SHA-256 of this file before the first mark;
- `activated_at`, `commit`, `collector_run_id` y `first_data_ts`;
- `observations_before_activation: 0` and the list of series/intervals covered.

Any brand older than `first_data_ts` is not accepted. If the collector changes a rule,
this cohort is closed and a new pre-registration is opened; This file is not edited
after activating.

## Minimum collector contract

The collector must write at least one JSONL daily at 00:00 UTC with: `ts`, `symbol`,
`spot_close`, `perp_close`, `basis_bp`, `funding_expected`, Missing bars are marked;
Prices and funding are not interpolated. An `coverage_ok=false` prevents opening a
position and forces the next open to close if it already exists. The collector does not
execute commands or use credentials.

## Universo

In each weekly review, a symbol is eligible if:

1. 1. has spot and perp on OKX;
2. 2. listing ≥365 days and ADV 30 d of perp ≥25 M USD (same project rule);
3. 3. has ≥95% of expected funding payments in the last 30 days;
4. 4. the funding interval is 4 hours or 8 hours and is observed, not inferred from
default de `instruments`.

A maximum of 5 symbols are used. No dead symbols or a point-in-time universe that is not
in the lake is added.

## Signal and execution

Weekly review, Monday 00:00 UTC. For each eligible, the median of the last 7 days of
funding **normalized to 8 hours** is calculated:

`r_8h = rate × 8 / intervalo_h`.

Enter long spot / short perp on all 5 symbols with `mediana_7d(r_8h) > 0,0001` (1bp per
8h, ≈10.95% annualized) and higher median. If there are less than 5, less enters. Entry
is to the open of the next bar; never close the signal.

- Size: 2,000 USD per leg and symbol; maximum 5 symbols (10,000 USD spot and
10,000 USD perp, over 20,000 USD of equity). Dollar-neutral per symbol.
- Output: weekly review; exits if the median 7 d falls to ≤0 or after 30 days
of tenure, to the following open. If the 30 days expire before a review, it appears in
the first time bar after the expiration, at open.
- Basis Stop: marked at the daily close of 00:00 UTC; if the basis rises 100 bp
from the entry (the perp becomes more expensive compared to the spot), closes at the
open of the next bar. If the mark bar is missing, the price is not invented: the last
valid mark is used and the gap is reported. It is a fixed risk control, not a parameter
to optimize.
- Re-entry: after a basis stop, the symbol is out for 7 days and does not return
before the next weekly review. After a normal exit, you can return at the next checkup
if you comply with the signal.
- There is no price stop or discretionary time outside of those rules.

## Costs

- Fees taker: spot 10 bp per side; perp 5 sc per side; four fills per
operation (two-legged entry and exit).
- Slippage: linear model `alpha × notional / ADV`, with `alpha = 0,15`, floor
1 sc per fill and cap 50 sc per fill; stress ×2. They are the values ​​of
`config/costs.yaml` and are frozen on activation; If they change, the cohort is closed
and a new pre-registration is opened.
- Funding carried out with standard convention: the short perp charges a positive rate and
pay negative rate. Borrowing is not used (the spot leg is long) nor is capital financed.

## Metrics and decision

Net PnL, return on gross capital, captured funding, basis PnL, costs, MaxDD, coverage
per position and results per month are reported. `MaxDD` is daily mark-to-market at
00:00 UTC on $20,000 of gross capital. The decision is made after 180 days or 6 monthly
cohorts, whichever occurs later. If the marked drawdown reaches 5% on any day,
everything is closed at the next open, it is not reopened and the cohort ends as
`closed_maxdd` (failure).

**Mandatory controls**, with the same costs and timing, but **forcing the position** in
the 5 eligible even if their funding is ≤0 (the signal filter is the treatment that we
want to measure):

- carry equal-weight of the 5 eligible symbols with the highest ADV (without ranking of
funding);
- 100 random selections of 5 eligible, seed 7, reporting the
distribution of net PnL;
- 0% cash as a reference for uninvested capital.

The rule can only continue if the net PnL exceeds the 95th percentile of the 100 random
selections and is not lower than the carry equal-weight of the top 5 by ADV. A positive
result that does not pass these controls is a regime, not selection. Benchmarks are
always reported, even if the rule fails.

**Continue** only if all are met:

1. 1. Base net PnL > 0 and stressed slippage net PnL > 0;
2. 2. funding coverage ≥95% of the expected payments in the positions;
3. 3. MaxDD ≤5% of gross capital;
4. 4. at least 4 of 6 months with net positive PnL;
5. 5. no symbol concentrates >50% of the net PnL.
6. 6. exceeds the 95th percentile of the 100 random selections and is not lower than the
carry equal-weight of the 5 largest by ADV.

If either fails, the line is closed and documented. If there are <120 valid gap days,
the status is `incomplete`, not `continue`. It is not lengthened by results nor is the
threshold, universe or stop changed after looking at the cohort; one variant requires a
new pre-registration.

## Trials y archivo

A base specification and a slippage stress specification: **2 trials**. Random controls
are benchmarks, not strategy trials. There is no sweep of thresholds, seeds, windows or
symbols. The collector must save `run_id`, commit, configuration and data hashes,
coverage, and an entry in `docs/evidence/runs.jsonl` when it exists. This
pre-registration does not create a run or modify `runs.jsonl`.

## Limits

- 180-day cohort: it is an operational pilot, not a significance test
statistics; will not be reported as edge demonstrated.
- A single venue (OKX) and funding carried out in 4/8 hours; Gate BTC is control, not
universo alternativo.
- The universe is built with the symbols present in the lake; there is not
point-in-time reconstruction of listings and delists, so there is survival bias in
historical eligibility.
- Carry is sensitive to negative funding, basis and liquidity; the 100 bp stop
can be performed with slippage on a dislocation.
- Does not include borrowing, capital financing, large impact or
maker execution.
- There are no royal orders or credentials; everything remains on paper.

## Criterio de lectura

A positive result in 180 days only enables further observation or moving to a longer OOS
pre-registration; does not enable production. A negative result closes the line without
searching for the winning variant.

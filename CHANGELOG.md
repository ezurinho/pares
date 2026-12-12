# Changelog

## 0.2.42 - 2026-12-12

- feat: show the net result of each symbol for each leg

## 0.2.41 - 2026-12-12

- The walk-forward panel warns when a symbol breaks its prior worst window.
  It compares the newest window net with every earlier window for that symbol
  and names the current and prior values. A symbol that was absent from the
  newest window is not counted as zero. A browser test checks the warning.

## 0.2.40 - 2026-12-12

- Fix the frozen build version. The Windows executable reported 0.2.38 because its fallback string was not updated with the package. A test now compares that fallback with `pyproject.toml`, so a release cannot ship the old number again.

## 0.2.39 - 2026-12-12

- The walk-forward panel shows the best and worst symbols by net result, with win rate and leg count. It splits the symbols by rank, so a small report does not list the same symbol twice. A symbol win rate is a win count divided by its legs.

## 0.2.38 - 2026-12-12

- Show the worst drawdown of each symbol in the walk-forward table. Each pair trade splits its net result equally between its two legs, and a flat bar compares the depths. The table stays empty when the report has no trade legs.

## 0.2.37 - 2026-12-12

- Split the walk-forward cost bill by symbol: fees, slippage, funding, total cost and share. Each pair trade gives half of its bill to each leg. The table stays empty when the report has no trade legs, instead of inventing a split.

## 0.2.36 - 2026-12-12

- Show the walk-forward result at 1x and 5x fee and slippage on the same chart, with a Net 5x table column and CSV field. An old report without a cost bill stays empty instead of inventing a number.

## 0.2.35 - 2026-12-12

- The walk-forward panel has a table under the chart: one row per window with OOS dates, net, profit factor, trades and result. The browser test reads the table and its empty state.

## 0.2.34 - 2026-12-11

- Wait for the chart canvas to paint before the browser test reads its pixels; no gate changes.
- Export the walk-forward windows as CSV: window, in-sample, out-of-sample, net, profit factor and trades.
- Read the in-sample dates and the profit factor from the saved report; quote commas and quotes in the file.

## 0.2.30 - 2026-12-11

- Make the browser harness report ready before the first animation frame, so the empty state is testable too.

## 0.2.29 - 2026-12-11

- Test the walk-forward panel in a real headless browser: bars, running total and the empty state.
- Move the panel into `web/walkforward.js`, so the chart data and its test have one owner.

## 0.2.28 - 2026-12-11

- Add the walk-forward panel: one OOS net bar per saved window and a clear empty state.
- Read the newest saved study through `/api/walkforward`; never invent a window.

## 0.2.27 - 2026-12-11

- A basis row with a zero, NaN or infinite reference close is dropped. The chart keeps time and value aligned, and the API no longer returns invalid JSON.

## 0.2.26 - 2026-12-11

- A non-finite close is returned as null. One bad lake row no longer breaks `/api/series` with a 500.

## 0.2.25 - 2026-12-11

- `pares backfill --markets` rejects an empty list instead of doing nothing.

## 0.2.24 - 2026-12-11

- A duplicate timestamp in either venue frame now fails the pair comparison.
  Before, the merge could emit more rows than either side held, push the
  aligned ratio over 1 and let a pair with a missing bar look fully covered.
- Added a regression test for the duplicated frame.

## 0.2.23 - 2026-12-11

- Show the maker line in the dashboard footer and the CLI help.
- Use flat dashboard surfaces without shadows.

## 0.2.22 - 2026-12-11

- The cost report now covers the near-zero, 3x and 5x levels. The paper result
  stays negative at every level, so nothing is promoted.
- The walk-forward now runs the data-quality gate before any screen. It checks
  each series and the requested window, writes the report to `data/quality/`,
  and exits 1 when a series is short, gapped, duplicated or has no funding.
- A per-pair realized drawdown limit blocks a pair for the rest of the window
  after it loses its configured budget. The portfolio drawdown kill still runs.
- A BTC regime gate blocks a window when BTC is down more than 20% over 30 days.
  It uses only in-sample daily closes.
- Added an English strategy review with the current data audit and the honest
  OOS verdict: no edge after costs.

## 0.2.21 - 2026-12-09

- `serve --host` now takes a bare address. A URL, a scheme or `host:port`
  exits 2 and says to use `--port`, instead of printing a doubled URL or
  sending the user to `--allow-remote` for a loopback address.
- A public host that includes its own port is accepted.

## 0.2.20 - 2026-12-09

- Ships the zero-port rejection and the console check that prints the live
  series count and source.
- `backfill --max-symbols 0` was a silent no-op and a negative limit downloaded
  almost every symbol. A non-positive limit is now a usage error.

## 0.2.19 - 2026-12-09

- The screen universe summary prints in English (`included`, `listed ≥`)
  instead of Spanish.

## 0.2.18 - 2026-12-09

- An unsupported `--timeframe` is a usage error with the allowed list, not a
  rich traceback. `pares backfill --timeframe zero` exited 1 and printed the
  stack; it now exits 2.

## 0.2.17 - 2026-12-09

- A zero-length window is now a usage error. `screen --days 0`,
  `stability --days 0` and `walkforward --is-days 0` used to fall back to the
  configured length through `value or default`, so the run measured a window
  the caller never asked for.

## 0.2.16 - 2026-12-09

- Reject an unknown `--venue` in `backfill` with a usage error instead of a
  stack trace, using the same venue list as `instruments`.

## 0.2.14 - 2026-12-09

- Print the trial inventory and the quality report line in English; the
  Markdown report and the CLI table no longer mix Spanish headings.
- Keep reading the old Spanish report label in archived run logs.
- Teach the English gate the words this pass missed.

## 0.2.13 - 2026-12-08

- Keep `--allow-remote --host 0.0.0.0` usable: a wildcard bind accepts IP-literal Hosts and still rejects domain names.
- Pass the allowed host into `create_app` instead of reading process-global state, and reject a malformed Host with 403.

## 0.2.12 - 2026-12-08

- Reject a dashboard Host header that is neither loopback nor the address the operator bound, closing the DNS-rebinding path into the unauthenticated panel.

## 0.2.11 - 2026-12-08

- Draw the header mesh once and redraw the correlation graph only when its data or pointer changes, instead of repainting both canvases 60 times a second while idle.

## 0.2.10 - 2026-12-08

- Read the missing-data count and the empty candle window as sentences.

## 0.2.9 - 2026-12-08

- Replace the empty dashboard chrome with a readable data state and a retry.
- Keep the coverage, report and chart empty states honest.
- Fix the rail footer to show the venue, no-data and failed counts.

## 0.2.8 - 2026-12-08

- Translate the remaining CLI output and report labels to English.
- Keep the English gate on the CLI and report sources.


## Unreleased

- The coverage gate checks line (71%) and branch (52%) coverage separately.

## 0.2.7 - 2026-12-07

- The Windows zip carries `web/` and `config.default/`, and a packaged build
  uses the default when no `config/` exists. A fresh download can run
  `pares.exe serve` without a repository checkout, while an existing config is
  never overwritten.
- The release test now extracts the zip into an empty folder and checks the
  dashboard there, and the bare exe is no longer published on its own.

## 0.2.6 - 2026-12-06

- Finish the English CLI text and generated stability report.
- Every entry point accepts `--version` and prints the packaged version.

## 0.2.5 - 2026-12-06

- Make the carry CLI English and print the version from the installed package.
- Keep the English refusal path and bind errors readable in narrow terminals.

## 0.2.4 - 2026-12-06

- Keep the dashboard on loopback and report a bind refusal without a traceback.
- Reject non-finite prices and funding, duplicate marks and settlements, a
  manifest that names other data, and a slippage floor above its cap.
- Pin the action set and check workflow hygiene in CI.

## 0.2.3 - 2026-12-06

- Read the package version from installed metadata when the package is not on
  the source path.

## 0.2.2 - 2026-12-06

- Package the dashboard from the repository root, normalize evidence paths on
  Windows and prove the packaged health endpoint before publishing.
- Keep the lockfile version in step with `pyproject.toml`.

## 0.2.1 - 2026-12-05

- Move past two audited advisories: pytest 9.0.3 and pyarrow 23.0.1.
- Add a mypy check for the clean domain/manifest subset and a pip-audit step.

## 0.2.0 - 2026-12-05

- A timezone-naive levels index is localized to UTC before the window slice,
  so a CSV/parquet index no longer crashes `slice_window`.
- The CLI median is the true median for an even count, not the upper middle.
- The adjacent Jaccard line comes from one tested helper.

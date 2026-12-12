# Pares

Pares is a statistical-arbitrage research tool for crypto pairs, written for people who want a reproducible data lake, a quality gate and a paper-only walk-forward instead of a trading bot.

Release [0.2.42](https://github.com/ezurinho/pares/releases/tag/v0.2.42) (2026-12-12) carries `pares.exe`, `Pares-0.2.42-windows-x64.zip`, `LICENSE`, `RELEASE_NOTES.txt` and `SHA256SUMS.txt`. The zip contains `pares.exe`, the dashboard assets, the default configuration and the license. Unzip it and run `pares.exe serve` from that folder; the dashboard uses the bundled `web/` and `config.default/`. It is unsigned, so SmartScreen may warn.

## Run from source

Requires Python 3.12 or 3.13 and [uv](https://docs.astral.sh/uv/).

```bash
uv sync --extra dev
uv run pares backfill --from 2023-01-01 --timeframe 1h
uv run pares verify-data
uv run pares instruments
uv run pares serve
```

The dashboard runs at `http://127.0.0.1:8088`. The walk-forward panel has a chart and a table with one row per window, so the exact net, profit factor and trade count stay readable. The chart and the table show the same windows at 1x cost and at 5x fee and slippage, so a fragile edge is visible before it is trusted. A second table splits fees, slippage, funding and total cost by symbol. Each pair trade gives half of its bill to each leg, so the panel shows which symbols carry the cost without a second cost model.
 The cost table shows the net result of each symbol for each leg. The walk-forward panel shows the best and worst symbols by net result, with win rate and leg count. Each leg carries half of its pair result. The panel also warns when a symbol breaks its prior worst window: it checks the newest window against every earlier window and names both values. The server rejects a Host header that is not loopback unless the address is allowed by `--allow-remote`; a wildcard bind accepts IP-literal hosts but not domain names. A reverse proxy that keeps its own domain in Host needs `--public-host`. `uv run pytest` runs the test suite and `uv run ruff check .` runs the lint gate. `uv run pares --help` lists the `backfill`, `verify-data`, `instruments`, `screen`, `stability`, `walkforward`, `positive-control`, `serve`, `evidence` and `carry` commands. `uv run pares --version` prints the release version.

`positive-control` accepts `--beta`, `--half-life`, `--is-days`, `--kill`, `--no-kill`, `--oos-days`, `--seed`, `--spread-sd`, `--step-days` and `--windows`. `stability` accepts `--grid`, `--no-grid`, `--null-reps`, `--output`, `--placebo-reps`, `--power-pair`, `--power-reps`, `--report`, `--seed`, `--step` and `--windows`. `walkforward` adds `--bootstrap-block-days`, `--bootstrap-reps`, `--cost-scale`, `--is-days`, `--kill`, `--no-kill`, `--null-reps`, `--oos-days`, `--report`, `--seed`, `--step-days`, `--subuniverse` and `--windows`.

`backfill` is resumable. The lake and reports live in `data/`, outside git, so a clean checkout starts empty. `uv run pares screen --from 2023-01-01 --days 180` writes a screening report; `--no-universe-filter` runs without the liquidity filter for diagnosis.

## Remove it

Stop the process and delete the extracted folder. The `data/` lake and any `config/` you created live there; there is no installer or service to remove.

## What it does not do

- It is paper-only. There is no live order path, and `live_enabled` cannot be turned on without explicit out-of-band approval.
- It does not claim an edge. The published walk-forward shows none, and the stability screen is in-sample only. See [the strategy review](docs/studies/strategy-review-2026-12-09.md).
- It does not invent missing data. A missing series is shown as missing, not filled with a synthetic price. The walk-forward gate fails closed when the lake does not cover the requested window; the current checkout has one day of spot bars and no perp or funding data.
- It does not provide investment advice.

The strategy rules, costs and universe are in `config/`; changing them changes the research result, not a live position.

## Flags

- `backfill`: `--timeframe`, `--from`, `--to`, `--markets`, `--symbols`, `--max-symbols`, `--funding`, `--no-funding`, `--venue`, `--config-dir`.
- `verify-data`: `--timeframe`, `--cross-venue`, `--no-cross-venue`, `--config-dir`.
- `instruments`: `--venue`, `--config-dir`.
- `screen`: `--from`, `--days`, `--market`, `--venue`, `--min-corr`, `--fdr-q`, `--min-obs`, `--symbols`, `--exclude`, `--snapshot`, `--universe-filter`, `--no-universe-filter`, `--top`, `--save`, `--no-save`, `--config-dir`.
- `serve`: `--host`, `--port`, `--config-dir`, `--allow-remote`, `--public-host`.

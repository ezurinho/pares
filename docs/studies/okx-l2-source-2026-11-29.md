# L2 source for all 43 events — coverage, cost and license

**Date:** 2026-11-29; **update:** 2026-11-30. **Mode:** paper, `live_enabled=false`.
**Status:** read-only survey; no market data was downloaded, no licenses were purchased,
and no orders were shipped. Public metadata from Kaiko and CoinAPI were queried. It is
not legal advice.

## Pregunta

Is there an OKX quotes or L2 source that covers the symbols and dates of the 43
execution events, at a cost and license compatible with the project's research paper?

The short answer is **yes for L2 and no for executability**. There is a free and covered
source – the OKX public history – but no L2 history files contain fills, queue, latency
or leg risk. The question of executability remains open for that reason, not because of
the lack of a book.

## Universo exacto

The 43 events are in `docs/evidence/basis-execution-2026-11-29.json`:

| Hecho | Valor |
|---|---:|
| Eventos | 43 |
| Symbols | 15 |
| Unique dates | 31 |
| Symbol/day pairs | 36 |
| Archivos esperados (spot + swap) | 72 |
| Rango | 2023-01-03 a 2026-10-31 |
| Events per year | 18 in 2023, 10 in 2025, 15 in 2026 |

Symbols: APT, ARB, ATOM, AVAX, DOGE, DOT, INJ, NEAR, OP, SEI, SOL, SUI, TIA, TRX and
XRP. Both legs, spot and SWAP, are needed in the input timestamp.

## Main source: OKX public history

`GET https://www.okx.com/api/v5/public/market-data-history`

| Atributo | Detalle |
|---|---|
| Module | `4`: order book of 400 levels; `5`: 5000 levels from 2025-11-01 |
| Type | `SPOT` and `SWAP`; `dateAggrType=daily`; book timestamps in UTC |
| Format | `.tar.gz` with NDJSON; snapshots + updates L2 |
| Coverage | The commercial page announces L2 from March 2023; previous run verified 72/72 files, including events from January 2023 |
| Publication | T+3 for order book; backfill is still in progress |
| Query limit | 10 days per request in daily aggregation |
| Rate limit | 5 requests for 2 seconds; rule per IP |
| Authentication | None; public endpoint, without API key |
| Cost | **$0**; the previous run measured 9,297.94 MB and 72 files |
| Weather | 10–15 minutes for all 72 files, depending on previous run |

**Empirical coverage.** The book probe has already downloaded 72/72 files for the 36
symbol/day pairs and measured 43/43 events; 0 `stale`, 0 `invalid` and 0 `crossed`. That
includes the 2023 dates, even though the business page says "from March 2023." The
difference suggests that the page limit is not uniform per instrument or that the
backfill already incorporated earlier dates. For a new run you must revalidate the
endpoint listing, not assume the commercial date.

**Cadence.** Old files bring snapshots every 60 s; those of 2026, every 900 seconds. The
probe rebuilds the workbook with the last snapshot ≤ entry and the updates up to the
entry; the median age is 59,994 ms and the p75 is 899,991 ms. Updates arrive in
milliseconds, but the initial snapshot may be old. In 2026 there is the 5000 level
module, which improves the depth; in 2023–2025 the all-time high is 400 levels.

**License.** OKX Historical Data Terms (updated 2023-10-26) grant a limited, revocable,
non-exclusive, free license **for personal use only**. They expressly include use to
develop your own trading strategy and define commercial use as redistribution or
sublicensing to users or partners. The current API Agreement (2026-03-26), section 9.4,
is narrower: it limits the data to personal, non-commercial, trading and account
management use; prohibits reselling, redistributing, publishing, displaying or making
the data available to third parties; prohibits building a competing data product and
training models for commercialization; and clarifies that the same restrictions apply to
public endpoints. It also prohibits automated scraping beyond personal need.

For this project, the conservative reading is that the internal paper **could** fit into
the historical license for personal use, but the current API Agreement does not mention
research or backtesting and adds that the data not be published. It is not an automatic
authorization: it must be confirmed with OKX. Raw files should not be committed or
published. If the repository or results become public or commercial, written permission
must be sought from OKX before redistributing data or derivatives that reproduce the
book.

**Conclusion.** It is a **viable, free and covered** source for spread, depth and
book-walk of the 43 events. It is not a source of fills.

## Alternativas: cobertura

| Source | Dates and channels | Symbols | Granularity | Verdict |
|---|---|---|---|---|
| **Historical OKX** | 43/43 verified; 2023-01-03 to 2026-10-31; 36 symbol/day pairs | 15/15 | L2 400 levels; 5000 in 2026; 60/900s | **Primary** |
| **Tardis.dev** | Spot since 2019-03-30, all since 2021-03-11; swap since 2019-03-30; `books-l2-tbt` from 01-2023-01 to 05-2026-21; `books` 100 ms since 2026-05-21 | 15/15 in the metadata; access was not purchased | L2 400 levels; tick-by-tick or 100 ms | Expensive alternative; does not resolve fills |
| **Crypto Lake** | `book` since 2022-12-23; 14 OKX pairs; `deep_book_1m` is not listed for OKX | TIA appears in trades, not in L2; at least 1 of the 15 is out | `book` 20 levels/~100 ms; `book_delta_v2` unlimited depth (confirm OKX/TIA); `deep_book_1m` ~1,000 levels (not OKX) | It does not cover 15; depth to be confirmed |
| **CoinAPI** | OKX spot/perp with historical L2; metadata per symbol requires API key; Public CSV redirects to docs | Not verified; OKX at the exchange level | Full depth via Flat Files; limited REST | Requires key or quote; was not bought |
| **Kaiko** | 15/15 spot and 15/15 perp exist; tick spot from August 2023; perp tick and snapshot of unconfirmed derivatives | 15/15 instruments; L2 coverage not closed | Tick ​​spot / snapshot 1/min 10% / perp tick 72 h or CSV | Partial: spot from Aug-2023; perp unconfirmed |
| **OKX VIP tick** | Last 3 months; TRX only 2026-10-29/30/31 | 1 of 15; 4 of 43; SWAP leg only | L2 tick-by-tick 400 levels | Does not cover any complete event |
| **OKX public WebSocket** | Forward only; no backfill | 15/15 live | `books` 400/100ms; `books-l2-tbt` 400/10 ms with VIP4 | Prospective capture |

Tardis does not have a channel slot for event dates: `books-l2-tbt` covers until
2026-05-21 and `books` picks up from that day. There is a migration gap on 2026-05-21
from 00:00 to 05:16 UTC, which does not touch any event (the last one in May is
2026-05-13). The detail and counts of Kaiko and CoinAPI are in [Exact
coverage](#exact-coverage-what-could-be-verified-2026-11-30).

## Exact coverage: what could be verified (2026-11-30)

**Method.** Metadata and public pages only. No license was purchased, no account was
created, no API key was used and no market data was downloaded. Kaiko's public browser,
its coverage pages, and its data dictionary were consulted; from CoinAPI, the OKX page,
the FAQ and the symbols endpoint documentation. The CoinAPI endpoint was tested without
key and returned HTTP 401.

**Universe.** The 43-event table and instrument table in this section cover the
universe; the window runs from 2023-01-03 07:00 to 2026-10-31 10:00 UTC.

### Kaiko: instrumentos

Public explorer confirms 15/15 spot USDT and 15/15 perp USDT on OKX
(`exchange_code=okex`). In the 15s, the first Kaiko trade is before the entry of the
symbol's first event; ARB and INJ are the same day, but before entry. The existence and
activity of the instrument do not, by themselves, prove that there was L2 on that date.

| Symbol | First trade spot (UTC) | First trade perp (UTC) | First event (UTC) | Before? |
|---|---:|---:|---:|---|
| APT | 2022-10-19 01:00:01 | 2022-10-19 01:19:22 | 2023-01-25 12:00 | yes |
| ARB | 2023-03-23 ​​13:40:00 | 2023-03-23 ​​14:01:57 | 2023-03-23 ​​20:00 | yes |
| ATOM | 2019-04-23 14:35:53 | 2020-05-06 04:03:34 | 2023-08-17 15:00 | yes |
| AVAX | 2020-09-22 12:54:49 | 2020-09-23 12:50:08 | 2023-08-17 22:00 | yes |
| DOGE | 2019-07-18 10:59:09 | 2020-07-10 13:57:01 | 2025-10-10 22:00 | yes |
| DOT | 2020-07-17 14:08:57 | 2020-07-23 08:19:59 | 2026-04-14 22:00 | yes |
| INJ | 2023-11-30 10:00:00 | 2023-11-30 11:55:41 | 2023-11-30 12:00 | yes |
| NEAR | 2020-12-05 09:43:12 | 2020-12-21 14:44:55 | 2023-01-04 15:00 | yes |
| OP | 2022-05-31 18:15:21 | 2022-06-01 03:57:00 | 2026-02-20 03:00 | yes |
| SEI | 2025-11-14 07:00:00 | 2025-11-14 07:30:56 | 2026-06-04 22:00 | yes |
| SUN | 2020-09-30 11:45:50 | 2021-01-22 07:51:14 | 2023-01-03 07:00 | yes |
| SUI | 2023-05-03 12:10:00 | 2023-05-05 03:55:32 | 2023-05-09 22:00 | yes |
| TIA | 2023-10-31 18:00:00 | 2023-10-31 18:25:25 | 2025-05-08 10:00 | yes |
| TRX | 2018-02-12 13:12:14 | 2019-12-31 03:48:01 | 2026-10-29 22:00 | yes |
| XRP | 2018-02-12 15:00:07 | 2019-12-30 11:20:14 | 2025-10-10 22:00 | yes |

### Kaiko: which product covers what

The data dictionary separates products that are not equivalent:

- Complete Tick L2** (`All bids and asks`): stream with 72 hours of replay, spot and
derivatives. The CSV cloud is spot only and from **August 2023**; the derivatives page
mentions CSV for backdated/full history, but does not publish OKX range or coverage.
- Snapshot 1/min a 10 % de profundidad** (`Raw order book snapshot`): producto
for spot and derivatives, at least one snapshot per minute, history since 2015
**according to exchange**. On spot, OKX has Order Book Data ✅; in derivatives, the chart
only shows Market Data/Derivatives Data and does not publish a legend that guarantees
order book.
- Market depth snapshot** (REST, derivatives): at least 1 snapshot/min, 10%
depth; it feeds on the raw snapshot. Kaiko warns that not all exchanges give out the
full 10%.

The L2 tick of perp has no public historical range: the stream retains 72h and the
derivatives page talks about CSV deployment without dates or confirmation from OKX. The
tick spot starts in August 2023. Therefore:

| Product | Coverage of the 43 events | Count |
|---|---|---:|
| Tick ​​L2 spot | from August 2023; lower cut 2023-08-01; roof, subject to start by instrument | 32/43 |
| Tick ​​L2 perp | stream 72h; CSV backdated without public rank; OKX not confirmed | 0/43 confirmed |
| Tick ​​L2 on both legs | requires spot and perp | 0/43 confirmed |
| Snapshot 1/min 10% spot | OKX Order Book Data ✅; home by unpublished exchange | 43/43 potentials; 0/43 verified |
| Snapshot 1/min 10% perp | REST/CSV product; OKX coverage not confirmed | 0/43 verified |
| Snapshot 1/min 10 % ambas patas | requiere spot y perp | 0/43 verificados |

### Corte inferior (supuesto optimista)

Kaiko publishes "History since August 2023", not an exact day. I use 2023-08-01 as the
bottom cut: it is the earliest possible start and therefore the 32/43 count is a
ceiling. The following table lists the 43 events and the status of the tick spot: `no`
for the 11 before the cut and `potencial` for the 32 after.

| Symbol | Entry (UTC) | Side | Tick ​​spot |
|---|---|---:|---|
| APT | 2023-01-25 12:00 | low | not |
| APT | 2023-02-11 15:00 | low | not |
| APT | 2023-09-24 14:00 | low | potencial |
| APT | 2023-09-25 01:00 | low | potencial |
| APT | 2025-11-06 16:00 | low | potencial |
| APT | 2025-11-07 01:00 | low | potencial |
| ARB | 2023-03-23 ​​20:00 | high | not |
| ATOM | 2023-08-17 15:00 | low | potencial |
| ATOM | 2023-12-12 13:00 | low | potencial |
| ATOM | 2025-10-11 00:00 | low | potencial |
| ATOM | 2025-10-11 18:00 | low | potencial |
| ATOM | 2026-02-25 23:00 | low | potencial |
| ATOM | 2026-02-26 10:00 | low | potencial |
| AVAX | 2023-08-17 22:00 | low | potencial |
| AVAX | 2025-10-10 23:00 | high | potencial |
| DOGE | 2025-10-10 22:00 | high | potencial |
| DOT | 2026-04-14 22:00 | low | potencial |
| INJ | 2023-11-30 12:00 | low | potencial |
| INJ | 2023-12-19 10:00 | low | potencial |
| INJ | 2026-02-19 11:00 | low | potencial |
| INJ | 2026-02-19 20:00 | low | potencial |
| INJ | 2026-02-21 10:00 | low | potencial |
| INJ | 2026-02-21 22:00 | low | potencial |
| INJ | 2026-04-26 07:00 | low | potencial |
| INJ | 2026-05-13 08:00 | low | potencial |
| NEAR | 2023-01-04 15:00 | low | not |
| OP | 2026-02-20 03:00 | low | potencial |
| SEI | 2026-06-04 22:00 | low | potencial |
| SUN | 2023-01-03 07:00 | low | not |
| SUN | 2023-01-03 16:00 | low | not |
| SUN | 2023-01-04 01:00 | low | not |
| SUN | 2023-01-04 10:00 | low | not |
| SUN | 2023-01-04 23:00 | low | not |
| SOL | 2025-01-19 22:00 | low | potencial |
| SOL | 2025-10-10 22:00 | low | potencial |
| SUI | 2023-05-09 22:00 | low | not |
| SUI | 2023-05-10 09:00 | low | not |
| TIA | 2025-05-08 10:00 | low | potencial |
| TRX | 2026-10-29 22:00 | low | potencial |
| TRX | 2026-10-30 07:00 | low | potencial |
| TRX | 2026-10-30 16:00 | low | potencial |
| TRX | 2026-10-31 10:00 | low | potencial |
| XRP | 2025-10-10 22:00 | low | potencial |

Tick ​​perp and snapshot of both legs: unconfirmed for 43; The detail is in the product
table above. The 1/min snapshot could cover the 43, but the spot start and perp coverage
are not published. The actual coverage is not claimed to be 43/43 or 0/43: there are
only 0/43 events with ticks on both legs confirmed. Missing `access.data_range` inquiry
or written quote.

### CoinAPI

OKX public page confirms L2, spot and perp, and historical snapshots; The FAQ confirms
that `/v1/symbols?filter_exchange_id=OKX` returns `data_orderbook_start/end` per symbol.
But the endpoint returns **HTTP 401** with no API key, there is no `COINAPI_KEY` in
`.env.example` or the environment, and the metadata CSVs linked from the documentation
(`assets.csv`, `exchanges.csv`) redirect with **HTTP 307** to Exact coverage of all 15
symbols and 43 dates **could not be closed** without key or quote. No account was
created and nothing was purchased.

### Conclusion

- Kaiko: **15/15 instruments** spot and perp; **32/43 with tick spot** (ceiling);
**perp tick and derivatives snapshot: coverage and range unconfirmed**; **0/43 events
with L2 tick on both legs confirmed**; **snapshot 43/43 potential only if perp coverage
and spot start confirmed; 0/43 verified**.
- CoinAPI: **not verifiable** with public metadata; the exact metadata exists
but requires key. The matrix is ​​updated to "requires key or quote", not "covers
15/15".

### What's missing to close each one

For CoinAPI, a metadata query, not a data purchase:

```bash
curl -s -H "X-CoinAPI-Key: $COINAPI_KEY" \
  "https://rest.coinapi.io/v1/symbols?filter_exchange_id=OKX"
```

You have to filter the 15 `asset_id_base`, the `symbol_type` SPOT/PERPETUAL and compare
`data_orderbook_start`/`data_orderbook_end` with each entry. Even with key, the metadata
is an outer range: the FAQ warns that availability varies by exchange, symbol, and data
type, and does not guarantee that each dataset is available or updated.

For Kaiko, this coverage query with key was not executed (there is no key); It's a
template, not a bulk download:

```bash
curl -s -H "X-Api-Key: $KAIKO_API_KEY" \
  "https://us.market-api.kaiko.io/v2/data/order_book_snapshots.v1/exchanges/okex/perpetual-future/apt-usdt/snapshots/depth?start_time=2023-01-25T00:00:00Z&end_time=2023-01-26T00:00:00Z&page_size=1"
```

The `access.data_range` field confirms the start and end of the snapshot for that
instrument; repeat for spot and for the 15 bases. For tick perp, the replay only covers
72 hours: the `All bids and asks` range and the CSV/Stream channel must be requested in
writing. Quote template: (i) OKX perp tick range by basis; (ii) coverage and initiation
of raw snapshots of OKX spot/perp; (iii) channel, format and license.

## Alternativas: costo y licencia

| Source | List price | Minimum or full route | License | Verdict |
|---|---|---|---|---|
| **Historical OKX** | $0 | 9.3 GB, 10–15 min, without API key | Non-commercial personnel; do not publish; API Agreement 9.4 | **Primary** |
| **Tardis.dev** | $650/month Academic; $1,200 Only; $2,200 Professional; $6,000 Business | Academic quarterly/annual only; 4 years of history requires annual: **from $7,800/year**; spot+swap may require more than one plan | Internal, research or personal; no redistribution; derivatives in reports | Face; only if tick-level is needed |
| **Crypto Lake** | $80/month single (300 GB); $500/month company | A month; 14 pairs; `book` 20 levels; `book_delta_v2` to be confirmed | Internal; without redistribution | Does not cover 15 |
| **CoinAPI** | API $79/$249/$599; Flat Files order book $8/GiB for the first 1, $4 for the next 9 and $2 over 10, per day/SKU | Flat Files is a separate charge; historical REST is limited; the book by WebSocket requires Pro and you have to verify depth | Internal; no resale; review contract | Only with quote |
| **Kaiko** | L2 added from $2,000/month; L2 tick from $2,500/month; custom | Enterprise contract | Internal; no redistribution; custom | Oversized |
| **OKX VIP tick** | No separate data fee; requires VIP4 | Just last 3 months; only futures/perp | Staff; do not publish | Not complete |
| **OKX WebSocket** | Free `books`; VIP4 for tick | Forward only | Staff; do not publish | Capture, not historical |

No alternative has a fixed price for the two legs of the 43: OKX $0; Tardis from
**$7,800/year per plan** (minimum, not necessarily spot+swap); CoinAPI charges Flat
Files per GiB; Crypto Lake does not cover the universe; Kaiko demands a quote. The cost
comparison is not closed without that quote and without confirming the Tardis plan.

### What does not solve any

No L2 historical source answers whether **our** orders would have been filled. L2 is
market-by-price: it does not contain order IDs, queue priority, partial fills, latency
of our order or the risk that one leg is executed and the other not. It also does not
contain our size or our exact shipping time. Tardis and Kaiko improve granularity, they
do not turn L2 into MBO or a fill simulator.

## Reading for this project

- OKX** is the only option with zero cost and 43/43 empirical coverage. The
historical license allows you to develop your own strategy, but the current API
Agreement is narrower and does not mention research or backtesting: the conservative
reading is that the internal paper **could** fit, and it must be confirmed with OKX
before publishing or marketing. Do not commit the `.tar.gz` or derivatives that
reproduce the book.
- Tardis** is only justified if tick-by-tick validation is required: the minimum
annual is **$7,800** (Academic, one plan) and spot+swap can add up. Does not measure
fills.
- Crypto Lake** does not cover all 15 symbols: 14 pairs OKX and TIA is not in its
L2; Additionally, `book` is 20 levels and `book_delta_v2`/`deep_book_1m` requires
confirmation of availability. **CoinAPI** requires Flat Files for full depth, which are
charged separately. They do not replace OKX.
- Kaiko** covers 15/15 instruments, but only the tick spot is confirmed at
exchange level; the perp tick and the derivatives snapshot remain without public
confirmation. Exact coverage and counts are in the “Exact Coverage” section of this
document. **CoinAPI** has the metadata per token, but the endpoint requires the API key
and the public CSVs redirect to the doc hub; Could not close without key. **OKX VIP**
only covers 4 TRX events and only the SWAP leg; **OKX WebSocket** is forward. None of
them close the question on their own.

##Why the executability is still open

1. 1. **The book is not the execution.** You can measure spread, depth and
book-walk, but not fill probability, tail, partials, latency or leg risk.
2. 2. **The historical cadence is coarse.** In 2026 the snapshot may be 900 s;
the 5000 level module has only existed since 2025-11-01. In 2023–2025 the limit is 400
levels.
3. 3. **The sample is selected.** There are 43 queues, not the walk-forward universe;
The result conditions already identified events.
4. 4. **The license does not allow publishing the raw material.** The project can investigate in
paper, but do not redistribute the files; that limits external reproducibility.
5. 5. **There are no MBOs or own fills.** To know if an order of $2k or $25k will be
I would have executed a prospective capture and a fill simulator, not another historical
file.

That is why the L2 source is usable for a **robustness review of the book**, but not to
close the execution question. The conclusion of the book study—median round-trip 18.42
bp at $2k, 21/43 no $2k depth at 10 bp—is still a book result, not a fill test.

## Recommendation before downloading

1. 1. **Do not buy Tardis, Crypto Lake, CoinAPI or Kaiko** to answer alone
spread/depth: OKX already covers all 43 events and it's free. CoinAPI verification is a
keyed metadata query, not a data purchase; Kaiko's is a coverage query (tick and
snapshot), not a market data download.
2. 2. If you want to audit the cadence 60 s versus 900 s, use OKX module 5
by 2026 and module 4 by 2023–2025; no subscription is required.
3. 3. For executability, the correct source is a **capture forward paper**:
`books` public 400 levels/100 ms, no commands, with a queue simulator, partials, latency
and two legs. `books-l2-tbt` (10 ms, VIP4) improves granularity, but still does not
provide historical fills. The specific design, with thresholds and decision rule, is in
the [execution forward pre-registration](../preregistration-forward-execution.md).
4. 4. Before publishing the repository or using this commercially, ask permission
written to OKX and review the license; derived tables are not the same as redistributing
raw files.

## Fuentes consultadas

- OKX Historical Market Data: <https://www.okx.com/historical-data>
- OKX Historical Data Terms: <https://www.okx.com/help/historicaldata-terms-and-conditions>
- OKX API Agreement, section 9.4: <https://www.okx.com/en-us/help/okx-api-agreement>
- OKX API v5, Get historical market data: <https://www.okx.com/docs-v5/en>
- OKX API changelog: <https://www.okx.com/docs-v5/log_en>
- Tardis OKX Spot: <https://docs.tardis.dev/historical-data-details/okex>
- Tardis OKX Swap: <https://docs.tardis.dev/historical-data-details/okex-swap>
- Tardis pricing: <https://tardis.dev/>
- Tardis Terms of Service: <https://docs.tardis.dev/legal/terms-of-service>
- Crypto Lake data types: <https://crypto-lake.com/data/>
- Crypto Lake coverage: <https://crypto-lake.com/coverage>
- Crypto Lake pricing: <https://crypto-lake.com/subscribe>
- Crypto Lake Terms: <https://crypto-lake.com/terms-of-service/>
- CoinAPI OKX: <https://www.coinapi.io/products/market-data-api/exchanges/okx>
- CoinAPI pricing: <https://www.coinapi.io/products/market-data-api/pricing>
- CoinAPI Flat Files pricing: <https://www.coinapi.io/products/flat-files/pricing>
- CoinAPI full limit order book docs: <https://www.coinapi.io/products/flat-files/docs/datasets/limitbook>
- CoinAPI FAQ: <https://www.coinapi.io/products/market-data-api/faq>
- CoinAPI API docs: <https://www.coinapi.io/products/market-data-api/docs>
- CoinAPI metadata tables (includes redirecting CSVs): <https://www.coinapi.io/products/market-data-api/docs/metadata-tables/introduction>
- CoinAPI legal: <https://www.coinapi.io/legal>
- Kaiko L1/L2 data: <https://www.kaiko.com/products/l1-l2-data>
- Kaiko pricing and licenses: <https://www.kaiko.com/about-kaiko/pricing-and-contracts>
- Kaiko Instruments Explorer: <https://instruments.kaiko.com/>
- Kaiko data dictionary: <https://docs.kaiko.com/explore-our-data/data-dictionary>
- Kaiko spot coverage: <https://docs.kaiko.com/coverage/cefi-spot-markets>
- Kaiko derivative coverage: <https://docs.kaiko.com/coverage/cefi-derivative-markets>
- Kaiko derivatives bids and asks: <https://docs.kaiko.com/stream/cefi-derivative-market-data/bids-and-asks>
- Kaiko raw snapshot, spot: <https://docs.kaiko.com/cloud-delivery/cefi-spot-market-data/raw-order-book-snapshot>
- Kaiko raw snapshot, derivatives: <https://docs.kaiko.com/cloud-delivery/cefi-derivative-market-data/raw-order-book-snapshot>
- Kaiko raw snapshot API, derivatives: <https://docs.kaiko.com/rest-api/cefi-derivatives-markets/market-data/raw-order-book-snapshot>
- Kaiko market depth snapshot, derivatives: <https://docs.kaiko.com/rest-api/cefi-derivatives-markets/market-data/order-book-aggregations/market-depth-snapshot>

**No market data was downloaded in this survey.** Kaiko public metadata (instruments and
coverage) and public CoinAPI pages were consulted; no license was purchased, no account
was created and no API key was used. OKX coverage numbers come from existing evidence
(`docs/evidence/basis-execution-book-2026-11-29.json`); external sources were consulted
only on their public pages. Query to `/v1/symbols` from CoinAPI returned HTTP 401 with
no key; no account was created.

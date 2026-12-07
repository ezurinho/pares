# Selection stability — 2023-01-01 + 41 windows

*Generado 2026-11-28 · commit `18edc12` · okx/perp · IS 180 d, paso 30 d*

Repeated in-sample screening in each window. There is no OOS, there are no costs and no
parameters are frozen: it measures if the selection is stable, not if there is an edge.

## Parameters

| Parameter | Value |
|---|---:|
| `min_corr` | 0.5 |
| `min_obs` | 150 |
| `eg_alpha` | 0.05 |
| `fdr_q` | 0.1 |
| `min_half_life_days` | 0.08333 |
| `max_half_life_days` | 30 |
| `min_phi_tstat` | -3 |
| `max_beta_divergence` | 0.2 |
| `adf_alpha` | 0.05 |
| `kpss_alpha` | 0.05 |

Universe: 15 symbols (BTC, ETH, SOL, XRP, DOGE, ADA, AVAX, LINK, DOT, LTC, BCH, TRX,
ATOM, NEAR, UNI).

## Playback

```bash
pares stability --from 2023-01-01 --windows 41 --symbols BTC,ETH,SOL,XRP,DOGE,ADA,AVAX,LINK,DOT,LTC,BCH,TRX,ATOM,NEAR,UNI --grid --null-reps 100 --power-reps 30 --placebo-reps 20 --report docs/studies/stability-2026-11-28.md
```

Seed 7 · placebo 8 · power 9 · null 100 reps · power 30 reps · placebo 20 · bootstrap
block 10 · True grid.

## Through window

41 windows · mean 1.05 pairs · median 0 · max 15 · 30 empty.

| # | Home | Symbols | ρ | EG | BH | OU | ADF/KPSS | They pass |
|---:|---|---:|---:|---:|---:|---:|---:|---:|
| 0 | 2023-01-01 | 15 | 97 | 23 | 12 | 12 | 6 | **4** |
| 1 | 2023-01-31 | 15 | 83 | 5 | 0 | 0 | 0 | **0** |
| 2 | 2023-03-02 | 15 | 82 | 3 | 0 | 0 | 0 | **0** |
| 3 | 2023-04-01 | 15 | 74 | 2 | 0 | 0 | 0 | **0** |
| 4 | 2023-05-01 | 15 | 73 | 2 | 0 | 0 | 0 | **0** |
| 5 | 2023-05-31 | 15 | 73 | 3 | 0 | 0 | 0 | **0** |
| 6 | 2023-06-30 | 15 | 62 | 4 | 1 | 0 | 0 | **0** |
| 7 | 2023-07-30 | 15 | 81 | 6 | 0 | 0 | 0 | **0** |
| 8 | 2023-08-29 | 15 | 60 | 10 | 0 | 0 | 0 | **0** |
| 9 | 2023-09-28 | 15 | 58 | 2 | 0 | 0 | 0 | **0** |
| 10 | 2023-10-28 | 15 | 74 | 4 | 1 | 1 | 0 | **0** |
| 11 | 2023-11-27 | 15 | 75 | 6 | 2 | 2 | 1 | **1** |
| 12 | 2023-12-27 | 15 | 77 | 3 | 0 | 0 | 0 | **0** |
| 13 | 2024-01-26 | 15 | 81 | 1 | 1 | 0 | 0 | **0** |
| 14 | 2024-02-25 | 15 | 88 | 30 | 28 | 27 | 25 | **15** |
| 15 | 2024-03-26 | 15 | 90 | 12 | 8 | 8 | 8 | **8** |
| 16 | 2024-04-25 | 15 | 82 | 12 | 6 | 6 | 5 | **5** |
| 17 | 2024-05-25 | 15 | 81 | 7 | 1 | 1 | 1 | **0** |
| 18 | 2024-06-24 | 15 | 82 | 7 | 2 | 2 | 2 | **2** |
| 19 | 2024-07-24 | 15 | 84 | 11 | 0 | 0 | 0 | **0** |
| 20 | 2024-08-23 | 15 | 83 | 3 | 0 | 0 | 0 | **0** |
| 21 | 2024-09-22 | 15 | 89 | 1 | 0 | 0 | 0 | **0** |
| 22 | 2024-10-22 | 15 | 91 | 7 | 0 | 0 | 0 | **0** |
| 23 | 2024-11-21 | 15 | 91 | 23 | 3 | 3 | 3 | **2** |
| 24 | 2024-12-21 | 15 | 96 | 7 | 3 | 3 | 3 | **3** |
| 25 | 2025-01-20 | 15 | 91 | 6 | 1 | 1 | 1 | **1** |
| 26 | 2025-02-19 | 15 | 90 | 4 | 0 | 0 | 0 | **0** |
| 27 | 2025-03-21 | 15 | 91 | 2 | 0 | 0 | 0 | **0** |
| 28 | 2025-04-20 | 15 | 102 | 12 | 1 | 1 | 1 | **1** |
| 29 | 2025-05-20 | 15 | 103 | 3 | 0 | 0 | 0 | **0** |
| 30 | 2025-06-19 | 15 | 102 | 2 | 0 | 0 | 0 | **0** |
| 31 | 2025-07-19 | 15 | 98 | 10 | 0 | 0 | 0 | **0** |
| 32 | 2025-08-18 | 15 | 103 | 3 | 0 | 0 | 0 | **0** |
| 33 | 2025-09-17 | 15 | 101 | 6 | 0 | 0 | 0 | **0** |
| 34 | 2025-10-17 | 15 | 88 | 13 | 1 | 0 | 0 | **0** |
| 35 | 2025-11-16 | 15 | 88 | 9 | 1 | 1 | 1 | **1** |
| 36 | 2025-12-16 | 15 | 89 | 5 | 0 | 0 | 0 | **0** |
| 37 | 2026-01-15 | 15 | 87 | 10 | 0 | 0 | 0 | **0** |
| 38 | 2026-02-14 | 15 | 77 | 4 | 0 | 0 | 0 | **0** |
| 39 | 2026-03-16 | 15 | 70 | 1 | 0 | 0 | 0 | **0** |
| 40 | 2026-04-15 | 15 | 64 | 1 | 0 | 0 | 0 | **0** |

## Persistencia

A pair counts as present if it passes the entire funnel in that window. `tested` is how
many windows it reached the test family (ρ ≥ min_corr).

| Pair | Windows | % | Tested | Medium HL | q median | median β | First | Last |
|---|---:|---:|---:|---:|---:|---:|---|---|
| ADA–DOT | 3 | 7% | 41 | 2.6 d | 0.013 | 0.68 | 2024-11-21 | 2025-01-20 |
| AVAX–LTC | 3 | 7% | 37 | 4.1 d | 0.058 | 1.46 | 2024-03-26 | 2024-06-24 |
| DOGE–LTC | 2 | 5% | 41 | 2.1 d | 0.007 | 1.38 | 2024-02-25 | 2024-03-26 |
| ADA–NEAR | 2 | 5% | 40 | 2.1 d | 0.008 | 0.47 | 2024-11-21 | 2024-12-21 |
| AVAX–DOT | 2 | 5% | 41 | 5.5 d | 0.029 | 1.21 | 2023-01-01 | 2023-11-27 |
| ADA–LTC | 2 | 5% | 41 | 5.1 d | 0.034 | 1.06 | 2024-03-26 | 2024-04-25 |
| LTC–BCH | 2 | 5% | 41 | 3.4 d | 0.046 | 0.69 | 2024-03-26 | 2024-04-25 |
| BTC–LINK | 1 | 2% | 39 | 3.2 d | 0.000 | 0.23 | 2024-02-25 | 2024-02-25 |
| BTC–ATOM | 1 | 2% | 39 | 3.6 d | 0.002 | 0.13 | 2024-02-25 | 2024-02-25 |
| BTC–AVAX | 1 | 2% | 40 | 3.7 d | 0.002 | 0.15 | 2024-02-25 | 2024-02-25 |
| BTC–UNI | 1 | 2% | 35 | 3.7 d | 0.002 | 0.17 | 2024-02-25 | 2024-02-25 |
| DOGE–ATOM | 1 | 2% | 39 | 4.8 d | 0.002 | 0.52 | 2024-02-25 | 2024-02-25 |
| BTC–DOT | 1 | 2% | 41 | 3.9 d | 0.002 | 0.17 | 2024-02-25 | 2024-02-25 |
| BTC–LTC | 1 | 2% | 38 | 3.2 d | 0.002 | 0.37 | 2024-02-25 | 2024-02-25 |
| BTC–ADA | 1 | 2% | 41 | 4.1 d | 0.002 | 0.16 | 2024-02-25 | 2024-02-25 |
| BTC–ETH | 1 | 2% | 41 | 4.3 d | 0.003 | 0.46 | 2024-02-25 | 2024-02-25 |
| ADA–BCH | 1 | 2% | 31 | 3.3 d | 0.011 | 0.80 | 2024-03-26 | 2024-03-26 |
| SOL–ADA | 1 | 2% | 41 | 4.1 d | 0.013 | 1.10 | 2023-01-01 | 2023-01-01 |
| BTC–BCH | 1 | 2% | 39 | 4.0 d | 0.031 | 0.26 | 2024-02-25 | 2024-02-25 |
| XRP–AVAX | 1 | 2% | 29 | 2.7 d | 0.032 | 0.99 | 2025-11-16 | 2025-11-16 |
| BTC–DOGE | 1 | 2% | 41 | 4.3 d | 0.039 | 0.28 | 2024-02-25 | 2024-02-25 |
| SOL–AVAX | 1 | 2% | 41 | 6.6 d | 0.041 | 0.21 | 2024-02-25 | 2024-02-25 |
| DOT–NEAR | 1 | 2% | 39 | 3.1 d | 0.042 | 0.69 | 2024-12-21 | 2024-12-21 |
| NEAR–UNI | 1 | 2% | 30 | 3.8 d | 0.044 | 1.47 | 2023-01-01 | 2023-01-01 |
| AVAX–BCH | 1 | 2% | 30 | 3.7 d | 0.046 | 1.14 | 2024-03-26 | 2024-03-26 |
| LTC–NEAR | 1 | 2% | 30 | 4.0 d | 0.050 | 0.45 | 2024-04-25 | 2024-04-25 |
| DOT–ATOM | 1 | 2% | 40 | 3.5 d | 0.058 | 1.05 | 2024-06-24 | 2024-06-24 |
| BCH–ATOM | 1 | 2% | 26 | 5.1 d | 0.059 | 0.51 | 2024-04-25 | 2024-04-25 |
| ETH–XRP | 1 | 2% | 36 | 7.9 d | 0.060 | 0.70 | 2023-01-01 | 2023-01-01 |
| BTC–NEAR | 1 | 2% | 36 | 3.9 d | 0.066 | 0.23 | 2024-02-25 | 2024-02-25 |
| LTC–ATOM | 1 | 2% | 38 | 4.1 d | 0.072 | 0.41 | 2024-02-25 | 2024-02-25 |
| DOGE–ADA | 1 | 2% | 41 | 4.5 d | 0.091 | 1.17 | 2024-03-26 | 2024-03-26 |
| DOGE–BCH | 1 | 2% | 34 | 3.5 d | 0.091 | 1.01 | 2024-03-26 | 2024-03-26 |
| ETH–TRX | 1 | 2% | 16 | 3.1 d | 0.093 | 2.53 | 2025-04-20 | 2025-04-20 |

**34 of 105** possible pairs passed; 71 never passed (full list at the end).

## Jaccard between windows

Including empty windows (empty–empty counts as 1): mean 0.61, median 1.00, min 0.00, max
1.00.

Only pairs of windows, both not empty (4): mean 0.34, median 0.32, min 0.05, max 0.67.

| Lag (windows) | Medium Jaccard (with gaps) | Medium Jaccard (no gaps) |
|---:|---:|---:|
| 1 | 0.61 | 0.34 |
| 2 | 0.56 | 0.22 |
| 3 | 0.53 | 0.04 |
| 4 | 0.51 | 0.00 |
| 5 | 0.50 | 0.00 |
| 6 | 0.46 | 0.00 |
| 7 | 0.53 | 0.00 |
| 8 | 0.45 | 0.00 |
| 9 | 0.47 | 0.00 |
| 10 | 0.48 | 0.00 |

## Sensitivity to thresholds

| Grilla | Pares/ventana | Distintos | SOL–ADA | AVAX–DOT | NEAR–UNI | ETH–XRP |
|---|---:|---:|---:|---:|---:|---:|
| ρ≥0.4 · q≤0.05 · HL≤10d | 0.73 | 25 | 1 | 2 | 1 | 0 |
| ρ≥0.4 · q≤0.05 · HL≤30d | 0.73 | 25 | 1 | 2 | 1 | 0 |
| ρ≥0.4 · q≤0.05 · HL≤60d | 0.73 | 25 | 1 | 2 | 1 | 0 |
| ρ≥0.4 · q≤0.10 · HL≤10d | 1.05 | 34 | 1 | 2 | 1 | 1 |
| ρ≥0.4 · q≤0.10 · HL≤30d | 1.05 | 34 | 1 | 2 | 1 | 1 |
| ρ≥0.4 · q≤0.10 · HL≤60d | 1.05 | 34 | 1 | 2 | 1 | 1 |
| ρ≥0.4 · q≤0.20 · HL≤10d | 2.00 | 54 | 1 | 3 | 2 | 1 |
| ρ≥0.4 · q≤0.20 · HL≤30d | 2.00 | 54 | 1 | 3 | 2 | 1 |
| ρ≥0.4 · q≤0.20 · HL≤60d | 2.00 | 54 | 1 | 3 | 2 | 1 |
| ρ≥0.5 · q≤0.05 · HL≤10d | 0.76 | 26 | 1 | 2 | 1 | 0 |
| ρ≥0.5 · q≤0.05 · HL≤30d | 0.76 | 26 | 1 | 2 | 1 | 0 |
| ρ≥0.5 · q≤0.05 · HL≤60d | 0.76 | 26 | 1 | 2 | 1 | 0 |
| ρ≥0.5 · q≤0.10 · HL≤10d | 1.05 | 34 | 1 | 2 | 1 | 1 |
| ρ≥0.5 · q≤0.10 · HL≤30d | 1.05 | 34 | 1 | 2 | 1 | 1 |
| ρ≥0.5 · q≤0.10 · HL≤60d | 1.05 | 34 | 1 | 2 | 1 | 1 |
| ρ≥0.5 · q≤0.20 · HL≤10d | 2.02 | 53 | 1 | 3 | 2 | 1 |
| ρ≥0.5 · q≤0.20 · HL≤30d | 2.02 | 53 | 1 | 3 | 2 | 1 |
| ρ≥0.5 · q≤0.20 · HL≤60d | 2.02 | 53 | 1 | 3 | 2 | 1 |
| ρ≥0.6 · q≤0.05 · HL≤10d | 0.63 | 22 | 1 | 2 | 1 | 0 |
| ρ≥0.6 · q≤0.05 · HL≤30d | 0.63 | 22 | 1 | 2 | 1 | 0 |
| ρ≥0.6 · q≤0.05 · HL≤60d | 0.63 | 22 | 1 | 2 | 1 | 0 |
| ρ≥0.6 · q≤0.10 · HL≤10d | 0.83 | 28 | 1 | 2 | 1 | 1 |
| ρ≥0.6 · q≤0.10 · HL≤30d | 0.83 | 28 | 1 | 2 | 1 | 1 |
| ρ≥0.6 · q≤0.10 · HL≤60d | 0.83 | 28 | 1 | 2 | 1 | 1 |
| ρ≥0.6 · q≤0.20 · HL≤10d | 1.80 | 48 | 1 | 4 | 2 | 1 |
| ρ≥0.6 · q≤0.20 · HL≤30d | 1.80 | 48 | 1 | 4 | 2 | 1 |
| ρ≥0.6 · q≤0.20 · HL≤60d | 1.80 | 48 | 1 | 4 | 2 | 1 |

Each cell on the right is how many of the windows that pair with that grid appears in.

## Null with common factor

100 synthetic panels with market factor and without cointegration. Panels with at least
one pass: **31** (31.0%). Total passes: **88**.

| Stage | Average per panel |
|---|---:|
| Pairs with ρ ≥ threshold | 86.8 |
| EG p ≤ 0,05 | 7.11 |
| q(BH) ≤ 0,10 | 1.50 |
| Pasan OU | 1.45 |
| Pasan todo | 0.880 |

Of the 88 passes, 34 have q ≤ 0.02 and 54 have q ≤ 0.06: the null also produces passes
with small q, not just on the edge of 0.10.

| Couple passing on a panel | Panels |
|---:|---:|
| 0 | 69 |
| 1 | 10 |
| 2 | 8 |
| 3 | 6 |
| 4 | 2 |
| 5 | 1 |
| 6 | 1 |
| 7 | 1 |
| 9 | 2 |

Panels with 4 or more pairs: **7/100** (7%).

Panels with 4 or more passes and all with q ≤ 0.06: **6/100**.

Pairs that appeared (top 10): SOL–DOT ×4, ADA–NEAR ×3, DOGE–ADA ×3, DOGE–ATOM ×3,
DOT–ATOM ×3, LTC–BCH ×3, XRP–ADA ×3, XRP–ATOM ×3, ADA–LTC ×2, ADA–UNI ×2. In total, 59
different pairs.

Placebo with independent walks: 0.0 pairs pass the correlation filter and 0 the funnel.
Confirm that this null would be empty: the pre-filter eliminates it before testing.

## Potencia

Pair planted as `y = β·x + s`, with `s` AR(1) known half-life. Each row is the detection
rate over the indicated repetitions.

The curve is a generic lower bound (β=1, σ of spread 3%), not the exact power of each
baseline pair.

| HL plantado | Reps | ρ | EG | BH | OU | ADF/KPSS | Detectado | IC 95 % | HL estimada |
|---:|---:|---:|---:|---:|---:|---:|---:|---|---:|
| 1 d | 30 | 30 | 30 | 27 | 27 | 25 | **25 (83%)** | 66%–93% | 1.0 d |
| 2 d | 30 | 30 | 30 | 28 | 28 | 25 | **25 (83%)** | 66%–93% | 1.7 d |
| 4 d | 30 | 30 | 27 | 8 | 8 | 8 | **8 (27%)** | 14%–44% | 3.6 d |
| 8 d | 30 | 30 | 12 | 5 | 4 | 4 | **4 (13%)** | 5%–30% | 6.1 d |
| 15 d | 30 | 30 | 6 | 1 | 1 | 1 | **1 (3%)** | 1%–17% | 7.7 d |
| 30 d | 30 | 30 | 7 | 1 | 1 | 1 | **1 (3%)** | 1%–17% | 11.6 d |

## Walk-forward power

**11 active windows** (with at least a pair; it's a roof, not windows that necessarily
operate) out of 41 planned, 30 d each = 0.90 years. The 95% CI of the annualized Sharpe,
under iid windows, is ±2.34.

With the 41 planned the CI would be ±1.10; That number is a better case, not the one the
walk-forward will have with empty windows.

| True Annualized Sharpe | 5% power |
|---:|---:|
| 0.00 | 5% |
| 0.25 | 6% |
| 0.50 | 7% |
| 0.75 | 9% |
| 1.00 | 13% |
| 1.25 | 19% |
| 1.50 | 26% |
| 2.00 | 40% |
| 2.50 | 58% |
| 3.00 | 73% |
| 3.50 | 85% |
| 4.00 | 93% |

Minimum detectable Sharpe at 80%: **3.29**.

Active windows required at 80% power: SR 0.5 → 383, SR 1.0 → 96, SR 1.5 → 43.

## Veredicto

34 different pairs passed at least once; 0 appear in ≥30% of the 41 windows. SOL–ADA
1/41, AVAX–DOT 2/41, NEAR–UNI 1/41, ETH–XRP 1/41; 30 of 41 windows do not select any
pairs, so the walk-forward would be left without operations most of the time. The null
with common factor produced at least one pair in 31/100 panels (88 pairs); 34 of those
passes have q ≤ 0.02 and 54 q ≤ 0.06. There were 7/100 panels with 4 or more passes and
6/100 with 4 or more and all q ≤ 0.06: the baseline q (0.013–0.060) fall within what
produces the null, so that window of 4 pairs is not distinguished from noise. In the
null, 25/88 countries (28%) have q in the baseline range (0.013–0.060). The most loaded
window had 15 pairs (2024-02-25), outside the range observed in 100 panels of the null
(max 9); It may be a real regime or a null one that underestimates dependence, but it is
an episode, not a stable set. Detection power (generic lower bound): 83% with HL 1–2 d,
27% with 4 d and 13% with 8 d. Walk-forward: 11 windows with selection of 41; It only
detects in 80% an annualized Sharpe ≥ 3.29 (95% CI ±2.34). They are a ceiling: if a pair
does not operate at its OOS there are fewer windows and the minimum goes up; with 30/41
empty, the kill of 40 closed trades is difficult to achieve. With the 41 planned the
minimum would be 1.61 (CI ±1.10), but that is a better case that the study itself
denies.

## Appendix: pairs that never passed

ADA–ATOM, ADA–AVAX, ADA–ETH, ADA–LINK, ADA–TRX, ADA–UNI, ADA–XRP, ATOM–AVAX, ATOM–ETH,
ATOM–LINK, ATOM–NEAR, ATOM–SOL, ATOM–TRX, ATOM–UNI, ATOM–XRP, AVAX–DOGE, AVAX–ETH,
AVAX–LINK, AVAX–NEAR, AVAX–TRX, AVAX–UNI, BCH–DOT, BCH–ETH, BCH–LINK, BCH–NEAR, BCH–SOL,
BCH–TRX, BCH–UNI, BCH–XRP, BTC–SOL, BTC–TRX, BTC–XRP, DOGE–DOT, DOGE–ETH, DOGE–LINK,
DOGE–NEAR, DOGE–SOL, DOGE–TRX, DOGE–UNI, DOGE–XRP, DOT–ETH, DOT–LINK, DOT–LTC, DOT–SOL,
DOT–TRX, DOT–UNI, DOT–XRP, ETH–LINK, ETH–LTC, ETH–NEAR, ETH–SOL, ETH–UNI, LINK–LTC,
LINK–NEAR, LINK–SOL, LINK–TRX, LINK–UNI, LINK–XRP, LTC–SOL, LTC–TRX, LTC–UNI, LTC–XRP,
NEAR–SOL, NEAR–TRX, NEAR–XRP, SOL–TRX, SOL–UNI, SOL–XRP, TRX–UNI, TRX–XRP, UNI–XRP.

## Limits

- It is in-sample and daily: it does not say if there is an edge, it says if the selection is stable.
- The study was run with a fixed universe of 15 symbols (pre-#3). `screen` now
the listing/ADV per window rule applies, but these 41 windows were not re-scanned: the
counts are pre-universe. With the design universe, UNI comes out as ADV and NEAR–UNI
does not belong to the current set.
- The null and power use a factor model adjusted to the entire history; It is funnel calibration, not an operable signal.
- The power curve uses a planted pair with β=1 and σ spread of 3%; It is not the exact power of each baseline pair, it is a detection curve.
- The Jaccard with gaps counts empty–empty as 1: the mean 0.61 is not selection agreement. The average among non-empty neighbors is 0.34.
- The walk-forward power uses the windows with selection (11), not the planned 41. They are a roof: it has windows with at least a pair, not windows that necessarily operate; if a pair does not reach z=2 in its OOS, there are fewer of them and the detectable minimum is even higher. Assumes windows iid.

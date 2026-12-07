# Selection stability — 2023-01-01 + 41 windows

*Generado 2026-11-29 03:39 UTC · commit `0f78bca` + cambios locales · run
`run-743c8a5c718d4025` · okx/perp · IS 180 d, paso 30 d*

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
| `max_half_life_days` | 5 |
| `min_phi_tstat` | -3 |
| `max_beta_divergence` | 0.2 |
| `adf_alpha` | 0.05 |
| `kpss_alpha` | 0.05 |

Declared universe: 23 symbols (BTC, ETH, SOL, XRP, DOGE, ADA, AVAX, LINK, DOT, LTC, BCH,
TRX, ATOM, NEAR, APT, SUI, SEI, TIA, INJ, ARB, OP, POL, UNI); listing/ADV filter per
window: yes. Effective union: 21 symbols (ADA, APT, ARB, ATOM, AVAX, BCH, BTC, DOGE,
DOT, ETH, LINK, LTC, NEAR, OP, POL, SOL, SUI, TIA, TRX, UNI, XRP).

## Playback

```bash
pares stability --from 2023-01-01 --windows 41 --universe-filter --grid --null-reps 100 --power-reps 30 --placebo-reps 20 --report docs/studies/stability-2026-11-29.md --output data/reports/stability_okx_perp_2023-01-01_41w_universe.json
```

Seed 7 · placebo 8 · power 9 · null 100 reps · power 30 reps · placebo 20 · bootstrap
block 10 · True grid.

## Through window

41 windows · mean 1.76 pairs · median 0 · max 19 · 29 empty.

| # | Home | Symbols | ρ | EG | BH | OU | ADF/KPSS | They pass |
|---:|---|---:|---:|---:|---:|---:|---:|---:|
| 0 | 2023-01-01 | 13 | 73 | 16 | 9 | 6 | 3 | **2** |
| 1 | 2023-01-31 | 13 | 61 | 5 | 0 | 0 | 0 | **0** |
| 2 | 2023-03-02 | 10 | 39 | 2 | 0 | 0 | 0 | **0** |
| 3 | 2023-04-01 | 9 | 32 | 2 | 0 | 0 | 0 | **0** |
| 4 | 2023-05-01 | 6 | 12 | 0 | 0 | 0 | 0 | **0** |
| 5 | 2023-05-31 | 8 | 18 | 1 | 0 | 0 | 0 | **0** |
| 6 | 2023-06-30 | 13 | 44 | 2 | 0 | 0 | 0 | **0** |
| 7 | 2023-07-30 | 11 | 44 | 2 | 0 | 0 | 0 | **0** |
| 8 | 2023-08-29 | 9 | 24 | 3 | 0 | 0 | 0 | **0** |
| 9 | 2023-09-28 | 11 | 31 | 1 | 0 | 0 | 0 | **0** |
| 10 | 2023-10-28 | 16 | 71 | 3 | 1 | 1 | 0 | **0** |
| 11 | 2023-11-27 | 16 | 78 | 7 | 2 | 1 | 0 | **0** |
| 12 | 2023-12-27 | 16 | 90 | 5 | 0 | 0 | 0 | **0** |
| 13 | 2024-01-26 | 15 | 79 | 3 | 1 | 0 | 0 | **0** |
| 14 | 2024-02-25 | 16 | 110 | 39 | 39 | 20 | 19 | **19** |
| 15 | 2024-03-26 | 17 | 135 | 22 | 13 | 12 | 11 | **11** |
| 16 | 2024-04-25 | 16 | 108 | 15 | 11 | 10 | 9 | **9** |
| 17 | 2024-05-25 | 16 | 105 | 6 | 1 | 1 | 1 | **0** |
| 18 | 2024-06-24 | 16 | 103 | 7 | 2 | 2 | 2 | **2** |
| 19 | 2024-07-24 | 17 | 121 | 12 | 2 | 2 | 2 | **2** |
| 20 | 2024-08-23 | 16 | 88 | 2 | 0 | 0 | 0 | **0** |
| 21 | 2024-09-22 | 17 | 131 | 2 | 0 | 0 | 0 | **0** |
| 22 | 2024-10-22 | 19 | 153 | 12 | 0 | 0 | 0 | **0** |
| 23 | 2024-11-21 | 20 | 170 | 38 | 12 | 10 | 10 | **10** |
| 24 | 2024-12-21 | 19 | 159 | 13 | 9 | 9 | 9 | **9** |
| 25 | 2025-01-20 | 19 | 152 | 11 | 2 | 2 | 2 | **2** |
| 26 | 2025-02-19 | 19 | 151 | 7 | 0 | 0 | 0 | **0** |
| 27 | 2025-03-21 | 15 | 91 | 1 | 0 | 0 | 0 | **0** |
| 28 | 2025-04-20 | 17 | 132 | 14 | 0 | 0 | 0 | **0** |
| 29 | 2025-05-20 | 18 | 150 | 4 | 0 | 0 | 0 | **0** |
| 30 | 2025-06-19 | 19 | 167 | 2 | 0 | 0 | 0 | **0** |
| 31 | 2025-07-19 | 19 | 161 | 17 | 2 | 2 | 2 | **2** |
| 32 | 2025-08-18 | 17 | 134 | 5 | 0 | 0 | 0 | **0** |
| 33 | 2025-09-17 | 18 | 148 | 16 | 0 | 0 | 0 | **0** |
| 34 | 2025-10-17 | 18 | 131 | 25 | 6 | 2 | 2 | **2** |
| 35 | 2025-11-16 | 15 | 102 | 12 | 5 | 2 | 2 | **2** |
| 36 | 2025-12-16 | 14 | 89 | 6 | 0 | 0 | 0 | **0** |
| 37 | 2026-01-15 | 15 | 103 | 11 | 0 | 0 | 0 | **0** |
| 38 | 2026-02-14 | 15 | 97 | 8 | 0 | 0 | 0 | **0** |
| 39 | 2026-03-16 | 11 | 54 | 1 | 0 | 0 | 0 | **0** |
| 40 | 2026-04-15 | 11 | 53 | 2 | 0 | 0 | 0 | **0** |

## Persistencia

A pair counts as present if it passes the entire funnel in that window. `tested` is how
many windows it reached the test family (ρ ≥ min_corr).

| Pair | Windows | % 41 | Tested | % tested | Medium HL | q median | median β | First | Last |
|---|---:|---:|---:|---:|---:|---:|---:|---|---|
| DOT–ARB | 4 | 10% | 18 | 22% | 2.9 d | 0.051 | 0.93 | 2024-06-24 | 2024-12-21 |
| ADA–DOT | 3 | 7% | 34 | 9% | 2.6 d | 0.010 | 0.68 | 2024-11-21 | 2025-01-20 |
| ADA–ARB | 3 | 7% | 18 | 17% | 2.5 d | 0.012 | 0.43 | 2024-04-25 | 2024-12-21 |
| AVAX–LTC | 3 | 7% | 31 | 10% | 4.1 d | 0.039 | 1.46 | 2024-03-26 | 2024-06-24 |
| ADA–APT | 3 | 7% | 18 | 17% | 2.5 d | 0.056 | 0.62 | 2024-11-21 | 2025-01-20 |
| ADA–NEAR | 2 | 5% | 31 | 6% | 2.1 d | 0.007 | 0.47 | 2024-11-21 | 2024-12-21 |
| DOGE–LTC | 2 | 5% | 40 | 5% | 2.1 d | 0.008 | 1.38 | 2024-02-25 | 2024-03-26 |
| ADA–OP | 2 | 5% | 23 | 9% | 2.7 d | 0.017 | 0.38 | 2024-11-21 | 2024-12-21 |
| BCH–ARB | 2 | 5% | 18 | 11% | 3.8 d | 0.029 | 0.53 | 2024-03-26 | 2024-04-25 |
| LTC–ARB | 2 | 5% | 18 | 11% | 3.5 d | 0.034 | 0.39 | 2024-03-26 | 2024-04-25 |
| LTC–BCH | 2 | 5% | 37 | 5% | 3.4 d | 0.035 | 0.69 | 2024-03-26 | 2024-04-25 |
| NEAR–ARB | 2 | 5% | 18 | 11% | 2.8 d | 0.037 | 0.93 | 2024-11-21 | 2024-12-21 |
| DOT–APT | 1 | 2% | 19 | 5% | 2.7 d | 0.000 | 0.84 | 2024-11-21 | 2024-11-21 |
| BTC–LINK | 1 | 2% | 38 | 3% | 3.2 d | 0.000 | 0.23 | 2024-02-25 | 2024-02-25 |
| BTC–ATOM | 1 | 2% | 10 | 10% | 3.6 d | 0.002 | 0.13 | 2024-02-25 | 2024-02-25 |
| BTC–AVAX | 1 | 2% | 34 | 3% | 3.7 d | 0.002 | 0.15 | 2024-02-25 | 2024-02-25 |
| BTC–OP | 1 | 2% | 20 | 5% | 3.5 d | 0.002 | 0.10 | 2024-02-25 | 2024-02-25 |
| BTC–UNI | 1 | 2% | 27 | 4% | 3.7 d | 0.002 | 0.17 | 2024-02-25 | 2024-02-25 |
| DOGE–ATOM | 1 | 2% | 10 | 10% | 4.8 d | 0.002 | 0.52 | 2024-02-25 | 2024-02-25 |
| BTC–DOT | 1 | 2% | 35 | 3% | 3.9 d | 0.002 | 0.17 | 2024-02-25 | 2024-02-25 |
| BTC–LTC | 1 | 2% | 37 | 3% | 3.2 d | 0.002 | 0.37 | 2024-02-25 | 2024-02-25 |
| BTC–ADA | 1 | 2% | 38 | 3% | 4.1 d | 0.002 | 0.16 | 2024-02-25 | 2024-02-25 |
| BTC–APT | 1 | 2% | 18 | 6% | 3.7 d | 0.002 | 0.13 | 2024-02-25 | 2024-02-25 |
| BTC–ETH | 1 | 2% | 41 | 2% | 4.3 d | 0.003 | 0.46 | 2024-02-25 | 2024-02-25 |
| DOGE–ARB | 1 | 2% | 18 | 6% | 2.4 d | 0.004 | 0.60 | 2024-03-26 | 2024-03-26 |
| ADA–LTC | 1 | 2% | 37 | 3% | 3.9 d | 0.004 | 1.13 | 2024-03-26 | 2024-03-26 |
| ADA–BCH | 1 | 2% | 31 | 3% | 3.3 d | 0.011 | 0.80 | 2024-03-26 | 2024-03-26 |
| SOL–ADA | 1 | 2% | 38 | 3% | 4.1 d | 0.011 | 1.10 | 2023-01-01 | 2023-01-01 |
| ATOM–OP | 1 | 2% | 5 | 20% | 3.2 d | 0.014 | 0.83 | 2024-02-25 | 2024-02-25 |
| LTC–NEAR | 1 | 2% | 26 | 4% | 4.0 d | 0.022 | 0.45 | 2024-04-25 | 2024-04-25 |
| LTC–OP | 1 | 2% | 20 | 5% | 3.9 d | 0.022 | 0.45 | 2024-04-25 | 2024-04-25 |
| BTC–BCH | 1 | 2% | 36 | 3% | 4.0 d | 0.031 | 0.26 | 2024-02-25 | 2024-02-25 |
| XRP–AVAX | 1 | 2% | 29 | 3% | 2.7 d | 0.031 | 0.99 | 2025-11-16 | 2025-11-16 |
| DOT–NEAR | 1 | 2% | 30 | 3% | 3.1 d | 0.035 | 0.69 | 2024-12-21 | 2024-12-21 |
| BTC–DOGE | 1 | 2% | 41 | 2% | 4.3 d | 0.039 | 0.28 | 2024-02-25 | 2024-02-25 |
| AVAX–BCH | 1 | 2% | 30 | 3% | 3.7 d | 0.041 | 1.14 | 2024-03-26 | 2024-03-26 |
| AVAX–DOT | 1 | 2% | 33 | 3% | 3.5 d | 0.043 | 1.27 | 2023-01-01 | 2023-01-01 |
| DOGE–OP | 1 | 2% | 21 | 5% | 4.7 d | 0.046 | 0.41 | 2024-02-25 | 2024-02-25 |
| AVAX–OP | 1 | 2% | 23 | 4% | 4.0 d | 0.054 | 0.73 | 2024-04-25 | 2024-04-25 |
| ADA–TIA | 1 | 2% | 7 | 14% | 3.1 d | 0.055 | 0.48 | 2024-11-21 | 2024-11-21 |
| AVAX–APT | 1 | 2% | 20 | 5% | 5.0 d | 0.060 | 0.85 | 2024-02-25 | 2024-02-25 |
| SOL–AVAX | 1 | 2% | 35 | 3% | 4.0 d | 0.062 | 1.16 | 2025-11-16 | 2025-11-16 |
| XRP–ARB | 1 | 2% | 15 | 7% | 3.2 d | 0.062 | 0.53 | 2025-10-17 | 2025-10-17 |
| BTC–NEAR | 1 | 2% | 30 | 3% | 3.9 d | 0.062 | 0.23 | 2024-02-25 | 2024-02-25 |
| LTC–ATOM | 1 | 2% | 10 | 10% | 4.1 d | 0.068 | 0.41 | 2024-02-25 | 2024-02-25 |
| ADA–UNI | 1 | 2% | 31 | 3% | 3.5 d | 0.070 | 0.43 | 2024-11-21 | 2024-11-21 |
| LTC–TIA | 1 | 2% | 7 | 14% | 3.3 d | 0.078 | 0.31 | 2025-07-19 | 2025-07-19 |
| XRP–TIA | 1 | 2% | 6 | 17% | 3.1 d | 0.078 | 0.36 | 2025-07-19 | 2025-07-19 |
| SOL–XRP | 1 | 2% | 30 | 3% | 4.2 d | 0.079 | 1.23 | 2025-10-17 | 2025-10-17 |
| ADA–AVAX | 1 | 2% | 34 | 3% | 3.5 d | 0.081 | 0.55 | 2024-12-21 | 2024-12-21 |
| DOGE–ADA | 1 | 2% | 38 | 3% | 4.5 d | 0.084 | 1.17 | 2024-03-26 | 2024-03-26 |
| DOGE–BCH | 1 | 2% | 34 | 3% | 3.5 d | 0.084 | 1.01 | 2024-03-26 | 2024-03-26 |
| AVAX–NEAR | 1 | 2% | 31 | 3% | 4.4 d | 0.093 | 0.74 | 2024-04-25 | 2024-04-25 |
| ETH–BCH | 1 | 2% | 32 | 3% | 3.5 d | 0.100 | 0.85 | 2024-07-24 | 2024-07-24 |

**54 of 202** pairs tested passed; 148 did not pass. The union of symbols gives 210
combinations and 8 never entered the test family (full list at the end).

## Jaccard between windows

Including empty windows (empty–empty counts as 1): mean 0.61, median 1.00, min 0.00, max
1.00.

Only pairs of windows, both non-empty (6): mean 0.24, median 0.24, min 0.00, max 0.58.

| Lag (windows) | Medium Jaccard (with gaps) | Medium Jaccard (no gaps) |
|---:|---:|---:|
| 1 | 0.61 | 0.24 |
| 2 | 0.49 | 0.10 |
| 3 | 0.48 | 0.03 |
| 4 | 0.49 | 0.02 |
| 5 | 0.45 | 0.06 |
| 6 | 0.46 | 0.03 |
| 7 | 0.47 | 0.02 |
| 8 | 0.46 | 0.02 |
| 9 | 0.47 | 0.00 |
| 10 | 0.48 | 0.00 |

## Sensitivity to thresholds

| Grilla | Pares/ventana | Distintos | SOL–ADA | AVAX–DOT | NEAR–UNI | ETH–XRP |
|---|---:|---:|---:|---:|---:|---:|
| ρ≥0.4 · q≤0.05 · HL≤3d | 0.49 | 14 | 0 | 0 | 0 | 0 |
| ρ≥0.4 · q≤0.05 · HL≤5d | 1.15 | 38 | 1 | 1 | 0 | 0 |
| ρ≥0.4 · q≤0.05 · HL≤8d | 1.27 | 41 | 1 | 2 | 0 | 0 |
| ρ≥0.4 · q≤0.10 · HL≤3d | 0.54 | 14 | 0 | 0 | 0 | 0 |
| ρ≥0.4 · q≤0.10 · HL≤5d | 1.73 | 52 | 1 | 1 | 0 | 0 |
| ρ≥0.4 · q≤0.10 · HL≤8d | 2.00 | 58 | 1 | 2 | 0 | 1 |
| ρ≥0.4 · q≤0.20 · HL≤3d | 0.66 | 18 | 0 | 0 | 0 | 0 |
| ρ≥0.4 · q≤0.20 · HL≤5d | 2.41 | 64 | 1 | 2 | 0 | 0 |
| ρ≥0.4 · q≤0.20 · HL≤8d | 3.15 | 84 | 1 | 3 | 0 | 1 |
| ρ≥0.5 · q≤0.05 · HL≤3d | 0.49 | 14 | 0 | 0 | 0 | 0 |
| ρ≥0.5 · q≤0.05 · HL≤5d | 1.17 | 38 | 1 | 1 | 0 | 0 |
| ρ≥0.5 · q≤0.05 · HL≤8d | 1.29 | 41 | 1 | 2 | 0 | 0 |
| ρ≥0.5 · q≤0.10 · HL≤3d | 0.54 | 14 | 0 | 0 | 0 | 0 |
| ρ≥0.5 · q≤0.10 · HL≤5d | 1.76 | 54 | 1 | 1 | 0 | 0 |
| ρ≥0.5 · q≤0.10 · HL≤8d | 2.02 | 60 | 1 | 2 | 0 | 1 |
| ρ≥0.5 · q≤0.20 · HL≤3d | 0.66 | 18 | 0 | 0 | 0 | 0 |
| ρ≥0.5 · q≤0.20 · HL≤5d | 2.49 | 65 | 1 | 2 | 0 | 0 |
| ρ≥0.5 · q≤0.20 · HL≤8d | 3.24 | 85 | 1 | 3 | 0 | 1 |
| ρ≥0.6 · q≤0.05 · HL≤3d | 0.41 | 12 | 0 | 0 | 0 | 0 |
| ρ≥0.6 · q≤0.05 · HL≤5d | 0.93 | 31 | 1 | 1 | 0 | 0 |
| ρ≥0.6 · q≤0.05 · HL≤8d | 1.00 | 33 | 1 | 2 | 0 | 0 |
| ρ≥0.6 · q≤0.10 · HL≤3d | 0.49 | 13 | 0 | 0 | 0 | 0 |
| ρ≥0.6 · q≤0.10 · HL≤5d | 1.51 | 45 | 1 | 1 | 0 | 0 |
| ρ≥0.6 · q≤0.10 · HL≤8d | 1.68 | 49 | 1 | 2 | 0 | 1 |
| ρ≥0.6 · q≤0.20 · HL≤3d | 0.59 | 16 | 0 | 0 | 0 | 0 |
| ρ≥0.6 · q≤0.20 · HL≤5d | 2.20 | 60 | 1 | 2 | 0 | 0 |
| ρ≥0.6 · q≤0.20 · HL≤8d | 2.76 | 74 | 1 | 3 | 0 | 1 |

Each cell on the right is how many of the windows that pair with that grid appears in.

## Null with common factor

100 synthetic panels with market factor and without cointegration. Panels with at least
one pass: **29** (29.0%). Total passes: **93**.

| Stage | Average per panel |
|---|---:|
| Pairs with ρ ≥ threshold | 112.5 |
| EG p ≤ 0,05 | 9.32 |
| q(BH) ≤ 0,10 | 1.76 |
| Pasan OU | 1.19 |
| Pasan todo | 0.930 |

Of the 93 passes, 40 have q ≤ 0.02 and 65 have q ≤ 0.06: the null also produces passes
with small q, not just on the edge of 0.10.

| Couple passing on a panel | Panels |
|---:|---:|
| 0 | 71 |
| 1 | 11 |
| 2 | 6 |
| 3 | 3 |
| 4 | 2 |
| 5 | 3 |
| 6 | 1 |
| 8 | 1 |
| 11 | 1 |
| 13 | 1 |

Panels with 4 or more pairs: **9/100** (9%).

Panels with 4 or more passes and all with q ≤ 0.06: **7/100**.

Pairs that appeared (top 10): SOL–DOT ×4, ADA–NEAR ×3, ATOM–OP ×3, DOGE–ATOM ×3,
DOT–ATOM ×3, LTC–BCH ×3, ADA–LTC ×2, ADA–OP ×2, ADA–UNI ×2, ATOM–APT ×2. In total, 63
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
| 1 d | 30 | 30 | 30 | 26 | 26 | 24 | **24 (80%)** | 63%–90% | 1.0 d |
| 2 d | 30 | 30 | 30 | 29 | 29 | 26 | **26 (87%)** | 70%–95% | 1.7 d |
| 4 d | 30 | 30 | 27 | 7 | 7 | 7 | **7 (23%)** | 12%–41% | 3.6 d |
| 8 d | 30 | 30 | 12 | 5 | 3 | 3 | **3 (10%)** | 3%–26% | 6.1 d |
| 15 d | 30 | 30 | 6 | 1 | 1 | 1 | **1 (3%)** | 1%–17% | 7.7 d |
| 30 d | 30 | 30 | 7 | 1 | 0 | 0 | **0 (0%)** | 0%–11% | 11.6 d |

## Walk-forward power

**12 active windows** (with at least a pair; it's a roof, not windows that necessarily
operate) out of 41 planned, 30 d each = 0.99 years. The 95% CI of the annualized Sharpe,
under iid windows, is ±2.22.

With the 41 planned the CI would be ±1.10; That number is a better case, not the one the
walk-forward will have with empty windows.

| True Annualized Sharpe | 5% power |
|---:|---:|
| 0.00 | 5% |
| 0.25 | 5% |
| 0.50 | 7% |
| 0.75 | 10% |
| 1.00 | 15% |
| 1.25 | 20% |
| 1.50 | 28% |
| 2.00 | 46% |
| 2.50 | 61% |
| 3.00 | 77% |
| 3.50 | 89% |
| 4.00 | 95% |

Minimum detectable Sharpe at 80%: **3.11**.

Active windows required at 80% power: SR 0.5 → 383, SR 1.0 → 96, SR 1.5 → 43.

## Veredicto

54 different pairs passed at least once; 0 appear in ≥30% of the 41 windows; 29/41 empty
windows and 148/202 tested pairs never passed; 8 combinations of the union were not
tested. SOL–ADA: 1/41 windows AVAX–DOT: 1/41 windows NEAR–UNI: 0/41 windows ETH–XRP:
0/41 windows Null: 29/100 panels with at least one pass (93 pairs); 40 with q≤0.02 and
65 with q≤0.06; 9/100 panels with 4 or more and 7/100 with 4 or more and all q≤0.06.
15/93 null passes (16%) have q in the baseline range (0.011–0.043). The most loaded
actual window had 19 pairs (2024-02-25). 7/100 panels of the null have 4 or more passes
with q≤0.06: a window of 4 pairs is not atypical. Detection power (generic lower bound):
23% with HL 4 d and 10% with HL 8 d. Walk-forward: 12 windows with selection of 41;
detects at 80% an annualized Sharpe ≥ 3.11 (95% CI ±2.22). They are a ceiling: if a pair
does not trade at its OOS, there are fewer windows and the low goes up; With 29/41
empty, the kill of 40 closed trades is difficult to achieve. With the 41 planned: ≥ 1.61
(CI ±1.10).

## Appendix: pairs that never passed

ADA–ATOM, ADA–ETH, ADA–LINK, ADA–POL, ADA–SUI, ADA–TRX, ADA–XRP, APT–ARB, APT–ATOM,
APT–BCH, APT–DOGE, APT–ETH, APT–LINK, APT–LTC, APT–NEAR, APT–OP, APT–SOL, APT–SUI,
APT–TIA, APT–TRX, APT–UNI, APT–XRP, ARB–ATOM, ARB–AVAX, ARB–BTC, ARB–ETH, ARB–LINK,
ARB–OP, ARB–SOL, ARB–SUI, ARB–TIA, ARB–TRX, ARB–UNI, ATOM–AVAX, ATOM–BCH, ATOM–DOT,
ATOM–ETH, ATOM–LINK, ATOM–NEAR, ATOM–SOL, ATOM–SUI, ATOM–TIA, ATOM–UNI, ATOM–XRP,
AVAX–DOGE, AVAX–ETH, AVAX–LINK, AVAX–POL, AVAX–SUI, AVAX–TIA, AVAX–TRX, AVAX–UNI,
BCH–DOT, BCH–LINK, BCH–NEAR, BCH–OP, BCH–POL, BCH–SOL, BCH–SUI, BCH–TIA, BCH–UNI,
BCH–XRP, BTC–POL, BTC–SOL, BTC–SUI, BTC–TIA, BTC–TRX, BTC–XRP, DOGE–DOT, DOGE–ETH,
DOGE–LINK, DOGE–NEAR, DOGE–POL, DOGE–SOL, DOGE–SUI, DOGE–TIA, DOGE–TRX, DOGE–UNI,
DOGE–XRP, DOT–ETH, DOT–LINK, DOT–LTC, DOT–OP, DOT–POL, DOT–SOL, DOT–SUI, DOT–TIA,
DOT–TRX, DOT–UNI, DOT–XRP, ETH–LINK, ETH–LTC, ETH–NEAR, ETH–OP, ETH–POL, ETH–SOL,
ETH–SUI, ETH–TIA, ETH–TRX, ETH–UNI, ETH–XRP, LINK–LTC, LINK–NEAR, LINK–OP, LINK–POL,
LINK–SOL, LINK–SUI, LINK–TIA, LINK–TRX, LINK–UNI, LINK–XRP, LTC–POL, LTC–SOL, LTC–SUI,
LTC–TRX, LTC–UNI, LTC–XRP, NEAR–OP, NEAR–POL, NEAR–SOL, NEAR–SUI, NEAR–TIA, NEAR–TRX,
NEAR–UNI, NEAR–XRP, OP–SOL, OP–SUI, OP–TIA, OP–TRX, OP–UNI, OP–XRP, POL–SOL, POL–SUI,
POL–UNI, POL–XRP, SOL–SUI, SOL–TIA, SOL–TRX, SOL–UNI, SUI–TIA, SUI–TRX, SUI–UNI,
SUI–XRP, TIA–TRX, TIA–UNI, TRX–UNI, TRX–XRP, UNI–XRP.

## Appendix: combinations without test

Combinations of the union that never coincided in a window with sufficient correlation
and therefore did not enter the test family: APT–POL, ARB–POL, ATOM–POL, ATOM–TRX,
BCH–TRX, OP–POL, POL–TIA, POL–TRX.

## Limits

- It is in-sample and daily: it does not say if there is an edge, it says if the selection is stable.
- The universe filter is applied at the beginning of each IS window (list, ADV and spot+perp); symbol binding may vary between windows.
- The null and power use a factor model adjusted to the entire history; It is funnel calibration, not an operable signal.
- The power curve uses a planted pair with β=1 and σ spread of 3%; It is not the exact power of each baseline pair, it is a detection curve.
- The Jaccard with gaps counts empty–empty as 1: that average is not a selection agreement; the mean across non-empty neighbors is reported above.
- `fraction` uses scheduled windows (includes empty ones); `fraction_tested` uses only the windows in which the pair arrived in the test family.
- This run is an explicit replay outside of the autopsy pre-record: it does not replace its frozen inputs nor feed D1–D5.
- The walk-forward power uses the windows with selection (12), not the planned 41. They are a roof: it has windows with at least a pair, not windows that necessarily operate; if a pair does not reach z=2 in its OOS, there are fewer of them and the detectable minimum is even higher. Assumes windows iid.

# Estabilidad de la selección — 2023-01-01 + 41 ventanas

*Generado 2026-11-29 03:39 UTC · commit `0f78bca` + cambios locales · run `run-743c8a5c718d4025` · okx/perp · IS 180 d, paso 30 d*

Screening in-sample repetido en cada ventana. No hay OOS, no hay costes y no se congela ningún parámetro: mide si la selección es estable, no si hay edge.

## Parámetros

| Parámetro | Valor |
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

Universo declarado: 23 símbolos (BTC, ETH, SOL, XRP, DOGE, ADA, AVAX, LINK, DOT, LTC, BCH, TRX, ATOM, NEAR, APT, SUI, SEI, TIA, INJ, ARB, OP, POL, UNI); filtro de listado/ADV por ventana: sí. Unión efectiva: 21 símbolos (ADA, APT, ARB, ATOM, AVAX, BCH, BTC, DOGE, DOT, ETH, LINK, LTC, NEAR, OP, POL, SOL, SUI, TIA, TRX, UNI, XRP).

## Reproducción

```bash
pares stability --from 2023-01-01 --windows 41 --universe-filter --grid --null-reps 100 --power-reps 30 --placebo-reps 20 --report docs/studies/stability-2026-11-29.md --output data/reports/stability_okx_perp_2023-01-01_41w_universe.json
```

Semilla 7 · placebo 8 · potencia 9 · nulo 100 reps · potencia 30 reps · placebo 20 · bloque del bootstrap 10 · grilla True.

## Por ventana

41 ventanas · media 1.76 pares · mediana 0 · máx 19 · 29 vacías.

| # | Inicio | Símbolos | ρ | EG | BH | OU | ADF/KPSS | Pasan |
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

Un par cuenta como presente si pasa el embudo completo en esa ventana. `tested` es en cuántas ventanas llegó a la familia de tests (ρ ≥ min_corr).

| Par | Ventanas | % 41 | Tested | % tested | HL mediana | q mediana | β mediana | Primera | Última |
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

Pasaron **54 de 202** pares testeados; 148 no pasaron. La unión de símbolos da 210 combinaciones y 8 nunca entraron a la familia de tests (lista completa al final).

## Jaccard entre ventanas

Incluyendo ventanas vacías (vacío–vacío cuenta como 1): media 0.61, mediana 1.00, mín 0.00, máx 1.00.

Solo pares de ventanas ambas no vacías (6): media 0.24, mediana 0.24, mín 0.00, máx 0.58.

| Lag (ventanas) | Jaccard medio (con vacíos) | Jaccard medio (sin vacíos) |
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

## Sensibilidad a los umbrales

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

Cada celda de la derecha es en cuántas de las ventanas aparece ese par con esa grilla.

## Nulo con factor común

100 paneles sintéticos con factor de mercado y sin cointegración. Paneles con al menos un pase: **29** (29.0%). Pases totales: **93**.

| Etapa | Media por panel |
|---|---:|
| Pares con ρ ≥ umbral | 112.5 |
| EG p ≤ 0,05 | 9.32 |
| q(BH) ≤ 0,10 | 1.76 |
| Pasan OU | 1.19 |
| Pasan todo | 0.930 |

De los 93 pases, 40 tienen q ≤ 0,02 y 65 q ≤ 0,06: el nulo también produce pases con q chico, no solo al borde del 0,10.

| Pares que pasan en un panel | Paneles |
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

Paneles con 4 o más pares: **9/100** (9%).

Paneles con 4 o más pases y todos con q ≤ 0,06: **7/100**.

Pares que aparecieron (top 10): SOL–DOT ×4, ADA–NEAR ×3, ATOM–OP ×3, DOGE–ATOM ×3, DOT–ATOM ×3, LTC–BCH ×3, ADA–LTC ×2, ADA–OP ×2, ADA–UNI ×2, ATOM–APT ×2. En total, 63 pares distintos.

Placebo con caminatas independientes: 0.0 pares pasan el filtro de correlación y 0 el embudo. Confirma que ese nulo sería vacuo: el pre-filtro lo elimina antes de testear.

## Potencia

Par plantado como `y = β·x + s`, con `s` AR(1) de half-life conocido. Cada fila es la tasa de detección sobre las repeticiones indicadas.

La curva es una cota inferior genérica (β=1, σ del spread 3 %), no la potencia exacta de cada par del baseline.

| HL plantado | Reps | ρ | EG | BH | OU | ADF/KPSS | Detectado | IC 95 % | HL estimada |
|---:|---:|---:|---:|---:|---:|---:|---:|---|---:|
| 1 d | 30 | 30 | 30 | 26 | 26 | 24 | **24 (80%)** | 63%–90% | 1.0 d |
| 2 d | 30 | 30 | 30 | 29 | 29 | 26 | **26 (87%)** | 70%–95% | 1.7 d |
| 4 d | 30 | 30 | 27 | 7 | 7 | 7 | **7 (23%)** | 12%–41% | 3.6 d |
| 8 d | 30 | 30 | 12 | 5 | 3 | 3 | **3 (10%)** | 3%–26% | 6.1 d |
| 15 d | 30 | 30 | 6 | 1 | 1 | 1 | **1 (3%)** | 1%–17% | 7.7 d |
| 30 d | 30 | 30 | 7 | 1 | 0 | 0 | **0 (0%)** | 0%–11% | 11.6 d |

## Potencia del walk-forward

**12 ventanas activas** (con al menos un par; es un techo, no ventanas que necesariamente operan) de 41 planificadas, 30 d cada una = 0.99 años. El IC 95 % del Sharpe anualizado, bajo ventanas iid, es ±2.22.

Con las 41 planificadas el IC sería ±1.10; ese número es un mejor caso, no el que va a tener el walk-forward con las ventanas vacías.

| Sharpe anualizado verdadero | Potencia al 5 % |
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

Sharpe mínimo detectable al 80 %: **3.11**.

Ventanas activas necesarias al 80 % de potencia: SR 0.5 → 383, SR 1.0 → 96, SR 1.5 → 43.

## Veredicto

54 pares distintos pasaron al menos una vez; 0 aparecen en ≥30 % de las 41 ventanas; 29/41 ventanas vacías y 148/202 pares testeados nunca pasaron; 8 combinaciones de la unión no se testearon. SOL–ADA: 1/41 ventanas AVAX–DOT: 1/41 ventanas NEAR–UNI: 0/41 ventanas ETH–XRP: 0/41 ventanas Nulo: 29/100 paneles con al menos un pase (93 pares); 40 con q≤0,02 y 65 con q≤0,06; 9/100 paneles con 4 o más y 7/100 con 4 o más y todos q≤0,06. 15/93 pases del nulo (16%) tienen q en el rango del baseline (0.011–0.043). La ventana real más cargada tuvo 19 pares (2024-02-25). 7/100 paneles del nulo tienen 4 o más pases con q≤0,06: una ventana de 4 pares no es atípica. Potencia de detección (cota inferior genérica): 23% con HL 4 d y 10% con HL 8 d. Walk-forward: 12 ventanas con selección de 41; detecta al 80 % un Sharpe anualizado ≥ 3.11 (IC 95 % ±2.22). Son un techo: si un par no opera en su OOS, hay menos ventanas y el mínimo sube; con 29/41 vacías, el kill de 40 trades cerrados es difícil de alcanzar. Con las 41 planned: ≥ 1.61 (IC ±1.10).

## Apéndice: pares que nunca pasaron

ADA–ATOM, ADA–ETH, ADA–LINK, ADA–POL, ADA–SUI, ADA–TRX, ADA–XRP, APT–ARB, APT–ATOM, APT–BCH, APT–DOGE, APT–ETH, APT–LINK, APT–LTC, APT–NEAR, APT–OP, APT–SOL, APT–SUI, APT–TIA, APT–TRX, APT–UNI, APT–XRP, ARB–ATOM, ARB–AVAX, ARB–BTC, ARB–ETH, ARB–LINK, ARB–OP, ARB–SOL, ARB–SUI, ARB–TIA, ARB–TRX, ARB–UNI, ATOM–AVAX, ATOM–BCH, ATOM–DOT, ATOM–ETH, ATOM–LINK, ATOM–NEAR, ATOM–SOL, ATOM–SUI, ATOM–TIA, ATOM–UNI, ATOM–XRP, AVAX–DOGE, AVAX–ETH, AVAX–LINK, AVAX–POL, AVAX–SUI, AVAX–TIA, AVAX–TRX, AVAX–UNI, BCH–DOT, BCH–LINK, BCH–NEAR, BCH–OP, BCH–POL, BCH–SOL, BCH–SUI, BCH–TIA, BCH–UNI, BCH–XRP, BTC–POL, BTC–SOL, BTC–SUI, BTC–TIA, BTC–TRX, BTC–XRP, DOGE–DOT, DOGE–ETH, DOGE–LINK, DOGE–NEAR, DOGE–POL, DOGE–SOL, DOGE–SUI, DOGE–TIA, DOGE–TRX, DOGE–UNI, DOGE–XRP, DOT–ETH, DOT–LINK, DOT–LTC, DOT–OP, DOT–POL, DOT–SOL, DOT–SUI, DOT–TIA, DOT–TRX, DOT–UNI, DOT–XRP, ETH–LINK, ETH–LTC, ETH–NEAR, ETH–OP, ETH–POL, ETH–SOL, ETH–SUI, ETH–TIA, ETH–TRX, ETH–UNI, ETH–XRP, LINK–LTC, LINK–NEAR, LINK–OP, LINK–POL, LINK–SOL, LINK–SUI, LINK–TIA, LINK–TRX, LINK–UNI, LINK–XRP, LTC–POL, LTC–SOL, LTC–SUI, LTC–TRX, LTC–UNI, LTC–XRP, NEAR–OP, NEAR–POL, NEAR–SOL, NEAR–SUI, NEAR–TIA, NEAR–TRX, NEAR–UNI, NEAR–XRP, OP–SOL, OP–SUI, OP–TIA, OP–TRX, OP–UNI, OP–XRP, POL–SOL, POL–SUI, POL–UNI, POL–XRP, SOL–SUI, SOL–TIA, SOL–TRX, SOL–UNI, SUI–TIA, SUI–TRX, SUI–UNI, SUI–XRP, TIA–TRX, TIA–UNI, TRX–UNI, TRX–XRP, UNI–XRP.

## Apéndice: combinaciones sin test

Combinaciones de la unión que nunca coincidieron en una ventana con correlación suficiente y por eso no entraron a la familia de tests: APT–POL, ARB–POL, ATOM–POL, ATOM–TRX, BCH–TRX, OP–POL, POL–TIA, POL–TRX.

## Límites

- Es in-sample y diario: no dice si hay edge, dice si la selección es estable.
- El filtro de universo se aplica al inicio de cada ventana IS (listado, ADV y spot+perp); la unión de símbolos puede variar entre ventanas.
- El nulo y la potencia usan un modelo de factores ajustado a toda la historia; es calibración del embudo, no una señal operable.
- La curva de potencia usa un par plantado con β=1 y σ del spread de 3 %; no es la potencia exacta de cada par del baseline, es una curva de detección.
- El Jaccard con vacíos cuenta vacío–vacío como 1: esa media no es acuerdo de selección; la media entre vecinas no vacías se reporta arriba.
- `fraction` usa las ventanas planificadas (incluye las vacías); `fraction_tested` usa solo las ventanas en que el par llegó a la familia de tests.
- Esta corrida es una repetición explícita fuera del pre-registro de autopsia: no reemplaza sus inputs congelados ni alimenta D1–D5.
- La potencia del walk-forward usa las ventanas con selección (12), no las 41 planificadas. Son un techo: cuenta ventanas con al menos un par, no ventanas que necesariamente operan; si un par no alcanza z=2 en su OOS, hay menos y el mínimo detectable es aún más alto. Asume ventanas iid.

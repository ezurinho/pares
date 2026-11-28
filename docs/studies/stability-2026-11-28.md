# Estabilidad de la selección — 2023-01-01 + 41 ventanas

*Generado 2026-11-28 · commit `18edc12` · okx/perp · IS 180 d, paso 30 d*

Screening in-sample repetido en cada ventana. No hay OOS, no hay costes y no se congela ningún parámetro: mide si la selección es estable, no si hay edge.

## Parámetros

| Parámetro | Valor |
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

Universo: 15 símbolos (BTC, ETH, SOL, XRP, DOGE, ADA, AVAX, LINK, DOT, LTC, BCH, TRX, ATOM, NEAR, UNI).

## Reproducción

```bash
pares stability --from 2023-01-01 --windows 41 --symbols BTC,ETH,SOL,XRP,DOGE,ADA,AVAX,LINK,DOT,LTC,BCH,TRX,ATOM,NEAR,UNI --grid --null-reps 100 --power-reps 30 --placebo-reps 20 --report docs/studies/stability-2026-11-28.md
```

Semilla 7 · placebo 8 · potencia 9 · nulo 100 reps · potencia 30 reps · placebo 20 · bloque del bootstrap 10 · grilla True.

## Por ventana

41 ventanas · media 1.05 pares · mediana 0 · máx 15 · 30 vacías.

| # | Inicio | Símbolos | ρ | EG | BH | OU | ADF/KPSS | Pasan |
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

Un par cuenta como presente si pasa el embudo completo en esa ventana. `tested` es en cuántas ventanas llegó a la familia de tests (ρ ≥ min_corr).

| Par | Ventanas | % | Tested | HL mediana | q mediana | β mediana | Primera | Última |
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

Pasaron **34 de 105** pares posibles; 71 nunca pasaron (lista completa al final).

## Jaccard entre ventanas

Incluyendo ventanas vacías (vacío–vacío cuenta como 1): media 0.61, mediana 1.00, mín 0.00, máx 1.00.

Solo pares de ventanas ambas no vacías (4): media 0.34, mediana 0.32, mín 0.05, máx 0.67.

| Lag (ventanas) | Jaccard medio (con vacíos) | Jaccard medio (sin vacíos) |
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

## Sensibilidad a los umbrales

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

Cada celda de la derecha es en cuántas de las ventanas aparece ese par con esa grilla.

## Nulo con factor común

100 paneles sintéticos con factor de mercado y sin cointegración. Paneles con al menos un pase: **31** (31.0%). Pases totales: **88**.

| Etapa | Media por panel |
|---|---:|
| Pares con ρ ≥ umbral | 86.8 |
| EG p ≤ 0,05 | 7.11 |
| q(BH) ≤ 0,10 | 1.50 |
| Pasan OU | 1.45 |
| Pasan todo | 0.880 |

De los 88 pases, 34 tienen q ≤ 0,02 y 54 q ≤ 0,06: el nulo también produce pases con q chico, no solo al borde del 0,10.

| Pares que pasan en un panel | Paneles |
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

Paneles con 4 o más pares: **7/100** (7%).

Paneles con 4 o más pases y todos con q ≤ 0,06: **6/100**.

Pares que aparecieron (top 10): SOL–DOT ×4, ADA–NEAR ×3, DOGE–ADA ×3, DOGE–ATOM ×3, DOT–ATOM ×3, LTC–BCH ×3, XRP–ADA ×3, XRP–ATOM ×3, ADA–LTC ×2, ADA–UNI ×2. En total, 59 pares distintos.

Placebo con caminatas independientes: 0.0 pares pasan el filtro de correlación y 0 el embudo. Confirma que ese nulo sería vacuo: el pre-filtro lo elimina antes de testear.

## Potencia

Par plantado como `y = β·x + s`, con `s` AR(1) de half-life conocido. Cada fila es la tasa de detección sobre las repeticiones indicadas.

La curva es una cota inferior genérica (β=1, σ del spread 3 %), no la potencia exacta de cada par del baseline.

| HL plantado | Reps | ρ | EG | BH | OU | ADF/KPSS | Detectado | IC 95 % | HL estimada |
|---:|---:|---:|---:|---:|---:|---:|---:|---|---:|
| 1 d | 30 | 30 | 30 | 27 | 27 | 25 | **25 (83%)** | 66%–93% | 1.0 d |
| 2 d | 30 | 30 | 30 | 28 | 28 | 25 | **25 (83%)** | 66%–93% | 1.7 d |
| 4 d | 30 | 30 | 27 | 8 | 8 | 8 | **8 (27%)** | 14%–44% | 3.6 d |
| 8 d | 30 | 30 | 12 | 5 | 4 | 4 | **4 (13%)** | 5%–30% | 6.1 d |
| 15 d | 30 | 30 | 6 | 1 | 1 | 1 | **1 (3%)** | 1%–17% | 7.7 d |
| 30 d | 30 | 30 | 7 | 1 | 1 | 1 | **1 (3%)** | 1%–17% | 11.6 d |

## Potencia del walk-forward

**11 ventanas activas** (con al menos un par; es un techo, no ventanas que necesariamente operan) de 41 planificadas, 30 d cada una = 0.90 años. El IC 95 % del Sharpe anualizado, bajo ventanas iid, es ±2.34.

Con las 41 planificadas el IC sería ±1.10; ese número es un mejor caso, no el que va a tener el walk-forward con las ventanas vacías.

| Sharpe anualizado verdadero | Potencia al 5 % |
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

Sharpe mínimo detectable al 80 %: **3.29**.

Ventanas activas necesarias al 80 % de potencia: SR 0.5 → 383, SR 1.0 → 96, SR 1.5 → 43.

## Veredicto

34 pares distintos pasaron al menos una vez; 0 aparecen en ≥30 % de las 41 ventanas. SOL–ADA 1/41, AVAX–DOT 2/41, NEAR–UNI 1/41, ETH–XRP 1/41; 30 de 41 ventanas no seleccionan ningún par, así que el walk-forward quedaría sin operaciones la mayor parte del tiempo. El nulo con factor común produjo al menos un par en 31/100 paneles (88 pares); 34 de esos pases tienen q ≤ 0,02 y 54 q ≤ 0,06. Hubo 7/100 paneles con 4 o más pases y 6/100 con 4 o más y todos q ≤ 0,06: los q del baseline (0,013–0,060) caen dentro de lo que produce el nulo, así que esa ventana de 4 pares no se distingue de ruido. En el nulo, 25/88 pases (28 %) tienen q en el rango del baseline (0.013–0.060). La ventana más cargada tuvo 15 pares (2024-02-25), fuera del rango observado en 100 paneles del nulo (máx 9); puede ser un régimen real o un nulo que subestima la dependencia, pero es un episodio, no un conjunto estable. Potencia de detección (cota inferior genérica): 83 % con HL 1–2 d, 27 % con 4 d y 13 % con 8 d. Walk-forward: 11 ventanas con selección de 41; solo detecta al 80 % un Sharpe anualizado ≥ 3.29 (IC 95 % ±2.34). Son un techo: si un par no opera en su OOS hay menos ventanas y el mínimo sube; con 30/41 vacías, el kill de 40 trades cerrados es difícil de alcanzar. Con las 41 planned el mínimo sería 1.61 (IC ±1.10), pero ese es un mejor caso que el propio estudio desmiente.

## Apéndice: pares que nunca pasaron

ADA–ATOM, ADA–AVAX, ADA–ETH, ADA–LINK, ADA–TRX, ADA–UNI, ADA–XRP, ATOM–AVAX, ATOM–ETH, ATOM–LINK, ATOM–NEAR, ATOM–SOL, ATOM–TRX, ATOM–UNI, ATOM–XRP, AVAX–DOGE, AVAX–ETH, AVAX–LINK, AVAX–NEAR, AVAX–TRX, AVAX–UNI, BCH–DOT, BCH–ETH, BCH–LINK, BCH–NEAR, BCH–SOL, BCH–TRX, BCH–UNI, BCH–XRP, BTC–SOL, BTC–TRX, BTC–XRP, DOGE–DOT, DOGE–ETH, DOGE–LINK, DOGE–NEAR, DOGE–SOL, DOGE–TRX, DOGE–UNI, DOGE–XRP, DOT–ETH, DOT–LINK, DOT–LTC, DOT–SOL, DOT–TRX, DOT–UNI, DOT–XRP, ETH–LINK, ETH–LTC, ETH–NEAR, ETH–SOL, ETH–UNI, LINK–LTC, LINK–NEAR, LINK–SOL, LINK–TRX, LINK–UNI, LINK–XRP, LTC–SOL, LTC–TRX, LTC–UNI, LTC–XRP, NEAR–SOL, NEAR–TRX, NEAR–XRP, SOL–TRX, SOL–UNI, SOL–XRP, TRX–UNI, TRX–XRP, UNI–XRP.

## Límites

- Es in-sample y diario: no dice si hay edge, dice si la selección es estable.
- El estudio se corrió con un universo fijo de 15 símbolos (pre-#3). `screen` ya
  aplica la regla de listado/ADV por ventana, pero estas 41 ventanas no se
  re-corrieron: los conteos son pre-universo. Con el universo del diseño, UNI
  sale por ADV y NEAR–UNI no pertenece al set actual.
- El nulo y la potencia usan un modelo de factores ajustado a toda la historia; es calibración del embudo, no una señal operable.
- La curva de potencia usa un par plantado con β=1 y σ del spread de 3 %; no es la potencia exacta de cada par del baseline, es una curva de detección.
- El Jaccard con vacíos cuenta vacío–vacío como 1: la media 0,61 no es acuerdo de selección. La media entre vecinas no vacías es 0,34.
- La potencia del walk-forward usa las ventanas con selección (11), no las 41 planificadas. Son un techo: cuenta ventanas con al menos un par, no ventanas que necesariamente operan; si un par no alcanza z=2 en su OOS, hay menos y el mínimo detectable es aún más alto. Asume ventanas iid.

# Walk-forward OOS con costes, nulo y funding

Generado: 2026-11-28 23:15 UTC · commit base `671d8c3` · paper, `live_enabled=false`.
Pre-registro: `docs/preregistration.md` · enmienda de horizonte: `docs/decisions/walkforward-horizon-2026-11-28.md`.

Plan: 41 ventanas, IS 180 d, OOS 30 d, paso 30 d; OOS 2023-06-30 → 2026-11-11. β, μ y σ se congelan en la IS; el z se estima sobre el spread horario; el fill va al open de la barra siguiente.

Horizonte activo de la estrategia: 12 de 41 ventanas, hasta 2026-06-13 (1080 días OOS). El nulo y BTC se recortan al mismo horizonte para que el percentil sea comparable.
Kill: desactivado (diagnóstico).

## Resultado base

| Métrica | Base | Estrés 2× slippage | Delay 2 barras |
|---|---:|---:|---:|
| Neto | -9,496.30 USD | -10,368.91 USD | -5,571.88 USD |
| Retorno total | -47.48% | -51.84% | -27.86% |
| Sharpe anualizado | -5.92 | -6.34 | -4.18 |
| Sortino | -6.05 | -6.37 | -4.65 |
| MaxDD MTM | 47.55% | 51.91% | 27.99% |
| Calmar | -0.41 | -0.42 | -0.37 |
| Trades | 2178 | 2178 | 1130 |
| Hit rate | 32.64% | 30.81% | 38.67% |
| Holding medio | 0.26 d | 0.26 d | 0.49 d |
| Half-life IS / OOS (mediana) | 3.42 / 5.91 d | 3.42 / 5.91 d | 3.42 / 5.91 d |
| Neto/costes | -1.18 | -1.16 | -1.15 |

Costes base: fees 6,380.74 USD, slippage 1,276.88 USD, funding -362.71 USD. Bruto -1,475.97 USD; neto -9,496.30 USD. Turnover 53.91× el capital por año (una pata; ambas patas duplican el giro).

Con funding realizado donde hay cobertura completa, el neto es -9,496.30 USD (delta 0.00 USD contra el conservador).

## Primer resultado OOS

Ventana 0: OOS 2023-06-30 → 2023-07-30 · 13 símbolos · 2 pares en el shortlist · neto -1,247.74 USD · 261 trades · MaxDD 1,274.58 USD.

| Par | β | Half-life IS | q |
|---|---:|---:|---:|
| SOL–ADA | 1.10 | 4.06 d | 0.011 |
| AVAX–DOT | 1.27 | 3.51 d | 0.043 |

## Nulo integrado

El nulo usa las mismas reglas y costes y se recorta al mismo horizonte activo que la estrategia. `random_pairs` elige pares al azar entre los candidatos de cada ventana y conserva las señales reales; `random_all` también aleatoriza entradas y lados, con la probabilidad de entrada observada en la estrategia.

| Nulo | Reps | Percentil neto | p (neto) | Percentil Sharpe | p (Sharpe) | Mediana neto | P95 neto | Mejor neto | Sin trades |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Pares aleatorios | 20 | 25.00% | 0.762 | 25.00% | 0.762 | -37.58% | -31.09% | -26.98% | 0 |
| Entradas y lados aleatorios | 20 | 10.00% | 0.905 | 20.00% | 0.810 | -34.27% | -19.19% | -17.45% | 0 |

La estrategia queda en el percentil 25.00% del nulo de pares aleatorios y en el 10.00% del nulo que también aleatoriza entradas y lados. Un percentil bajo (cerca de 0) significa que la estrategia quedó peor que casi todos los nulos; un percentil alto, por sí solo, tampoco alcanza si el IC bootstrap incluye cero.

## Bootstrap y benchmark

Bootstrap por bloques de 10 días, 500 repeticiones: Sharpe IC 95 % [-7.78, -4.22], mediana -5.94; retorno IC 95 % [-61.37%, -30.87%].

BTC buy-and-hold en el mismo tramo OOS: retorno 111.60%, Sharpe 0.77, MaxDD 52.88%, neto 22,320.80 USD sobre el capital inicial.

## Funding

Eventos de funding por pata: 0 realizados de 3288 (0.00%). Ventanas con algún evento realizado: 0/41. Funding conservador: -362.71 USD. Tasa de funding por 8 h que lleva el neto a cero: -25.18 pb.

La mayor parte del OOS no tiene historia de funding completa. El modelo conservador cobra la tasa adversa a ambas patas; la columna realizada solo reemplaza ese supuesto cuando el intervalo entero está cubierto. No se mezclan tasas dentro de un mismo intervalo.

## Kill criteria

| Criterio | Estado | Detalle |
|---|---|---|
| Muestra mínima de trades cerrados | cumple | 2178 de 40 |
| Días OOS | cumple | 1080 de 60 |
| Drawdown máximo | no cumple | 9,523.15 USD de 1,000.00 USD |
| Neto/costes | no cumple | -1.18 de 2.00 |

Kill global: **no cumple** (Drawdown máximo; Neto/costes)
El drawdown del kill se mide en USD desde el pico de equity de la corrida; el MaxDD porcentual usa ese mismo pico como denominador.

## Veredicto

Sin edge OOS: el neto de la estrategia es negativo después de costes. No se promueve ninguna variante.

## Límites

- Funding conservador en casi todo el OOS: solo las ventanas con cobertura completa usan tasa realizada.
- El stop y el time-stop se evalúan al cierre y se llenan al open siguiente; no hay stop intrabar.
- El benchmark BTC es buy-and-hold sin costes, no una cartera operada.
- El nulo random_all usa las probabilidades de entrada observadas en la estrategia, no una distribución independiente perfecta.
- El gate y el universo no se cambiaron en este estudio.
- No se implementaron el drawdown por par ni el margen libre mínimo: el kill usa el drawdown agregado y la muestra mínima.
- El pre-registro está en docs/preregistration.md y se incorporó en el mismo commit que el motor, después de la corrida; no es un pre-registro commiteado antes de mirar OOS.

Este reporte no cambia el gate ni el universo. La corrida es paper: no hay ruta de ejecución real, credenciales ni órdenes.

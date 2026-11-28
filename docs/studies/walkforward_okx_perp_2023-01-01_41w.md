# Walk-forward OOS con costes, nulo y funding

Generado: 2026-11-28 22:31 UTC · commit base `671d8c3` · paper, `live_enabled=false`.
Pre-registro: `docs/preregistration.md` · enmienda de horizonte: `docs/decisions/walkforward-horizon-2026-11-28.md`.

Plan: 41 ventanas, IS 180 d, OOS 30 d, paso 30 d; OOS 2023-06-30 → 2026-11-11. β, μ y σ se congelan en la IS; el z se estima sobre el spread horario; el fill va al open de la barra siguiente.

Horizonte activo de la estrategia: 1 de 41 ventanas, hasta 2023-07-24 (24 días OOS). El nulo y BTC se recortan al mismo horizonte para que el percentil sea comparable.
Kill: activo.

## Resultado base

| Métrica | Base | Estrés 2× slippage | Delay 2 barras |
|---|---:|---:|---:|
| Neto | -977.18 USD | -981.02 USD | -234.10 USD |
| Retorno total | -4.89% | -4.91% | -1.17% |
| Sharpe anualizado | -19.22 | -19.17 | -4.82 |
| Sortino | -13.85 | -13.83 | -5.78 |
| MaxDD MTM | 5.01% | 5.03% | 1.47% |
| Calmar | -10.51 | -10.90 | -10.96 |
| Trades | 195 | 179 | 101 |
| Hit rate | 30.26% | 30.73% | 41.58% |
| Holding medio | 0.14 d | 0.14 d | 0.26 d |
| Half-life IS / OOS (mediana) | 4.06 / 4.66 d | 4.06 / 4.66 d | 4.06 / 4.66 d |
| Neto/costes | -1.30 | -1.22 | -0.60 |

Costes base: fees 615.37 USD, slippage 123.13 USD, funding -13.18 USD. Bruto -225.50 USD; neto -977.18 USD. Turnover 229.97× el capital por año (una pata; ambas patas duplican el giro).

Con funding realizado donde hay cobertura completa, el neto es -977.18 USD (delta 0.00 USD contra el conservador).

## Primer resultado OOS

Ventana 0: OOS 2023-06-30 → 2023-07-30 · 13 símbolos · 2 pares en el shortlist · neto -977.18 USD · 195 trades · MaxDD 1,000.81 USD.

| Par | β | Half-life IS | q |
|---|---:|---:|---:|
| SOL–ADA | 1.10 | 4.06 d | 0.011 |
| AVAX–DOT | 1.27 | 3.51 d | 0.043 |

## Nulo integrado

El nulo usa las mismas reglas y costes y se recorta al mismo horizonte activo que la estrategia. `random_pairs` elige pares al azar entre los candidatos de cada ventana y conserva las señales reales; `random_all` también aleatoriza entradas y lados, con la probabilidad de entrada observada en la estrategia.

| Nulo | Reps | Percentil neto | p (neto) | Percentil Sharpe | p (Sharpe) | Mediana neto | P95 neto | Mejor neto | Sin trades |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Pares aleatorios | 100 | 2.00% | 0.980 | 4.26% | 0.958 | -1.23% | 1.05% | 1.49% | 6 |
| Entradas y lados aleatorios | 100 | 1.00% | 0.990 | 3.41% | 0.966 | -0.60% | 1.05% | 1.69% | 12 |

La estrategia queda en el percentil 2.00% del nulo de pares aleatorios y en el 1.00% del nulo que también aleatoriza entradas y lados. Un percentil bajo (cerca de 0) significa que la estrategia quedó peor que casi todos los nulos; un percentil alto, por sí solo, tampoco alcanza si el IC bootstrap incluye cero.

## Bootstrap y benchmark

Bootstrap por bloques de 10 días, 1000 repeticiones: Sharpe IC 95 % [-30.45, -14.76], mediana -22.02; retorno IC 95 % [-7.17%, -3.88%].

BTC buy-and-hold en el mismo tramo OOS: retorno -4.15%, Sharpe -2.10, MaxDD 7.73%, neto -830.56 USD sobre el capital inicial.

## Funding

Eventos de funding por pata: 0 realizados de 128 (0.00%). Ventanas con algún evento realizado: 0/41. Funding conservador: -13.18 USD. Tasa de funding por 8 h que lleva el neto a cero: -73.16 pb.

La mayor parte del OOS no tiene historia de funding completa. El modelo conservador cobra la tasa adversa a ambas patas; la columna realizada solo reemplaza ese supuesto cuando el intervalo entero está cubierto. No se mezclan tasas dentro de un mismo intervalo.

## Kill criteria

| Criterio | Estado | Detalle |
|---|---|---|
| Muestra mínima de trades cerrados | cumple | 195 de 40 |
| Días OOS | no cumple | 24 de 60 |
| Drawdown máximo | no cumple | 1,004.02 USD de 1,000.00 USD |
| Neto/costes | no cumple | -1.30 de 2.00 |

Kill global: **no cumple** (Días OOS; Drawdown máximo; Neto/costes)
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

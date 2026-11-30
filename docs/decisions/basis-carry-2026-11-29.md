# Basis y funding carry — evaluación y decisión

**Fecha:** 2026-11-29. **Modo:** paper, `live_enabled=false`. **Estado:** línea
separada **pre-registrada y no activa**; no se abre capital, estrategia histórica
ni ruta de órdenes.

## Pregunta y veredicto

¿Conviene abrir basis/funding carry como línea separada, sabiendo que la
cobertura de funding es corta y que necesita su propio pre-registro?

**Sí para una línea separada de investigación prospectiva; no para un backtest
histórico ni para una estrategia operable.** Si «abrir» significa asignar
capital o promover una estrategia, la respuesta es **no** con la evidencia
actual. Si significa estudiar el carry con reglas congeladas y recolección hacia
adelante, la respuesta es **sí**, en paper y con el pre-registro
[`docs/preregistration-basis-carry.md`](../preregistration-basis-carry.md).

La razón es doble: el basis por sí solo no cubre los costes, y el funding
realizado solo existe para 89 días de OKX (2 ventanas OOS completas de 41). Eso
alcanza para justificar una observación prospectiva, no para afirmar edge.

## Cobertura de funding

Medición sobre `data/lake/okx/perp/*/funding.parquet` al 2026-11-29:

| Hecho | Valor |
|---|---:|
| Series OKX con funding | 23 |
| Ventana | 2026-08-31 04:00 a 2026-11-28 16:00 UTC |
| Días | 89,5 en total; 89,3 en las series de 8 h |
| Contratos 8 h | 20 series × 269 pagos = 5.380 |
| Contratos 4 h | 3 series (POL, SEI, TIA) × 538 pagos = 1.614 |
| Series con tasa media positiva | 17/23 |
| Tasa anualizada mediana | 2,3 % |
| Tasa anualizada media | 1,1 % |
| Rango anualizado | −20,0 % (TRX) a +6,2 % (UNI) |
| Gate BTC, control | 2026-06-02 a 2026-11-28, 179 d, 4,0 % anualizado, 83 % positivo |

En las 41 ventanas OOS del diseño, **2 tienen funding completo, 1 parcial y 38
ninguno**; en las IS, **0 completa, 2 parcial y 39 ninguna**. Gate solo cubre
BTC. No hay funding OKX antes de 2026-08-31 —tampoco en enero–agosto de 2026—:
cualquier número anterior sería un supuesto, no evidencia histórica.

La persistencia del signo es alta (0,65–0,84 entre pagos consecutivos; AR(1)
0,29–0,67), pero el régimen cambia: en los últimos 30 días, 11 de 23 series
tienen tasa media negativa. Eso permite una regla prospectiva, no una
extrapolación de los 89 días.

## Basis solo: no cubre costes

Basis diario `perp/spot − 1` en OKX, 2023-01-01 a 2026-11-28, 23 símbolos:

| Métrica | Promedio por símbolo | Pooled (30.317 días) |
|---|---:|---:|
| Media | −3,70 pb | −3,23 pb |
| Mediana | −3,29 pb | −2,63 pb |
| Amplitud media absoluta | 5,66 pb | 5,25 pb |
| Desvío estándar | 6,32 pb | 6,77 pb |
| Días con basis positivo | 27 % | 28,2 % |
| Half-life AR(1) mediana | 1,16 d | — |

El ida y vuelta taker es **30 pb de fees** (spot 10 pb por lado, perp 5 pb por
lado) **más 4 pb de slippage mínimo**, 34 pb. La amplitud media del basis es
~5,3 pb y su half-life es de un día: un trade de convergencia tendría que capturar
más de seis veces la señal media solo para empatar. **La regla incondicional de
estar siempre en basis no cubre costes.** No se probaron reglas de colas o
dislocaciones grandes en esta evaluación, así que no se declara que todo basis
esté descartado. Un estudio separado las probó después: las colas diarias
tampoco cubren los 34 pb y las dislocaciones horarias con salida fija no dieron
una regla robusta. La celda de 50 pb/8 h es post-hoc y su media positiva no es
confirmación. Una salida por banda (±10 pb) o tope de 24 h deja mediana agregada positiva
en el holdout y con coste estresado, pero el contraste pareado por entrada tiene
mediana 0,0 pb, el lado bajo (33 de 35 eventos) queda en 0,0 pb, el lado alto
tiene 3 eventos (la fija 50/8 tiene los mismos 3 con mediana +37,32 pb, mejor
que +23,31 pb de la banda), acierta el 51,4 % y depende de cinco eventos. La
mediana deja solo +8,17 pb sobre 34 pb. La revisión de ejecución no demuestra
que el floor de 4 pb sea un coste real: la mediana de la razón spot/perp por
evento es 14,5 % (cociente de medianas 10,8 %), 18/43 eventos tienen tick >1 pb
y el modelo con ADV por pata da 4,63 pb a $2k y 37,36 pb a $25k; 33/43 quedan
fuera de un filtro trailing de ADV con el proxy y no hay L2.
Las celdas de 75 pb tienen mediana más alta, pero casi todo su resultado es del
lado bajo con *borrow*. **No se pre-registra**: la línea de colas se cierra como hipótesis
operable y el estudio queda como evidencia negativa. La referencia de reapertura
es 75/8 (17 eventos, equilibrio 80,77 pb), condicionada a datos de ejecución; no
es un candidato actual y el cierre no es permanente. Ver
[basis en colas y dislocaciones](../studies/basis-tails-2026-11-29.md).
El basis se conserva como métrica de riesgo del carry, no como fuente de PnL
principal.

## Carry estático de los 89 días

Ejercicio descriptivo, no estrategia: long spot / short perp con el mismo
notional en las 23 series, desde el inicio de la cobertura hasta el 2026-11-28,
sin selección ni rebalanceo. PnL de basis = `basis_entrada − basis_salida`
(short basis); el funding positivo lo cobra el perp corto. La ventana común
empieza a las 08:00 UTC para todas las series; el pago de funding de las 08:00
no se cuenta porque la posición se abre a ese cierre.

| Componente | Media | Mediana | Positivos |
|---|---:|---:|---:|
| Basis | −0,028 % | −0,012 % | 6/23 |
| Funding | +0,227 % | +0,559 % | 17/23 |
| Bruto | +0,198 % | +0,586 % | 16/23 |
| Neto con 34 pb | **−0,142 %** | **+0,246 %** | 13/23 |
| Neto con 38 pb (estrés) | −0,182 % | +0,206 % | 13/23 |

La cola negativa está en TRX (−5,41 % bruto), ATOM (−1,51 %), POL (−1,39 %) y
TIA (−0,26 %); los positivos van de BCH (+0,41 %) a UNI (+1,45 %). La media neta
es negativa y la mediana apenas positiva: **no hay evidencia de edge neto**. Los
89 días son un régimen, no una muestra OOS.

## Lectura

1. **El funding es el único candidato económico.** El basis es demasiado chico
   frente al costo; el carry vive de la tasa de funding y de su persistencia.
2. **La cobertura impide un backtest histórico.** Con 2/41 ventanas completas,
   cualquier Sharpe de funding anterior a 2026-08-31 sería inventado. El modelo conservador
   del walk-forward no sirve para afirmar un edge de carry: mide el costo de no
   tener dato.
3. **El resultado reciente no justifica capital.** Neto medio negativo (−0,14 %)
   y mediana de +0,25 % en 89 días no compensan el riesgo de basis, funding
   negativo y concentración.
4. **Sí justifica una línea separada de observación.** Es una economía distinta
   de los pares (basis, funding, dos patas spot/perp), con riesgos y datos
   propios; mezclarla con la selección de pares contaminaría ambas. El
   pre-registro limita la búsqueda: la cohorte valida prospectivamente una regla
   post-hoc, no es una confirmación ciega.

## Decisión

- **No** se abre un backtest histórico de funding ni se usa el modelo
  conservador como si fuera realizado.
- **No** se abre una estrategia de basis incondicional: no pasa el hurdle de
  costes. Las colas diarias tampoco lo pasan. En dislocaciones horarias, la
  salida fija solo muestra una media positiva en una celda post-hoc (50 pb/8 h);
  la salida por banda deja mediana agregada positiva en el holdout, pero el
  contraste pareado por entrada no muestra mejora típica, se apoya en 3 eventos
  del lado alto, el lado bajo queda en 0,0 pb y la media depende de outliers; sin
  confirmación. El estudio separado documenta el detalle y cierra la línea: no
  se pre-registra ninguna celda de dislocación; 75/8 queda solo como referencia
  de reapertura condicionada a datos de ejecución.
- **Sí** se deja una línea separada **pre-registrada, prospectiva, paper y sin
  capital** (la de carry; la de colas se cierra). No está activa: la primera observación válida empieza cuando exista
  el colector y se registre la activación con el hash del pre-registro; los 89
  días quedan como diagnóstico y no cuentan como OOS.
- La línea se cierra si no cumple los criterios del pre-registro; no se tunea ni
  se mezcla con el walk-forward de pares.

## Qué no se hace

- No se usa funding sintético ni se rellena un hueco con la tasa conservadora
  para presentarlo como realizado.
- El umbral de funding se deriva del hurdle de costes, no de una búsqueda sobre
  los 89 días. El stop de basis es un control de riesgo fijo, no un parámetro de
  coste. El tramo observado no se usa para elegir la variante.
- No se agrega una segunda estrategia al walk-forward de pares ni se comparte
  capital, kill ni ledger con él.
- La tabla de basis usa los 23 símbolos que sobreviven en el lake actual, no un
  universo point-in-time; el signo negativo no cambia, pero el nivel no es
  representativo de todo el período.
- No se promueve a paper operativo ni a producción: `live_enabled=false`.

## Reproducción de la medición

Los números salen de los Parquet del lake, sin descargas nuevas:

- Precios: `data/lake/okx/{spot,perp}/<symbol>/1h.parquet`, cierres alineados por
  `open_ts`; basis en pb = `(perp/spot − 1) × 10.000`, muestra diaria a las 00:00
  UTC.
- Funding: `data/lake/okx/perp/<symbol>/funding.parquet`, `rate` por pago y
  `funding_ts`; la anualización usa el intervalo observado (8 h o 4 h), no un
  supuesto fijo.
- Carry: ventana `[2026-08-31 08:00, 2026-11-28 16:00)` UTC, con la última marca
  a las 15:00; coste 30 pb de fees + 4 pb de slippage mínimo; estrés 38 pb. No
  incluye borrow (spot largo) ni financing de capital.

El detalle operativo y las reglas congeladas están en el pre-registro. Este
documento decide **si** se abre la línea; el colector paper vive en
`src/pares/carry.py` y no activa la cohorte por sí solo.

```bash
./.tools/uv run python tools/basis_carry_probe.py \
  --json docs/evidence/basis-carry-2026-11-29.json
```

El probe es de solo lectura: no descarga datos, no escribe en el lake y no envía
órdenes. El JSON es la evidencia canónica (`run_id`, hashes de inputs, config y
pre-registro): [evidencia](../evidence/basis-carry-2026-11-29.json). Las tablas de
este documento son un resumen.
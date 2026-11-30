# Ejecución de dislocaciones de basis — revisión separada

**Fecha:** 2026-11-29. **Modo:** paper, `live_enabled=false`. **Estado:**
diagnóstico de solo lectura; no es una estrategia, un pre-registro ni una
cohorte confirmatoria. No se mezcla con el carry, con el walk-forward de pares
ni con las reglas de colas.

**Actualización (2026-11-29):** se añadió un probe separado de order book
histórico público de OKX. Midió 43/43 eventos; el coste medido es mayor que el
modelo de volumen y la conclusión negativa se mantiene. Ver
[`basis-execution-book-2026-11-29.md`](basis-execution-book-2026-11-29.md). La
cobertura, el costo y la licencia de la fuente están evaluados en
[`okx-l2-source-2026-11-29.md`](okx-l2-source-2026-11-29.md).

## Pregunta y veredicto

¿Las dislocaciones de 50–300 pb son ejecutables? El precio solo no lo responde:
haría falta ver el spread y la profundidad. El lake local no tiene L2, quotes ni
prints, así que esta revisión mide volumen quote, ADV por pata y tick, y aplica
el `CostModel` del proyecto. El order book histórico público de OKX se midió en
un probe separado (estudio enlazado): confirma que el coste es mayor que el
modelo. **No se demuestra que sean ejecutables.** El floor de 4 pb es optimista a
$2k y claramente insuficiente a $25k; el veredicto depende del tamaño y no hay
probabilidad de fill.

## Datos y muestra

- 46 series de 1 h (1.456.220 barras); la columna `trades` está vacía en todas,
  no hay 1 m ni L2, quotes o prints en el lake. El `open` es un print, no un
  quote ejecutable. El libro histórico se obtuvo aparte, de OKX, y se documenta
  en el estudio enlazado.
- 43 eventos `hourly_both` con `50 <= |basis| <= 300` pb: 3 altos y 40 bajos.
  No es la tabla high-only de colas (5 full; 3 OOS: AVAX/DOGE/XRP); no se
  mezclan sus medianas.
- De los 43, 12 no tienen 25 días completos de ADV y 21 de los 31 medidos están
  bajo el piso de 25 M USD del perp; con este proxy trailing, **33/43 no
  habrían pasado un filtro de 25 M USD**. El filtro por ventana del
  walk-forward no se aplicó, así que la muestra no es el universo del
  walk-forward.
- El snapshot canónico de colas se generó con 727.530 barras alineadas y 30.317
  filas diarias. La evidencia de ejecución usa ese snapshot de eventos y el lake
  local; `source_sha256` identifica los insumos. La reproducción con el lake
  actual se detalla abajo.

## Reproducción con el lake actual (2026-11-29)

Se reprocesó la muestra con el lake actual, sin sobrescribir la evidencia
canónica:

| Comprobación | Canónico | Lake actual |
|---|---:|---:|
| Barras alineadas | 727.530 | 727.852 |
| Filas diarias | 30.317 | 30.340 |
| Eventos `hourly_both` | 67 | 67 |
| Eventos filtrados 50–300 pb | 43 | 43 |
| Altas / bajas de eventos | — | 0 / 0 |
| Diferencias de campos por evento | — | 0 |
| Liquidez y modelo | — | idénticos |

Los 43 eventos, sus campos, la liquidez por pata y el modelo de costes son
idénticos; no hay cambios de números que actualizar. La corrida nueva está en
[`basis-execution-2026-11-29-current.json`](../evidence/basis-execution-2026-11-29-current.json)
y la comparación con hashes y `run_id` en
[`basis-execution-2026-11-29-current-comparison.json`](../evidence/basis-execution-2026-11-29-current-comparison.json).
El comparador es
[`tools/basis_execution_compare.py`](../../tools/basis_execution_compare.py);
comprueba los 67 eventos de cola y los 43 de ejecución campo por campo.
El `source_sha256` cambia porque incluye el lake, la evidencia de colas y el
snapshot de instrumentos; el lake aportó 322 barras y 23 filas diarias. Sus
`run_id` incluyen `generated_at`, así que la identidad de contenido se apoya en
los hashes de archivo y `source_sha256`, no en el `run_id`. `data_gaps` sigue en
1.456.220 barras de 1 h, 46 archivos, 69 parquet y sin L2; esa cifra cuenta filas
crudas de los parquet, mientras que las 727.852 barras alineadas cuentan 23
series, no el mismo denominador. Las tablas publicadas siguen siendo el snapshot
canónico; la corrida actual es una reproducción, no una nueva fuente de verdad.

## Volumen y ADV por pata

| Métrica (43 eventos, 50–300 pb) | Spot | Perp | Spot/perp (mediana por evento) |
|---|---:|---:|---:|
| Volumen quote mediano en la hora de entrada | 1,04 M | 9,65 M | 14,5 % |
| ADV trailing mediano (31 con ADV medido) | 2,28 M | 15,71 M | 14,1 % |
| Volumen mediano del lado alto (3 eventos) | 14,06 M | 43,83 M | 34,6 % |
| Volumen mediano del lado bajo (40 eventos) | 0,93 M | 8,40 M | 13,6 % |

La última columna es la mediana de las razones spot/perp **por evento**, no el
cociente de medianas; el cociente de medianas de volumen es 10,8 % (todos),
32,1 % (alto) y 11,0 % (bajo), y el de ADV es 14,5 %, 14,7 % y 16,8 %. La
mediana por evento es la que se usa en el texto porque no la dominan los
eventos extremos.

El spot es la pata fina en **43/43** eventos. No son horas muertas: el
percentil mediano del volumen spot en la hora de entrada es **0,913**; el
problema es estructural (spot más fino que perp), no que la dislocación ocurra
con poco volumen. El universo del proyecto mide el ADV del perp para cada
símbolo; si ese valor se aplicara a la pata spot, sobreestimaría su liquidez.
Este probe aplica el ADV de cada pata.

A tamaño de proyecto ($2k por pata, 10 % de 20k), el slippage total mediano es
**4,63 pb** frente al floor de 4 pb; 18/31 eventos superan el floor y el p75 es
6,79 pb. A $25k sube a **37,36 pb** (26/31 por encima del floor) y a $100k a
**113,25 pb** (28/31). De los 22 eventos con neto positivo usando el floor,
pasan a no positivo 1/22 a $2k, 10/22 a $25k y 14/22 a $100k. El lado bajo
medido (29 eventos) tiene 4,70 pb a $2k (62,1 % sobre el floor) y 37,56 pb a
$25k; el lado alto medido (2 eventos, AVAX/DOGE; ARB no tiene ADV) queda en
4,00 pb a $2k, 4,12 pb a $25k y 7,50 pb a $100k. La asimetría es la tesis: el
lado sin *borrow* tiene 2 medidos líquidos (AVAX/DOGE) y 1 sin ADV (ARB), pero
son 3 eventos; el lado con *borrow* es el 40/43.

## Tick

En los eventos, 18/43 (42 %) tienen tick >1 pb: 18/40 del lado bajo y 0/3 del
alto; mediana spot 0,85 pb y máximo spot 8,48 pb (8,54 pb en el perp, SOL en
ambos). Para esos eventos, 1 pb por fill es menos que un tick: el floor no es
representable. El tick usado es el del snapshot actual aplicado al precio del
evento; el tick histórico puede diferir. En el lado alto el tick es <1 pb; el
problema del lado alto no es el tick, es que solo hay 3 eventos.

## Participación

El volumen quote es notional negociado, no profundidad. La capacidad al 1 % es
una cota superior; la participación se calcula sobre el volumen de la hora
completa, es ex post, incluye flujo posterior al open y no está disponible al
entrar. A $2k, la pata cuello de botella tiene una participación mediana de
0,19 % (p90 2,33 %), 8/43 eventos superan el 1 % y 8/43 tienen capacidad al 1 %
por debajo de $2k. A $25k la mediana es 2,40 %, 18,6 % de los eventos superan
el 10 % y 1/43 supera el 100 %. A $100k la mediana es 9,61 %, 48,8 % superan el
10 % y 7/43 superan el 100 %. La capacidad no es independiente del tamaño: el
floor de 4 pb solo es plausible para un trade pequeño y líquido.

## Order book

El lake local no tiene L2. El probe separado descargó el order book histórico
público de OKX (400 niveles, 72/72 archivos) y midió los 43 eventos: spread total
mediano 7,40 pb; profundidad mediana a 10 pb $2.152; round-trip proxy mediano
18,42 pb a $2k, 87,04 pb a $25k y 150,70 pb a $100k. En la muestra común el
modelo de volumen daba 4,63, 37,46 y 113,25 pb; el libro es peor en la mediana y
en 76,7–93,5 % de los eventos. A $2k, 21/43 no tienen $2k de profundidad a 10 pb y
24/43 quedan positivos; a $25k, 11/42; a $100k, 4/30. El detalle, la calidad y
los límites están en
[`basis-execution-book-2026-11-29.md`](basis-execution-book-2026-11-29.md). Las
dos patas deben ejecutarse simultáneamente; el libro histórico no mide
probabilidad de fill ni riesgo de pierna, y no se modela *borrow* para el lado
bajo ni funding para el perp.

## Conclusión

No se demuestra que las dislocaciones de 50–300 pb sean ejecutables, y el
veredicto depende del tamaño. A $2k, el floor no está verificado: 18/31 eventos
superan el floor del modelo, 18/43 tienen tick >1 pb y 8/43 no absorben $2k al
1 %. El libro medido es más caro: round-trip mediano 18,42 pb, 21/43 sin $2k de
profundidad a 10 pb, 34/43 sin $2k a 5 pb y 24/43 con neto positivo; el p25 del
neto es −33,07 pb. Los 2 altos con ADV medido (AVAX/DOGE) quedan en el floor; el
tercero (ARB) no tiene ADV. En los 29 bajos medidos, 62 % superan el floor y 1/20
eventos positivos pasa a no positivo; el floor es optimista, pero no elimina a la
mayoría de los 50/8. A $25k el floor es claramente insuficiente: en el lado bajo,
10/20 eventos positivos pasan a no positivos y la mediana de slippage del modelo
es 37,36 pb; el libro sube a 87,04 pb y solo 11/42 quedan positivos. A $100k el
libro da 150,70 pb y 4/30 positivos. El floor de 4 pb solo es una cota para un
trade pequeño, líquido y alto; no es un coste universal. Esto no prueba que sea
imposible: elimina la afirmación de que sea ejecutable.

La comparación con la salida por banda y las celdas de 50/8 y 75/8 pertenece al
estudio de colas; aquí solo se mide la ejecutabilidad de las dos patas.

## Qué no hace

No evalúa carry, funding ni *borrow*; no descarga datos, no escribe en el lake
y no genera órdenes. No mide probabilidad de fill. El libro histórico se mide en
el probe separado, que tampoco simula fills. Es un diagnóstico de liquidez con
volumen quote, no una prueba de ejecución real. El experimento forward que
mediría fills, cola, latencia y riesgo de pierna está diseñado en
[`preregistration-forward-execution.md`](../preregistration-forward-execution.md).

## Reproducción

```bash
./.tools/uv run python tools/basis_execution_probe.py \
  --json docs/evidence/basis-execution-2026-11-29.json
```

Para la reproducción con el lake actual, primero se regenera la muestra de
colas y luego se ejecuta el probe sobre esa muestra:

```bash
./.tools/uv run python tools/basis_tail_probe.py \
  --json docs/evidence/basis-tails-2026-11-29-current.json
./.tools/uv run python tools/basis_execution_probe.py \
  --tail-evidence docs/evidence/basis-tails-2026-11-29-current.json \
  --json docs/evidence/basis-execution-2026-11-29-current.json
```

La evidencia canónica es
[`basis-execution-2026-11-29.json`](../evidence/basis-execution-2026-11-29.json).
Incluye los 43 eventos, el detalle por pata, ADV trailing, tick, participación y
el modelo con el `CostModel` del proyecto. El JSON es la fuente canónica y no
incluye una tabla por símbolo ni el notional de $1M: la primera no aportaba a
la tesis y el segundo satura el tope de slippage.

El probe de libro se reproduce con:

```bash
./.tools/uv run python tools/basis_execution_book_probe.py \
  --json docs/evidence/basis-execution-book-2026-11-29.json
```

Su evidencia es
[`basis-execution-book-2026-11-29.json`](../evidence/basis-execution-book-2026-11-29.json);
no escribe en el lake y no genera órdenes. La reproducción con el lake actual
confirmó los mismos 43 eventos y campos, así que la evidencia de libro sigue
anclada a la muestra canónica; ver
[`basis-execution-2026-11-29-current-comparison.json`](../evidence/basis-execution-2026-11-29-current-comparison.json).

`code_sha256` cubre `basis_execution_probe.py`, `basis_execution_data.py` y
`probe_common.py`; `probe_sha256` se conserva por compatibilidad. Los cuatro
hashes se recomputan desde la raíz del repositorio. `source_sha256` y
`config_sha256` incluyen la ruta de los archivos, así que se reproducen con las
rutas canónicas del checkout; `code_sha256` es independiente de la ruta.

El insumo de eventos es el snapshot canónico de colas
([`basis-tails-2026-11-29.json`](../evidence/basis-tails-2026-11-29.json)),
generado con 727.530 barras alineadas y 30.317 filas diarias. La reproducción
con el lake actual (727.852 y 30.340) no cambió los 43 eventos ni sus campos, y
la liquidez y el modelo son idénticos; la evidencia canónica se conserva y la
corrida nueva queda separada en
[`basis-execution-2026-11-29-current.json`](../evidence/basis-execution-2026-11-29-current.json).

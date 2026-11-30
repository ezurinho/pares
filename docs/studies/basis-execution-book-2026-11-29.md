# Order book histórico de OKX — spread y profundidad en los 43 eventos

**Fecha:** 2026-11-29. **Modo:** paper, `live_enabled=false`. **Estado:** probe
separado de solo lectura; no es una estrategia, un pre-registro ni una cohorte
confirmatoria. No se mezcla con el carry, el walk-forward de pares ni las reglas
de colas. **No escribe en el lake y no genera órdenes.**

## Pregunta y veredicto

El pedido central es spread y profundidad. El book-walk, el round-trip y la
comparación con el modelo son diagnósticos secundarios para no leer el spread
como si fuera el coste total.

¿Las dislocaciones de 50–300 pb son ejecutables? El estudio de ejecución había
medido volumen, ADV, tick y un modelo de costes, pero no tenía libro. Este probe
consigue una fuente pública y histórica de order book de OKX y mide spread,
profundidad y book-walk en los mismos 43 eventos.

**Sí hay fuente y se midieron 43/43 eventos.** El libro no rescata la tesis: el
round-trip proxy mediano es **18,42 pb a $2k**, **87,04 pb a $25k** y **150,70 pb
a $100k**; en la muestra común el modelo daba 4,63, 37,46 y 113,25 pb. A $2k,
21/43 eventos no tienen $2k de profundidad a 10 pb y solo 24/43 quedan con neto
positivo después de 30 pb de fees; a $25k son 11/42 y a $100k 4/30. **La
conclusión negativa se mantiene**, ahora con libro en vez de con ausencia de
libro. No se demuestra imposibilidad: no se modelan fills, cola ni la ejecución
posterior a la entrada.

## Fuente

- `GET https://www.okx.com/api/v5/public/market-data-history`, `module=4`,
  400 niveles por lado, `dateAggrType=daily`.
- Archivos `.tar.gz` con NDJSON; snapshots y updates L2. Sin API key, sin
  credenciales y sin escritura: solo lectura.
- Cobertura comprobada: **72/72 archivos** para 36 pares símbolo/día y 43
  eventos; **9.297,94 MB** transferidos en streaming. La publicación es
  normalmente T+3.
- 15 símbolos únicos: APT, ARB, ATOM, AVAX, DOGE, DOT, INJ, NEAR, OP, SEI, SOL,
  SUI, TIA, TRX y XRP. No se descargó ni se cacheó nada en `data/lake`.
- La reproducción con el lake actual confirmó los mismos 67 eventos de cola y los
  mismos 43 filtrados, campo por campo; la evidencia de libro sigue anclada a esa
  muestra. Ver
  [`basis-execution-2026-11-29-current-comparison.json`](../evidence/basis-execution-2026-11-29-current-comparison.json).
- **No se regeneró el libro.** El probe de libro no lee el lake: descarga archivos
  históricos de OKX y usa los 43 eventos canónicos como entrada. La corrida
  actual solo verifica que esos 43 eventos y sus campos no cambiaron; no vuelve a
  descargar los 9,3 GB.
- La cobertura, el costo y la licencia de esta fuente frente a Tardis, Crypto Lake,
  CoinAPI y Kaiko están evaluados en
  [`okx-l2-source-2026-11-29.md`](okx-l2-source-2026-11-29.md). La conclusión es
  que OKX cubre los 43 eventos, pero ninguna fuente histórica de L2 resuelve
  fills, cola o latencia.

### Cadencia y unidades

Los archivos antiguos traen snapshots cada **60 s**; los de 2026, cada **900 s**.
El probe reconstruye el libro con el último snapshot ≤ timestamp del evento y
los updates hasta ese timestamp, con ventana de replay de 15 min + 5 s. Un
evento es `stale` si el snapshot supera los 15 min o si el lag de updates supera
5 min.

Los tamaños del **spot** están en moneda base. Los del **SWAP** están en
contratos: multiplicarlos por el precio sin corregir habría subestimado la
profundidad del perp. El probe usa el `contract_value` (`ctVal`) del snapshot
local de instrumentos y lo aplica solo a la pata SWAP:

| Símbolo | ctVal (base/contrato) | Símbolo | ctVal (base/contrato) |
|---|---:|---|---:|
| APT | 1 | ARB | 10 |
| ATOM | 1 | AVAX | 1 |
| DOGE | 1.000 | DOT | 1 |
| INJ | 0,1 | NEAR | 10 |
| OP | 1 | SEI | 10 |
| SOL | 1 | SUI | 1 |
| TIA | 1 | TRX | 1.000 |
| XRP | 100 | — | — |

El `ctVal` es el actual del snapshot de instrumentos; el valor histórico puede
diferir. Es una limitación de unidades, no una corrección de precio. Sin este
multiplicador, TRX mostraba una profundidad de pocos dólares a 5 pb y el walk de
$2k solo llenaba una fracción; con el multiplicador, el perp queda en unidades
comparables y el round-trip de TRX se completa a $2k. El bug se detectó al
comparar el libro SWAP con el spot y se corrigió antes de esta evidencia.

## Método

Para cada evento se reconstruyen las dos patas en el timestamp de entrada:

- **Spread** de cada pata y **spread total** (spot + perp) en pb.
- **Profundidad** a ±5, ±10 y ±25 pb, medida en el lado de entrada de cada pata;
  el cuello de botella es el mínimo de las dos patas.
- **Book-walk** para $2k, $25k y $100k: órdenes de mercado caminando asks (compra)
  o bids (venta); slippage del precio medio frente al mid. Es una cota inferior:
  si el libro visible no alcanza, el walk queda incompleto.
- **Entry total**: slippage del lado de entrada de spot + perp, en una sola
  pasada.
- **Round-trip proxy**: ida y vuelta con **ambos lados** de cada libro (compra y
  venta en spot, compra y venta en perp), no solo el lado de entrada. No es una
  salida real: no hay libro futuro ni cola.
- **Neto** = basis bruto del evento − 30 pb de fees − round-trip proxy. El
  `gross_bp` viene del evento (entrada menos salida) y puede ser negativo aunque
  `|entry_basis|` supere 50 pb si el exit revierte; el libro no lo recalcula, solo
  aporta el coste. Los fees vienen del estudio de ejecución.

No se escribe en el lake, no se cachea en disco y no se envían órdenes. El
probe es determinista para un mismo snapshot de archivos e instrumentos. No es
completamente autónomo: toma los eventos y el `gross_bp` de la evidencia de
ejecución, y las barras del lake para `mid` vs `open`; el libro se descarga de
OKX.

## Calidad

| Comprobación | Resultado |
|---|---:|
| Eventos medidos | 43/43 |
| Archivos | 72/72 |
| `stale` | 0 |
| `invalid` | 0 |
| `crossed` | 0 |
| Snapshot age mediana | 59.994 ms |
| Snapshot age p75 / p90 | 899.991 / 899.996,8 ms |
| Update lag mediano | 20 ms |
| Update lag p90 / máximo | 297,2 / 999 ms |
| Updates por evento, mediana | 4.186 |
| Niveles por lado, mediana | 400 (mín. 110 bid / 105 ask) |
| `mid` vs `open` absoluto, mediana | 1,54 pb |
| `mid` vs `open` absoluto, p90 / máximo | 5,87 / 103,87 pb |

La edad de snapshot tiene dos regímenes: los archivos antiguos quedan a ~60 s y
los de 2026 a ~900 s; por eso el p75 es 899.991 ms. Aun así, **0 eventos
stale**: la ventana de 15 min cubre la cadencia de 2026. El lag de updates es
milisegundos, no minutos.

El máximo de `mid` vs `open` (103,87 pb) es INJ 2023-11-30 12:00, el mismo
evento con spread de 227,04 pb; el libro es ancho y el `open` de la barra no es
un quote. Se mantiene como evento `ok` porque el libro no está cruzado ni stale;
es un aviso de que el `open` no es el mid ejecutable. El evento ATOM 2025-10-11
00:00 tiene snapshot coincidente con el target (0 ms de edad) y el update queda
12 ms después en spot y 2 ms en perp; se acepta como near-target y no cambia el
resultado (ver extremos).

## Resultados

### Spread

| Corte | n | Mediana | p25 | p75 | p90 | Máximo |
|---|---:|---:|---:|---:|---:|---:|
| Todos | 43 | 7,40 | 3,21 | 11,92 | 18,87 | 227,04 |
| Alto | 3 | 3,52 | 3,21 | 8,64 | 11,72 | 13,76 |
| Bajo | 40 | 7,41 | 3,43 | 11,39 | 20,07 | 227,04 |

El spread total mediano es 7,40 pb, pero la cola es gruesa: el p90 es 18,87 pb y
el máximo 227,04 pb. El lado alto tiene spread bajo (3,52 pb), pero son solo 3
eventos.

### Profundidad

Profundidad del **cuello de botella** (mínimo de spot y perp) en el lado de
entrada:

| Umbral | Mediana | p25 | p75 | < $2k | < $25k | < $100k |
|---|---:|---:|---:|---:|---:|---:|
| ±5 pb | 630 | 19 | 1.548 | 34/43 | 42/43 | 43/43 |
| ±10 pb | 2.152 | 782 | 6.383 | 21/43 | 41/43 | 42/43 |
| ±25 pb | 11.159 | 5.430 | 21.996 | 4/43 | 33/43 | 39/43 |

A 10 pb la mediana es **$2.152**, apenas por encima de $2k; **21/43 no absorben
$2k** en ese umbral. A 5 pb la mediana cae a $630 y 34/43 no absorben $2k. A
$25k, 41/43 no tienen $25k a 10 pb. La profundidad no es independiente del
tamaño: el proyecto opera cerca del borde de lo que el libro visible ofrece.

### Costes

| Notional | Entry completo mediano | Round-trip mediano | Round-trip completo | Neto mediano | Neto positivo |
|---:|---:|---:|---:|---:|---:|
| $2k | 8,57 pb (43/43) | 18,42 pb | 43/43 | +6,68 pb | 24/43 |
| $25k | 39,09 pb (43/43) | 87,04 pb | 42/43 | −57,59 pb | 11/42 |
| $100k | 68,67 pb (36/43) | 150,70 pb | 30/43 | −116,89 pb | 4/30 |

El round-trip a $2k tiene p25 12,96 pb y p75 29,41 pb; a $25k, 50,07/132,25 pb;
a $100k, 106,65/254,58 pb. El neto a $2k tiene p25 −33,07 pb y p75 +46,04 pb: la
mediana positiva esconde una dispersión grande. A $25k el p75 ya es −0,38 pb: la
mayoría de los eventos no cubre fees y coste. A $100k solo 30/43 tienen
round-trip completo; los 13 restantes son cotas inferiores incompletas. El
`Entry total` es una sola pasada: a $100k 36/43 completan; la mediana de esas 36
es 68,67 pb y la de las 43 entradas, incluidas 7 cotas incompletas, es 91,00 pb.
No se usa para el neto.

### Comparación con el modelo

El modelo de volumen del estudio de ejecución usa ADV y participación; el libro
mide profundidad y spread. En la muestra común:

| Notional | n | Libro, mediana | Modelo, mediana | Libro − modelo | Libro < modelo |
|---:|---:|---:|---:|---:|---:|
| $2k | 31 | 21,43 pb | 4,63 pb | +15,15 pb | 6,5 % |
| $25k | 30 | 89,96 pb | 37,46 pb | +43,55 pb | 23,3 % |
| $100k | 21 | 171,32 pb | 113,25 pb | +67,24 pb | 19,0 % |

El libro es **peor que el modelo en la mediana** y en la gran mayoría de los
eventos. La diferencia crece con el tamaño: +15 pb a $2k, +44 pb a $25k y +67 pb
a $100k. El floor de 4 pb está más cerca del modelo que del libro; no es un
coste universal.

### Por lado

| Lado | n | Spread mediano | Profundidad 10 pb | Round-trip $2k | Neto $2k positivo | Round-trip $25k | Neto $25k positivo |
|---|---:|---:|---:|---:|---:|---:|---:|
| Alto | 3 | 3,52 pb | 6.276 | 11,01 pb | 3/3 | 49,59 pb | 0/3 |
| Bajo | 40 | 7,41 pb | 1.802 | 19,64 pb | 21/40 | 89,60 pb | 11/39 |

El lado alto es más profundo y barato a $2k, pero son 3 eventos y a $25k los 3
quedan negativos. El lado bajo, que es 40/43 de la muestra, tiene profundidad
mediana de $1.802 a 10 pb y round-trip de 19,64 pb a $2k. La asimetría no
alcanza para declarar ejecutable el lado alto: el tamaño de muestra es 3 y no hay
OOS.

### Extremos

- **INJ 2023-11-30 12:00:** spread 227,04 pb, round-trip 237,34 pb, neto −449,68
  pb a $2k; su `gross_bp` ya es negativo, así que el neto no es solo coste. Es el
  máximo de spread y de `mid` vs `open` (103,87 pb). Libro ancho, no cruzado; el
  `open` no es un quote.
- **ATOM 2025-10-11 00:00:** snapshot coincidente con el target (0 ms de edad)
  y 12 ms de `after_target` en spot (2 ms en perp); spread 17,05 pb, round-trip
  100,91 pb, neto −95,52 pb a $2k. Se acepta como near-target; el evento es caro,
  no un falso positivo.
- **SOL 2025-01-19 22:00:** spread 1,17 pb, round-trip 1,56 pb, neto +149,85 pb a
  $2k. Es el extremo barato y líquido; no representa la mediana.
- **TRX 2026:** tras corregir contratos, los cuatro eventos tienen round-trip
  26,93, 28,46, 14,95 y 11,51 pb a $2k; ninguno queda incompleto por unidades.

## Interpretación

1. **El libro confirma que el coste es mayor que el modelo.** A $2k el
   round-trip mediano (18,42 pb) cuadruplica el modelo (4,63 pb en la muestra
   común). A $25k y $100k la brecha es 44 y 67 pb. El modelo no es una cota
   conservadora.
2. **$2k no es gratis, pero tiene un subconjunto.** 24/43 eventos quedan
   positivos a $2k; la mediana neta es +6,68 pb. Es un resultado frágil: p25
   −33,07 pb, 21/43 sin $2k de profundidad a 10 pb y 34/43 sin $2k a 5 pb. No
   autoriza a tratar los 43 como ejecutables.
3. **$25k y $100k no se sostienen.** A $25k solo 11/42 positivos y 41/43 sin
   profundidad a 10 pb; a $100k 4/30 positivos y 30/43 con round-trip completo.
   El tamaño de proyecto ($2k) es el único régimen donde la pregunta sigue
   abierta, y aun así con dispersión y cola.
4. **El lado alto no es una excepción robusta.** Sus 3 eventos son positivos a
   $2k, pero negativos a $25k y $100k; n=3 no permite generalizar.
5. **No se demuestra imposibilidad.** El probe mide libro histórico, no fills:
   no hay cola, latencia, parciales, *borrow* ni funding. Lo que elimina es la
   afirmación de que el floor de 4 pb sea un coste realista o de que el modelo
   de volumen sea suficiente.

## Límites

- **400 niveles por lado.** La profundidad más allá del nivel 400 no se observa;
  el book-walk puede quedar incompleto y es una cota inferior.
- **Snapshots cada 60 s o 900 s.** En 2026 el snapshot puede tener hasta 15 min;
  se replayed con updates, pero el libro inicial es viejo. No hay garantía de
  capturar un libro exacto en mercados rápidos.
- **Solo entrada.** Se mide el coste en el timestamp del evento; no se simula la
  salida. El round-trip proxy usa ambos lados del mismo libro, no un libro
  futuro.
- **Sin probabilidad de fill.** Se asume que una orden de mercado cruza los
  niveles; no hay cola, prioridad, latencia ni fills parciales. El libro visible
  no es toda la liquidez.
- **Una sola venue.** No se compara con otros exchanges ni se cubre el riesgo de
  pierna entre venues.
- **Unidades históricas.** El `ctVal` y el tick son los actuales; pueden haber
  cambiado. La corrección de contratos es necesaria, pero no garantiza que el
  valor histórico sea idéntico.
- **Sin funding ni borrow.** El neto usa 30 pb de fees y el basis bruto; no
  incluye funding del perp, *borrow* del spot, ni coste de capital.
- **Selección ex post.** Los 43 eventos son colas ya identificadas; no es una
  muestra OOS ni el universo del walk-forward.
- **T+3 y API pública.** No hay API key; los archivos pueden tardar en
  publicarse y el proveedor puede cambiar el formato.

## Reproducción

```bash
./.tools/uv run python tools/basis_execution_book_probe.py \
  --json docs/evidence/basis-execution-book-2026-11-29.json
```

Descarga ~9,3 GB en streaming, tarda 10–15 min y no escribe en el lake. La
evidencia canónica es
[`basis-execution-book-2026-11-29.json`](../evidence/basis-execution-book-2026-11-29.json).
Incluye los 43 eventos, el detalle por pata, profundidad, walks, round-trip,
comparación con el modelo, calidad, `entry_total_complete_bp` (36/43 a $100k) y
`contract_values` de los 15 símbolos.

Pruebas del probe:

```bash
./.tools/uv run pytest tests/unit/test_basis_execution_book_probe.py -q
```

`code_sha256` cubre `basis_execution_book_probe.py`, `basis_execution_data.py` y
`probe_common.py`; `source_sha256` cubre la evidencia de colas, la de ejecución
y el snapshot de instrumentos. Los hashes se recomputan desde la raíz del
repositorio.

## Qué no hace

No evalúa carry, funding ni *borrow*; no descarga datos al lake, no cachea, no
escribe en `data/lake` y no genera órdenes. No mide probabilidad de fill ni
simula la salida. Es un probe de microestructura histórica de una venue, no una
prueba de ejecución real. El experimento forward que mediría fills, cola,
latencia y riesgo de pierna está diseñado en
[`preregistration-forward-execution.md`](../preregistration-forward-execution.md).

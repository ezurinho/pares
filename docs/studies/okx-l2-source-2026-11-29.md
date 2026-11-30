# Fuente de L2 para los 43 eventos — cobertura, costo y licencia

**Fecha:** 2026-11-29; **actualización:** 2026-11-30. **Modo:** paper,
`live_enabled=false`. **Estado:** relevamiento de solo lectura; no se descargó
market data, no se compró ninguna licencia y no se enviaron órdenes. Se
consultaron metadatos públicos de Kaiko y CoinAPI. No es asesoría legal.

## Pregunta

¿Existe una fuente de quotes o L2 de OKX que cubra los símbolos y las fechas de
los 43 eventos de ejecución, a un costo y con una licencia compatibles con la
investigación paper del proyecto?

La respuesta corta es **sí para L2 y no para ejecutabilidad**. Hay una fuente
gratuita y cubierta —el histórico público de OKX— pero ningún archivo histórico
de L2 contiene fills, cola, latencia ni riesgo de pierna. La pregunta de
ejecutabilidad sigue abierta por esa razón, no por falta de libro.

## Universo exacto

Los 43 eventos están en `docs/evidence/basis-execution-2026-11-29.json`:

| Hecho | Valor |
|---|---:|
| Eventos | 43 |
| Símbolos | 15 |
| Fechas únicas | 31 |
| Pares símbolo/día | 36 |
| Archivos esperados (spot + swap) | 72 |
| Rango | 2023-01-03 a 2026-10-31 |
| Eventos por año | 18 en 2023, 10 en 2025, 15 en 2026 |

Símbolos: APT, ARB, ATOM, AVAX, DOGE, DOT, INJ, NEAR, OP, SEI, SOL, SUI, TIA,
TRX y XRP. Se necesitan las dos patas, spot y SWAP, en el timestamp de entrada.

## Fuente principal: OKX histórico público

`GET https://www.okx.com/api/v5/public/market-data-history`

| Atributo | Detalle |
|---|---|
| Módulo | `4`: order book de 400 niveles; `5`: 5000 niveles desde 2025-11-01 |
| Tipo | `SPOT` y `SWAP`; `dateAggrType=daily`; timestamps de libro en UTC |
| Formato | `.tar.gz` con NDJSON; snapshots + updates L2 |
| Cobertura | La página comercial anuncia L2 desde marzo de 2023; la corrida previa verificó 72/72 archivos, incluidos eventos de enero de 2023 |
| Publicación | T+3 para order book; el backfill sigue en progreso |
| Límite de consulta | 10 días por request en agregación diaria |
| Rate limit | 5 requests por 2 segundos; regla por IP |
| Autenticación | Ninguna; endpoint público, sin API key |
| Costo | **$0**; la corrida previa midió 9.297,94 MB y 72 archivos |
| Tiempo | 10–15 minutos para los 72 archivos, según la corrida previa |

**Cobertura empírica.** El probe de libro ya descargó 72/72 archivos para los 36
pares símbolo/día y midió 43/43 eventos; 0 `stale`, 0 `invalid` y 0 `crossed`.
Eso incluye las fechas de 2023, aunque la página comercial diga «desde marzo de
2023». La diferencia sugiere que el límite de la página no es uniforme por
instrumento o que el backfill ya incorporó fechas anteriores. Para una corrida
nueva hay que revalidar el listado del endpoint, no asumir la fecha comercial.

**Cadencia.** Los archivos antiguos traen snapshots cada 60 s; los de 2026, cada
900 s. El probe reconstruye el libro con el último snapshot ≤ entrada y los
updates hasta la entrada; la edad mediana es 59.994 ms y el p75 899.991 ms. Los
updates llegan en milisegundos, pero el snapshot inicial puede ser viejo. En
2026 existe el módulo de 5000 niveles, que mejora la profundidad; en 2023–2025
el máximo histórico es 400 niveles.

**Licencia.** Las condiciones de datos históricos de OKX (actualizadas el
2023-10-26) conceden una licencia limitada, revocable, no exclusiva y gratuita
**solo para uso personal**. Incluyen expresamente el uso para desarrollar una
estrategia de trading propia y definen uso comercial como redistribución o
sublicencia a usuarios o socios. El API Agreement vigente (2026-03-26), sección
9.4, es más estrecho: limita el dato a uso personal, no comercial, de trading y
gestión de cuenta; prohíbe revender, redistribuir, publicar, mostrar o poner el
dato a disposición de terceros; prohíbe construir un producto de datos
competidor y entrenar modelos para comercializarlos; y aclara que las mismas
restricciones se aplican a los endpoints públicos. También prohíbe el scraping
automatizado más allá de la necesidad personal.

Para este proyecto, la lectura conservadora es que el paper interno **podría**
encajar en la licencia histórica de uso personal, pero el API Agreement vigente
no menciona investigación o backtesting y añade que no se publique el dato. No
es una autorización automática: hay que confirmarlo con OKX. Los archivos crudos
no deben commitearse ni publicarse. Si el repositorio o los resultados se vuelven
públicos o comerciales, hay que pedir permiso escrito a OKX antes de redistribuir
datos o derivados que reproduzcan el libro.

**Conclusión.** Es una fuente **viable, gratuita y cubierta** para spread,
profundidad y book-walk de los 43 eventos. No es una fuente de fills.

## Alternativas: cobertura

| Fuente | Fechas y canales | Símbolos | Granularidad | Veredicto |
|---|---|---|---|---|
| **OKX histórico** | 43/43 verificado; 2023-01-03 a 2026-10-31; 36 pares símbolo/día | 15/15 | L2 400 niveles; 5000 en 2026; 60/900 s | **Primaria** |
| **Tardis.dev** | Spot desde 2019-03-30, todos desde 2021-03-11; swap desde 2019-03-30; `books-l2-tbt` desde 2023-01-01 hasta 2026-05-21; `books` 100 ms desde 2026-05-21 | 15/15 en la metadata; no se compró acceso | L2 400 niveles; tick-by-tick o 100 ms | Alternativa cara; no resuelve fills |
| **Crypto Lake** | `book` desde 2022-12-23; 14 pares OKX; `deep_book_1m` no está listado para OKX | TIA aparece en trades, no en L2; al menos 1 de los 15 queda fuera | `book` 20 niveles/~100 ms; `book_delta_v2` profundidad ilimitada (confirmar OKX/TIA); `deep_book_1m` ~1.000 niveles (no OKX) | No cubre los 15; profundidad a confirmar |
| **CoinAPI** | OKX spot/perp con L2 histórico; metadata por símbolo exige API key; CSV público redirige a docs | No verificado; OKX a nivel exchange | Full depth vía Flat Files; REST limitado | Requiere key o cotización; no se compró |
| **Kaiko** | 15/15 spot y 15/15 perp existen; tick spot desde agosto de 2023; tick perp y snapshot de derivados sin confirmar | 15/15 instrumentos; cobertura L2 no cerrada | Tick spot / snapshot 1/min 10 % / perp tick 72 h o CSV | Parcial: spot desde ago-2023; perp sin confirmar |
| **OKX VIP tick** | Últimos 3 meses; solo TRX 2026-10-29/30/31 | 1 de 15; 4 de 43; solo pata SWAP | L2 tick-by-tick 400 niveles | No cubre ningún evento completo |
| **OKX WebSocket público** | Solo forward; no backfill | 15/15 en vivo | `books` 400/100 ms; `books-l2-tbt` 400/10 ms con VIP4 | Captura prospectiva |

Tardis no tiene un hueco de canal para las fechas de los eventos: `books-l2-tbt`
cubre hasta 2026-05-21 y `books` retoma desde ese día. Sí existe un gap de
migración el 2026-05-21 de 00:00 a 05:16 UTC, que no toca ningún evento (el
último de mayo es 2026-05-13). El detalle y los conteos de Kaiko y CoinAPI están
en [Cobertura exacta](#cobertura-exacta-qué-se-pudo-verificar-2026-11-30).

## Cobertura exacta: qué se pudo verificar (2026-11-30)

**Método.** Solo metadatos y páginas públicas. No se compró ninguna licencia, no
se creó cuenta, no se usó API key y no se descargó market data. Se consultaron
el explorador público de Kaiko, sus páginas de cobertura y su diccionario de
datos; de CoinAPI, la página de OKX, la FAQ y la documentación del endpoint de
símbolos. El endpoint de CoinAPI se probó sin key y devolvió HTTP 401.

**Universo.** La tabla de 43 eventos y la tabla de instrumentos de esta sección
cubren el universo; la ventana va de 2023-01-03 07:00 a 2026-10-31 10:00 UTC.

### Kaiko: instrumentos

El explorador público confirma 15/15 spot USDT y 15/15
perp USDT en OKX (`exchange_code=okex`). En los 15, el primer trade de Kaiko es
anterior a la entrada del primer evento del símbolo; ARB e INJ son el mismo día,
pero antes de la entrada. La existencia y la actividad del instrumento no
prueban, por sí solas, que haya L2 en esa fecha.

| Símbolo | Primer trade spot (UTC) | Primer trade perp (UTC) | Primer evento (UTC) | ¿Antes? |
|---|---:|---:|---:|---|
| APT | 2022-10-19 01:00:01 | 2022-10-19 01:19:22 | 2023-01-25 12:00 | sí |
| ARB | 2023-03-23 13:40:00 | 2023-03-23 14:01:57 | 2023-03-23 20:00 | sí |
| ATOM | 2019-04-23 14:35:53 | 2020-05-06 04:03:34 | 2023-08-17 15:00 | sí |
| AVAX | 2020-09-22 12:54:49 | 2020-09-23 12:50:08 | 2023-08-17 22:00 | sí |
| DOGE | 2019-07-18 10:59:09 | 2020-07-10 13:57:01 | 2025-10-10 22:00 | sí |
| DOT | 2020-07-17 14:08:57 | 2020-07-23 08:19:59 | 2026-04-14 22:00 | sí |
| INJ | 2023-11-30 10:00:00 | 2023-11-30 11:55:41 | 2023-11-30 12:00 | sí |
| NEAR | 2020-12-05 09:43:12 | 2020-12-21 14:44:55 | 2023-01-04 15:00 | sí |
| OP | 2022-05-31 18:15:21 | 2022-06-01 03:57:00 | 2026-02-20 03:00 | sí |
| SEI | 2025-11-14 07:00:00 | 2025-11-14 07:30:56 | 2026-06-04 22:00 | sí |
| SOL | 2020-09-30 11:45:50 | 2021-01-22 07:51:14 | 2023-01-03 07:00 | sí |
| SUI | 2023-05-03 12:10:00 | 2023-05-05 03:55:32 | 2023-05-09 22:00 | sí |
| TIA | 2023-10-31 18:00:00 | 2023-10-31 18:25:25 | 2025-05-08 10:00 | sí |
| TRX | 2018-02-12 13:12:14 | 2019-12-31 03:48:01 | 2026-10-29 22:00 | sí |
| XRP | 2018-02-12 15:00:07 | 2019-12-30 11:20:14 | 2025-10-10 22:00 | sí |

### Kaiko: qué producto cubre qué

El diccionario de datos separa productos que
no son equivalentes:

- **Tick L2 completo** (`All bids and asks`): stream con 72 h de replay, spot y
  derivados. El CSV cloud es solo spot y desde **agosto de 2023**; la página de
  derivados menciona CSV para backdated/full history, pero no publica rango ni
  cobertura OKX.
- **Snapshot 1/min a 10 % de profundidad** (`Raw order book snapshot`): producto
  para spot y derivados, al menos un snapshot por minuto, historia desde 2015
  **según exchange**. En spot, OKX tiene Order Book Data ✅; en derivados, el
  chart solo muestra Market Data/Derivatives Data y no publica una leyenda que
  garantice order book.
- **Market depth snapshot** (REST, derivados): al menos 1 snapshot/min, 10 % de
  profundidad; se alimenta del raw snapshot. Kaiko advierte que no todos los
  exchanges entregan el 10 % completo.

El tick L2 de perp no tiene un rango histórico público: el stream conserva 72 h
y la página de derivados habla de CSV deployment sin fechas ni confirmación de
OKX. El tick spot empieza en agosto de 2023. Por eso:

| Producto | Cobertura de los 43 eventos | Conteo |
|---|---|---:|
| Tick L2 spot | desde agosto de 2023; corte inferior 2023-08-01; techo, sujeto al inicio por instrumento | 32/43 |
| Tick L2 perp | stream 72 h; CSV backdated sin rango público; OKX no confirmado | 0/43 confirmados |
| Tick L2 en ambas patas | requiere spot y perp | 0/43 confirmados |
| Snapshot 1/min 10 % spot | OKX Order Book Data ✅; inicio por exchange no publicado | 43/43 potenciales; 0/43 verificados |
| Snapshot 1/min 10 % perp | producto REST/CSV; cobertura OKX no confirmada | 0/43 verificados |
| Snapshot 1/min 10 % ambas patas | requiere spot y perp | 0/43 verificados |

### Corte inferior (supuesto optimista)

Kaiko publica "History since August 2023", no un día exacto. Uso 2023-08-01
como corte inferior: es el inicio más temprano posible y, por lo tanto, el
conteo 32/43 es un techo. La tabla siguiente lista los 43 eventos y el estado
del tick spot: `no` para los 11 anteriores al corte y `potencial` para los 32
posteriores.

| Símbolo | Entrada (UTC) | Lado | Tick spot |
|---|---|---:|---|
| APT | 2023-01-25 12:00 | low | no |
| APT | 2023-02-11 15:00 | low | no |
| APT | 2023-09-24 14:00 | low | potencial |
| APT | 2023-09-25 01:00 | low | potencial |
| APT | 2025-11-06 16:00 | low | potencial |
| APT | 2025-11-07 01:00 | low | potencial |
| ARB | 2023-03-23 20:00 | high | no |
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
| NEAR | 2023-01-04 15:00 | low | no |
| OP | 2026-02-20 03:00 | low | potencial |
| SEI | 2026-06-04 22:00 | low | potencial |
| SOL | 2023-01-03 07:00 | low | no |
| SOL | 2023-01-03 16:00 | low | no |
| SOL | 2023-01-04 01:00 | low | no |
| SOL | 2023-01-04 10:00 | low | no |
| SOL | 2023-01-04 23:00 | low | no |
| SOL | 2025-01-19 22:00 | low | potencial |
| SOL | 2025-10-10 22:00 | low | potencial |
| SUI | 2023-05-09 22:00 | low | no |
| SUI | 2023-05-10 09:00 | low | no |
| TIA | 2025-05-08 10:00 | low | potencial |
| TRX | 2026-10-29 22:00 | low | potencial |
| TRX | 2026-10-30 07:00 | low | potencial |
| TRX | 2026-10-30 16:00 | low | potencial |
| TRX | 2026-10-31 10:00 | low | potencial |
| XRP | 2025-10-10 22:00 | low | potencial |

Tick perp y snapshot de ambas patas: sin confirmar para los 43; el detalle está
en la tabla de productos anterior. El snapshot 1/min podría cubrir los 43, pero
el inicio spot y la cobertura perp no están publicados. No se afirma que la
cobertura real sea 43/43 ni 0/43: solo hay 0/43 eventos con tick en ambas patas
confirmados. Falta una consulta de `access.data_range` o una cotización escrita.

### CoinAPI

La página pública de OKX confirma L2, spot y perp, y snapshots históricos; la
FAQ confirma que `/v1/symbols?filter_exchange_id=OKX` devuelve
`data_orderbook_start/end` por símbolo. Pero el endpoint devuelve **HTTP 401**
sin API key, no hay `COINAPI_KEY` en `.env.example` ni en el entorno, y los CSV
de metadatos enlazados desde la documentación (`assets.csv`, `exchanges.csv`)
redirigen con **HTTP 307** a
`https://www.coinapi.io/products/market-data-api/docs`, no al archivo. La
cobertura exacta de los 15 símbolos y las 43 fechas **no se pudo cerrar** sin key
o cotización. No se creó cuenta y no se compró nada.

### Conclusión

- Kaiko: **15/15 instrumentos** spot y perp; **32/43 con tick spot** (techo);
  **tick perp y snapshot de derivados: cobertura y rango sin confirmar**;
  **0/43 eventos con tick L2 en ambas patas confirmados**; **snapshot 43/43
  potencial solo si se confirman la cobertura perp y el inicio spot; 0/43
  verificado**.
- CoinAPI: **no verificable** con metadatos públicos; el metadato exacto existe
  pero requiere key. La matriz se actualiza a "requiere key o cotización", no a
  "cubre 15/15".

### Qué falta para cerrar cada uno

Para CoinAPI, una consulta de metadata, no una compra de datos:

```bash
curl -s -H "X-CoinAPI-Key: $COINAPI_KEY" \
  "https://rest.coinapi.io/v1/symbols?filter_exchange_id=OKX"
```

Hay que filtrar los 15 `asset_id_base`, los `symbol_type` SPOT/PERPETUAL y
comparar `data_orderbook_start`/`data_orderbook_end` con cada entrada. Aun con
key, el metadato es un rango exterior: la FAQ advierte que la disponibilidad
varía por exchange, símbolo y tipo de dato, y no garantiza que cada dataset esté
disponible o actualizado.

Para Kaiko, esta consulta de cobertura con key no se ejecutó (no hay key); es
una plantilla, no una descarga masiva:

```bash
curl -s -H "X-Api-Key: $KAIKO_API_KEY" \
  "https://us.market-api.kaiko.io/v2/data/order_book_snapshots.v1/exchanges/okex/perpetual-future/apt-usdt/snapshots/depth?start_time=2023-01-25T00:00:00Z&end_time=2023-01-26T00:00:00Z&page_size=1"
```

El campo `access.data_range` confirma el inicio y el fin del snapshot para ese
instrumento; repetir para spot y para las 15 bases. Para tick perp, el replay
solo cubre 72 h: hay que pedir por escrito el rango de `All bids and asks` y el
canal CSV/Stream. Plantilla de cotización: (i) rango de tick perp de OKX por
base; (ii) cobertura y inicio de raw snapshots de OKX spot/perp; (iii) canal,
formato y licencia.

## Alternativas: costo y licencia

| Fuente | Precio de lista | Mínimo o ruta completa | Licencia | Veredicto |
|---|---|---|---|---|
| **OKX histórico** | $0 | 9,3 GB, 10–15 min, sin API key | Personal no comercial; no publicar; API Agreement 9.4 | **Primaria** |
| **Tardis.dev** | $650/mes Academic; $1.200 Solo; $2.200 Professional; $6.000 Business | Academic solo trimestral/anual; 4 años de historia exige anual: **desde $7.800/año**; spot+swap puede requerir más de un plan | Interna, research o personal; sin redistribución; derivados en reportes | Cara; solo si se necesita tick-level |
| **Crypto Lake** | $80/mes individual (300 GB); $500/mes empresa | Un mes; 14 pares; `book` 20 niveles; `book_delta_v2` a confirmar | Interna; sin redistribución | No cubre los 15 |
| **CoinAPI** | API $79/$249/$599; Flat Files order book $8/GiB las primeras 1, $4 las siguientes 9 y $2 sobre 10, por día/SKU | Flat Files es un cargo separado; el REST histórico es limitado; el book por WebSocket requiere Pro y hay que verificar profundidad | Interna; sin reventa; revisar contrato | Solo con cotización |
| **Kaiko** | L2 agregado desde $2.000/mes; L2 tick desde $2.500/mes; custom | Contrato enterprise | Interna; sin redistribución; custom | Sobredimensionada |
| **OKX VIP tick** | Sin fee de datos separado; requiere VIP4 | Solo últimos 3 meses; solo futuros/perp | Personal; no publicar | No completa |
| **OKX WebSocket** | Gratis `books`; VIP4 para tick | Solo forward | Personal; no publicar | Captura, no histórico |

Ninguna alternativa tiene un precio cerrado para las dos patas de los 43: OKX
$0; Tardis desde **$7.800/año por plan** (mínimo, no necesariamente spot+swap);
CoinAPI cobra Flat Files por GiB; Crypto Lake no cubre el universo; Kaiko exige
cotización. La comparación de costo no se cierra sin esa cotización y sin
confirmar el plan Tardis.

### Lo que no resuelve ninguna

Ninguna fuente histórica de L2 responde si **nuestras** órdenes se habrían
llenado. El L2 es market-by-price: no contiene IDs de orden, prioridad en cola,
fills parciales, latencia de nuestra orden ni el riesgo de que una pata se
ejecute y la otra no. Tampoco contiene nuestro tamaño ni nuestra hora exacta de
envío. Tardis y Kaiko mejoran la granularidad, no convierten L2 en MBO ni en un
simulador de fills.

## Lectura para este proyecto

- **OKX** es la única opción con costo cero y cobertura empírica 43/43. La
  licencia histórica permite desarrollar una estrategia propia, pero el API
  Agreement vigente es más estrecho y no menciona investigación o backtesting:
  la lectura conservadora es que el paper interno **podría** encajar, y hay que
  confirmarlo con OKX antes de publicar o comercializar. No commitear los
  `.tar.gz` ni derivados que reproduzcan el libro.
- **Tardis** solo se justifica si hace falta validar tick-by-tick: el mínimo
  anual es **$7.800** (Academic, un plan) y spot+swap puede sumar. No mide fills.
- **Crypto Lake** no cubre los 15 símbolos: 14 pares OKX y TIA no está en su
  L2; además, `book` es de 20 niveles y `book_delta_v2`/`deep_book_1m` requieren
  confirmar disponibilidad. **CoinAPI** necesita Flat Files para profundidad
  completa, que se cobran aparte. No reemplazan a OKX.
- **Kaiko** cubre 15/15 instrumentos, pero solo el tick spot está confirmado a
  nivel exchange; el tick perp y el snapshot de derivados siguen sin
  confirmación pública. La
  cobertura exacta y los conteos están en la sección «Cobertura exacta» de este
  documento. **CoinAPI** tiene el metadato por símbolo, pero el endpoint exige
  API key y los CSV públicos redirigen al hub de docs; no se pudo cerrar sin
  key. **OKX VIP** solo cubre 4 eventos TRX y solo la pata SWAP; **OKX
  WebSocket** es forward. Ninguno cierra la pregunta por sí solo.

## Por qué la ejecutabilidad sigue abierta

1. **El libro no es la ejecución.** Se puede medir spread, profundidad y
   book-walk, pero no la probabilidad de fill, la cola, los parciales, la latencia
   ni el riesgo de pierna.
2. **La cadencia histórica es coarse.** En 2026 el snapshot puede ser de 900 s;
   el módulo de 5000 niveles solo existe desde 2025-11-01. En 2023–2025 el límite
   es 400 niveles.
3. **La muestra es seleccionada.** Son 43 colas, no el universo del walk-forward;
   el resultado condiciona a eventos ya identificados.
4. **La licencia no permite publicar el crudo.** El proyecto puede investigar en
   paper, pero no redistribuir los archivos; eso limita la reproducibilidad
   externa.
5. **No hay MBO ni fills propios.** Para saber si una orden de $2k o $25k se
   habría ejecutado hace falta una captura prospectiva y un simulador de fills,
   no otro archivo histórico.

Por eso la fuente de L2 es usable para una **revisión de robustez del libro**,
pero no para cerrar la pregunta de ejecución. La conclusión del estudio de libro
—round-trip mediano 18,42 pb a $2k, 21/43 sin $2k de profundidad a 10 pb— sigue
siendo un resultado de libro, no una prueba de fills.

## Recomendación antes de descargar

1. **No comprar Tardis, Crypto Lake, CoinAPI ni Kaiko** para responder solo
   spread/profundidad: OKX ya cubre los 43 eventos y es gratis. La verificación
   de CoinAPI es una consulta de metadata con key, no una compra de datos; la de
   Kaiko es una consulta de cobertura (tick y snapshot), no una descarga de
   market data.
2. Si se quiere auditar la cadencia 60 s frente a 900 s, usar el módulo 5 de OKX
   para 2026 y el módulo 4 para 2023–2025; no hace falta una suscripción.
3. Para ejecutabilidad, la fuente correcta es una **captura forward paper**:
   `books` público de 400 niveles/100 ms, sin órdenes, con un simulador de cola,
   parciales, latencia y dos patas. `books-l2-tbt` (10 ms, VIP4) mejora la
   granularidad, pero sigue sin dar fills históricos. El diseño concreto, con
   umbrales y regla de decisión, está en el
   [pre-registro forward de ejecución](../preregistration-forward-execution.md).
4. Antes de publicar el repositorio o usar esto comercialmente, pedir permiso
   escrito a OKX y revisar la licencia; las tablas derivadas no son lo mismo que
   redistribuir los archivos crudos.

## Fuentes consultadas

- OKX Historical Market Data: <https://www.okx.com/historical-data>
- OKX Historical Data Terms: <https://www.okx.com/help/historicaldata-terms-and-conditions>
- OKX API Agreement, sección 9.4: <https://www.okx.com/en-us/help/okx-api-agreement>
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
- CoinAPI metadata tables (incluye los CSV que redirigen): <https://www.coinapi.io/products/market-data-api/docs/metadata-tables/introduction>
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

**No se descargó market data en este relevamiento.** Se consultaron metadatos
públicos de Kaiko (instrumentos y cobertura) y páginas públicas de CoinAPI; no
se compró ninguna licencia, no se creó cuenta y no se usó API key. Los números
de cobertura de OKX provienen de la evidencia ya existente
(`docs/evidence/basis-execution-book-2026-11-29.json`); las fuentes externas se
consultaron solo en sus páginas públicas. La consulta a `/v1/symbols` de
CoinAPI devolvió HTTP 401 sin key; no se creó cuenta.

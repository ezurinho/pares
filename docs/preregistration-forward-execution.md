# Pre-registro — Experimento forward de ejecución con el canal `books` público de OKX

**ID:** `forward-execution-okx-books-2026-11-29`  
**Estado:** `preregistered`; **no activado**. No hay captura, datos, órdenes ni
licencia comprada.  
**Fecha:** 2026-11-29. **Modo:** paper, `live_enabled=false`.  
**Relación:** línea separada del walk-forward de pares y del carry. No comparte
capital, kill, ledger ni pre-registro. Es una medición de ejecución, no una
estrategia.  
**Origen:** recomendación 3 de
[`okx-l2-source-2026-11-29.md`](studies/okx-l2-source-2026-11-29.md) y límites
de [`basis-execution-book-2026-11-29.md`](studies/basis-execution-book-2026-11-29.md).  
**Naturaleza:** prospectivo y **no ciego**. El resultado histórico se conoce; este
documento congela qué se mide, cómo se decide y qué no se va a buscar. No
reescribe el resultado histórico: decide si la línea cerrada se reabre para un
piloto.

## 1. La pregunta y el resultado que cambiaría la conclusión

La conclusión vigente es negativa: las dislocaciones de 50–300 pb **no están
demostradas como ejecutables** a $2k. El libro histórico da un round-trip proxy
mediano de **18,42 pb** y un neto mediano de **+6,68 pb**, con solo **24/43**
eventos positivos y un p25 de **−33,07 pb**; a $25k quedan 11/42 positivos y a
$100k, 4/30. La línea se cerró como hipótesis operable y 75/8 quedó como
referencia de reapertura condicionada a datos de ejecución.

Este experimento produce esos datos de ejecución. No envía órdenes: mide el
**libro público**, los **prints públicos** y la **latencia del feed**, y simula
fills contrafactuales con un modelo de cola declarado. La pregunta primaria no
es si la estrategia gana, sino si el coste de ejecución forward es
**materialmente menor** que el proxy histórico como para reabrir la línea.

> **Regla de cambio de conclusión.**
>
> **Reabrir para un piloto (ruta maker, primaria).** Con los 40 eventos históricos
> long-basis y al menos 40 episodios T2 long-basis, la política maker (P1), con
> fills contrafactuales, debe reducir el coste total mediano en **≥10 pb** frente
> a los **49,64 pb** históricos long-basis (30 de fees + 19,64 de round-trip). Es
> decir, coste total ≤**39,64 pb** y round-trip ≤**14,64 pb** con fees maker de
> 25 pb. Además: límite inferior unilateral del 95 % de la reducción **>4 pb**;
> mejora de ejecución pura, mediana de `delta_exec_P1_i = round_trip_hist_i −
> round_trip_P1_pes_i`, ≥**5 pb** con límite inferior 95 % >**0 pb**; completion
> ≥**95 %**, one-leg-only ≤**5 %**, leg-loss p95 ≤**5 pb**, markout adverso p95
> ≤**5 pb**, latencia estable en 50/150/400 ms, T1/T2 transportables y `net_P1`
> mediano ≥**+15 pb** con ≥**60 %** de los 40 eventos long-basis positivos.
>
> **Reabrir solo taker (ruta secundaria, si la maker falla).** Reducción del
> round-trip ≥**10 pb** (round-trip ≤**9,64 pb**), con límite inferior unilateral
> del **97,5 %** >4 pb; completion ≥**95 %**, one-leg-only ≤**5 %**, leg-loss p95
> ≤**5 pb**, `net_P0` mediano ≥**+15 pb** y ≥**60 %** positivos; sin markout ni
> cola, que son de P1. Es una prueba secuencial: la ruta taker solo se evalúa si
> la maker no cumple.
>
> **Confirmar la negativa y cerrar.** `delta_all_in` mediano ≤**0 pb** **y**
> `delta_exec_P0` mediano ≤**0 pb**, o completion <**80 %** en ambas políticas,
> o one-leg-only >**15 %** en ambas, o leg-loss p95 >**15 pb** en ambas, o `net_P1`
> y `net_P0` medianos ≤**0**.
>
> **Sin cambio.** Cualquier otro resultado. La línea sigue cerrada, el proxy
> histórico se mantiene y la pregunta sigue abierta.

El umbral de 10 pb no es arbitrario: es la reducción que lleva el coste total
long-basis de 49,64 a 39,64 pb y, **con un coste constante en el objetivo**,
permite que **25/40** eventos históricos queden positivos (62,5 %), frente a
21/40 (52,5 %) con el coste actual. De esos 10 pb, hasta **5 pb** provienen del
cambio de fee taker→maker; por eso la ruta taker (mismos 30 pb) se prueba por
separado y se exige `delta_exec_P1` como co-primario: aísla la mejora de
ejecución pura. No se puede exigir más: con los 30 pb de fees históricos, incluso
con coste de ejecución cero, solo **28/40** eventos superan el piso; con los 25
pb de P1 el techo sube a **30/40** (75 %), pero la meta de 60 % queda por debajo
de ambos. El 70 % es el techo de la muestra de 30 pb, no una meta alcanzable. El
umbral de +15 pb de `net_P1` es una compuerta conservadora; a modo de ilustración, si el coste forward fuera constante en el
objetivo, la proyección sería +18,33 pb. El p25 proyectado sigue negativo (≈−12,9 pb), así que la reapertura es
para un **piloto con control de riesgo**, no una declaración de edge. La sección
10.2 es la norma; este bloque es el resumen.

## 2. Punto de partida y por qué hace falta forward

Los 43 eventos canónicos están en
[`basis-execution-2026-11-29.json`](evidence/basis-execution-2026-11-29.json):
15 símbolos, 31 fechas, 36 pares símbolo/día y 72 archivos de libro. El probe de
libro midió 43/43, sin `stale`, `invalid` ni `crossed`, y 9.297,94 MB. La
muestra es **40 long-basis** (perp barato: long perp / short spot) y **3
short-basis** (perp caro: short perp / long spot).

| Muestra | n | Round-trip $2k | Neto $2k | Positivos | p25 neto |
|---|---:|---:|---:|---:|---:|
| Todos | 43 | 18,42 pb | +6,68 pb | 24/43 | −33,07 pb |
| Long basis | 40 | 19,64 pb | +6,39 pb | 21/40 | −37,77 pb |
| Short basis | 3 | 11,01 pb | +19,69 pb | 3/3 | +12,89 pb |

*Short-basis n=3: mediana y p25 descriptivas, no generalizables.*

La muestra long-basis es la primaria: 40/43 eventos y una sola dirección de
inventario. Los 3 short-basis no se pueden generalizar y no deciden. El
round-trip de 19,64 pb long-basis incluye los cuatro fills (entrada y salida de
spot y perp) y los fees de 30 pb se suman aparte: el coste total histórico
mediano es **49,64 pb**.

El límite del libro histórico no es el precio: es que **no contiene fills, cola,
latencia ni riesgo de pierna**. El probe reconstruye el libro en el timestamp de
entrada y camina los niveles, pero asume que una orden de mercado cruza todo lo
visible en ese instante. No dice si una orden maker en el touch se habría
llenado, cuánto habría esperado, ni qué habría pasado con la pata opuesta. Eso
solo se puede medir hacia adelante.

## 3. Qué mide y qué no

| Categoría | Elemento | Cómo se obtiene |
|---|---|---|
| **Medido** | Spread, profundidad, mids, book-walk, divergencia entre patas, prints, latencia del feed | `books`, `bbo-tbt`, `trades`, timestamps locales |
| **Medido** | Coste realizado de cada fill simulado, fees, markout, exposición desnuda | Cálculo sobre los datos anteriores |
| **Inferido** | Fill contrafactual, posición en cola, tiempo de fill | Modelo de cola declarado y escenarios de latencia |
| **Asumido** | Latencia de la orden (50/150/400 ms), timeout maker (5 s), fees VIP0 | Parámetros congelados, no medidos |
| **No medido** | Fills reales, latencia real de la orden, MBO, liquidez oculta, borrow, funding, PnL de la estrategia, otras venues | Fuera de alcance |

El experimento **no prueba que una orden real se habría llenado**. Un fill es
una inferencia: dado el libro y los prints observados, y dado un modelo de cola,
la orden se habría llenado en tal momento y a tal precio. La conclusión se
limita a esa inferencia. Por eso la decisión usa el escenario **pesimista** de la cola
y no el optimista.

## 4. Diseño en una página

### 4.1 Brazos de captura

| Brazo | Disparador | Ventana | n esperado | Papel |
|---|---|---|---:|---|
| **T0** | Hora aleatoria, 1 por símbolo/día, estratificada por hora UTC | 30 s | ~2.700 en 180 d | Control negativo y línea base de coste en calma |
| **T1** | Cierre horario con `50 ≤ abs(basis) ≤ 300` pb, ambos libros frescos | 5 s antes a 30 s después | ~5 en 180 d; ~10 en 365 d | Transportabilidad y timing de la regla |
| **T2** | Cruce de `50 ≤ abs(basis) ≤ 300` pb con persistencia ≥1 s, fuera de la ventana T1, cooldown 60 min por símbolo | 30 s | 36–180 en 180 d (supuesto) | Muestra primaria de coste, cola y pierna |
| **T2x** | Cruce de `abs(basis) > 300` pb con persistencia ≥1 s, misma frescura y cooldown | 30 s | se reporta aparte | Estrato exploratorio; no decide |

T2 cuenta los cruces de 50–300 pb; el mínimo primario es **40 episodios T2
long-basis**. Los cruces >300 pb van a **T2x**, un estrato exploratorio que no
entra en la muestra primaria. T2 no es la regla operativa: es una muestra más
amplia de **liquidez en dislocación**. T1 valida que los eventos horarios no son
sistemáticamente distintos. La transportabilidad se evalúa **por política**:
`round_trip_P1` para la ruta maker y `round_trip_P0` para la taker, cada una con
su propia mediana pooled T1 vs T2; no se mezclan políticas. Si T1 es >5 pb más
caro, se usa T1; si es >5 pb más barato, se usa T2; si está dentro de ±5 pb, se
usa la distribución **más cara** de las dos para la compuerta primaria, y el
pooled queda como sensibilidad descriptiva. El detalle por símbolo es
descriptivo y no cambia la elección. Con <8 T1 long-basis, la transportabilidad
de la política correspondiente queda `unverified` y no se reabre esa ruta.

### 4.2 Políticas

| Política | Entrada | Salida | Fees | Papel |
|---|---|---|---:|---|
| **P0 taker** | IOC a mercado en ambas patas | IOC a mercado, inmediata | 30 pb | Réplica forward del proxy histórico; control |
| **P1 maker** | Post-only en el touch de ambas patas, timeout 5 s | Taker IOC al completar o al cancelar | 25 pb | Candidata a la reducción de coste |

Ambas se miden en la **misma ventana y el mismo libro**. El round trip es
inmediato: se abre y se cierra dentro de la ventana, sin periodo de tenencia. No
se mide PnL de la estrategia, funding ni borrow; se mide el coste de ejecución
que se resta al bruto histórico. La salida es una **liquidación de medición**, no
la regla de salida de la estrategia.

### 4.3 Tamaños y direcciones

- **$2k por pata**: primario. Es el tamaño del proyecto (10 % de 20k).
- **$25k por pata**: secundario; robustez de tamaño.
- **$100k por pata**: exploratorio; solo profundidad y book-walk.
- **Long basis**: primario (40/43).
- **Short basis**: descriptivo (3/43); no decide.

## 5. Fuente y captura

### 5.1 Endpoint y canales

- WebSocket público de producción: **`wss://ws.okx.com/ws/v5/public`**. El puerto
  8443 dejó de aceptar conexiones el **2026-10-31**; solo queda 443. No se usa
  ningún endpoint privado ni se envía `login`.
- `bbo-tbt` continuo para los 30 instrumentos (15 símbolos × spot + swap): 1
  nivel tick-by-tick, barato, para detectar T2 y calcular el basis.
- `books` bajo demanda y en ventanas horarias: 400 niveles, snapshot inicial e
  incrementos cada **100 ms**.
- `trades` continuo para los 30 instrumentos: prints públicos con `px`, `sz`,
  `side` (lado taker) y `ts`. Es la fuente de verdad para la cola y para validar
  el libro.
- `GET /api/v5/public/instruments` diario: `ctVal`, `tickSz`, `lotSz`, `minSz`.
- `GET /api/v5/public/time` cada 30 s: offset de reloj.

### 5.2 Integridad del libro

`books` manda un snapshot completo de 400 niveles y luego incrementos cada 100
ms. Cada mensaje trae `action` (`snapshot`/`update`), `seqId` y `prevSeqId`. El
campo `checksum` fue deprecado el **2026-06-23** y siempre vale 0: **no se usa**.
La integridad se basa solo en la secuencia:

| Caso | Acción |
|---|---|
| `prevSeqId == last_seqId` | Aplicar el incremento |
| `asks: []` y `bids: []` con `seqId == prevSeqId` | Heartbeat; no es gap |
| `prevSeqId != last_seqId` | Descartar el libro, re-suscribir y marcar `resync` |
| `seqId < prevSeqId` | Reset de secuencia; re-suscribir y marcar `reset` |
| Gap dentro de ±5 s del placement | Episodio `invalid`; no entra en la muestra |
| Libro cruzado o sin bids/asks | Episodio `invalid` |

Si el `books` no se actualiza durante >2 s pero el `bbo-tbt` o los `trades` sí,
se marca `stale` y el episodio no entra. Un libro quieto sin prints es `quiet`,
no `stale`.

### 5.3 Límites y suscripciones

- **480** solicitudes `subscribe`/`unsubscribe`/`login` por conexión y por hora.
- **3** conexiones por segundo por IP; backoff exponencial.
- La conexión se cierra si no hay datos en 30 s; se envía `ping` y se espera
  `pong` cada 20 s.
- Las ventanas T1 se suscriben 5 s antes del cierre horario; T0 y T2, bajo
  demanda. El presupuesto es <300 solicitudes/hora; se usa un token bucket y se
  registra el conteo.
- No se usan `books-l2-tbt` ni `books50-l2-tbt`: requieren VIP4 y no son el
  canal pedido. `books` es público y suficiente para 400 niveles a 100 ms.

### 5.4 Reloj y latencia

- El host usa NTP/chrony. Cada 30 s se mide el offset contra
  `/api/v5/public/time` con 20 muestras; se registra la mediana y el MAD.
- Si `|offset| > 10 ms` o el MAD > 5 ms, la captura se pausa: los datos de
  latencia no son interpretables.
- La latencia del feed es `recv_local − msg.ts − offset`, en ms. Se reporta
  p50/p90/p99 por canal e instrumento. Es una medida **del feed**, no de la
  orden.
- La latencia de la orden es un **escenario**, no una medida: 50, 150 y 400 ms.
  El caso base es 150 ms; la asimetría entre patas se estresa con 150/300 ms y
  300/150 ms. Si la etiqueta de decisión cambia entre 50 y 400 ms, el resultado
  es `latency_sensitive` y no se reabre.

### 5.5 Datos, lake y licencia

- La captura escribe solo en `data/paper-exec/` (ignorado por git, igual que
  `data/`). **No escribe en `data/lake`**: el colector no importa el writer del
  lake y tiene un guard que aborta si la ruta resuelve dentro de `lake_dir`.
- Se guardan métricas derivadas y un JSONL por episodio; el feed continuo vive
  en un ring buffer en memoria. Se conservan los mensajes `books` crudos de ±2 s
  alrededor del placement para una muestra de auditoría (≤10 % de episodios,
  tope 2 GB) y se rotan.
- No hay API keys, ni canal privado, ni endpoints de órdenes, ni `live_enabled`
  distinto de `false`. El colector no puede enviar órdenes porque no tiene código
  de órdenes ni credenciales. La programación T0/T1 se genera con una semilla fija
  (`schedule_seed`) y se hashea antes de la captura.
- La licencia de OKX es de uso personal no comercial; el API Agreement 9.4
  prohíbe publicar o redistribuir el dato. La captura es interna, paper y sin
  redistribución; los archivos crudos no se commitean. Antes de activar hay que
  confirmar con OKX que la captura continua de datos públicos para investigación
  interna es aceptable. Si la respuesta es negativa, el experimento no se
  activa.

### 5.6 Contrato mínimo del registro

| Archivo | Campos mínimos |
|---|---|
| `episodes.jsonl` | `episode_id`, `arm`, `symbol`, `direction`, `policy`, `t_signal`, `t_decision`, `t_place`, `notional_usd`, `entry_fills`, `exit_fills`, `fees_bp`, `cost_bp`, `completion`, `one_leg_only`, `leg_loss_bp`, `queue_ahead_usd`, `book_age_ms`, `feed_lag_ms`, `quality_flags`, `run_id`, `code_sha256`, `config_sha256` |
| `fills.jsonl` | `episode_id`, `leg`, `phase`, `ts`, `px`, `qty_native`, `qty_unit` (`contract`/`base`), `notional_usd`, `fee_bp`, `mid_at_fill`, `slippage_bp`, `queue_wait_ms`, `fill_model` |
| `manifest.json` | `run_id`, `started_at`, `ended_at`, `endpoint`, `schedule_seed`, `schedule_sha256`, `instruments_sha256`, `clock_offset_ms`, `clock_mad_ms`, `code_sha256`, `config_sha256`, `preregistration_sha256`, `lake_write_guard`, `orders_enabled`, `live_enabled` |

## 6. Episodios y ciclo de vida

### 6.1 Definiciones

- **Basis:** `(mid_perp / mid_spot − 1) × 10.000`, con mids de `bbo-tbt`.
- **Frescura:** ambos BBO con edad ≤250 ms y skew entre patas ≤250 ms.
- **T2:** `50 ≤ |basis| ≤ 300` pb durante ≥1.000 ms continuos, con ambos libros
  frescos; cooldown de 60 min por símbolo. No se repite el mismo episodio.
- **T2x:** `|basis| > 300` pb durante ≥1.000 ms continuos, con la misma frescura
  y cooldown; estrato exploratorio, no entra en la muestra primaria.
- **T1:** en el cierre horario, `50 ≤ |basis| ≤ 300` pb, con el mismo criterio de
  frescura; entrada en el primer update de `books` después del cierre.
- **T0:** hora aleatoria pre-generada, sin condición de basis; sirve de control
  negativo y línea base.
- **Long basis:** perp barato (`basis < 0`): long perp / short spot.
- **Short basis:** perp caro (`basis > 0`): short perp / long spot.

### 6.2 Ciclo

1. **Señal** en `t_signal` (cierre horario o cruce T2).
2. **Suscripción** a `books` y `trades` de las dos patas; se espera el snapshot.
3. **Decisión** en `t_decision`, cuando el libro está completo y fresco. Si el
   snapshot llega >2 s después del trigger, el episodio es `late_book` y se
   excluye.
4. **Placement** en `t_decision + L`, con `L` del escenario. Se usa el estado del
   libro en ese instante (no el último recibido), porque la orden llegaría a la
   exchange en ese momento.
5. **Entrada** según P0 o P1; se registran fills, parciales y tiempo.
6. **Salida** inmediata al completar ambas patas de entrada, o al cancelar por
   timeout. La salida es IOC a mercado en ambas patas.
7. **Unwind** si una pata queda desnuda: se cancela la orden pendiente y se
   cierra la pata llena a mercado tras 250 ms de gracia.
8. **Cierre** del episodio: se guardan todos los fills, el coste, la calidad y
   los hashes. Un episodio es `complete` solo si entrada y salida llenan ≥99 %
   del notional objetivo en ambas patas.

### 6.3 Exclusiones pre-registradas

Se excluyen, y se reportan como tales, los episodios con: gap de secuencia,
libro cruzado, `stale`, `late_book`, error de suscripción u offset de reloj >10
ms. `would_cross` en P1 **no** es una exclusión: es un no-fill válido y cuenta en
el denominador de completion y one-leg-only. No hay exclusiones discrecionales
ni se repite un episodio para “mejorarlo”. Un episodio excluido no se reemplaza.

## 7. Simulador

### 7.1 Unidades y redondeo

- **Spot:** `sz` en moneda base; notional = `sz × px`.
- **SWAP:** `sz` en contratos; base = `sz × ctVal`; notional = base × `px`. Se usa
  el `ctVal` del snapshot de instruments congelado en la activación.
- **Unidad de cola:** `Q`, `A0` y `V` se expresan en la **unidad nativa** del
  libro: contratos en SWAP, base en spot. `Q_native = notional / px / ctVal` en
  SWAP y `Q_native = notional / px` en spot. Todo notional se reconstruye como
  `Q_native × ctVal × px` (SWAP) o `Q_native × px` (spot).
- **Tamaño:** `Q_native` se redondea hacia abajo a `lotSz`, con mínimo `minSz`.
  El residuo se registra; si supera el 1 % del objetivo, el episodio es
  `size_residual`.
- **Precio:** se redondea a `tickSz`; una orden post-only que cruzaría se rechaza.

### 7.2 Reconstrucción del libro

Se mantiene un libro local por instrumento: snapshot de 400 niveles + incrementos
`seqId`/`prevSeqId`. Se aplican los cambios de cantidad (0 = eliminar nivel) y se
valida el orden de precios. No se usa `checksum`. El libro se reconstruye desde
el snapshot más reciente si hay gap o reset; si el gap ocurre en la ventana de
placement, el episodio se invalida. La resolución temporal del libro es 100 ms;
la de los prints es 1 ms. Esa diferencia se reporta como incertidumbre.

### 7.3 P0 — taker IOC

En `t_place`, se camina el lado de entrada del libro (asks para comprar, bids
para vender) en la unidad nativa del libro, hasta llenar el notional objetivo o
agotar los 400 niveles. Si se agota, el fill es parcial y el resto se cancela (`IOC`). La salida hace lo mismo
en el lado opuesto. Si una pata llena y la otra no, la pata llena se cierra a
mercado tras 250 ms: es el riesgo de pierna de P0. No hay modelo de cola: P0 es
la réplica del book-walk histórico con latencia y dos patas.

### 7.4 P1 — maker post-only

En `t_place`, se coloca una orden post-only en el mejor bid (compra) o mejor ask
(venta). Si el precio cruza el spread en ese instante, se rechaza (`would_cross`): es un
no-fill válido y cuenta en completion. Si no, se calcula la cola delante:

- `A0` = cantidad exhibida en ese precio en el libro reconstruido, en la unidad
  nativa.
- `Q` = tamaño de la orden en la **misma unidad nativa** (`Q_native` de 7.1).
- Los prints con `px == p` y `side` contrario (un `sell` agresor golpea el bid)
  consumen la cola. Los prints del mismo lado no cuentan. Su `sz` ya viene en la
  unidad nativa del instrumento.
- `V(t)` = volumen acumulado ejecutado en `p` desde `t_place`, en la unidad
  nativa.

Se reportan tres escenarios:

| Escenario | Regla de fill | Interpretación |
|---|---|---|
| **Pesimista** | `V(t) ≥ A0 + Q`, o trade-through | No se asume ninguna cancelación delante; escenario conservador de fill |
| **Central** | FIFO con cancelaciones proporcionales | Aproximación; solo diagnóstico |
| **Optimista** | `V(t) ≥ Q` | Estamos al frente de la cola; escenario optimista de fill |

El escenario **pesimista** es el que decide. Si el pesimista no llena pero el
optimista sí, el resultado es `queue_model_dependent` y no se reabre por la ruta
maker. Si el optimista tampoco llena, la ruta maker es inviable en ese episodio.
El trade-through (mejor ask ≤ `p` para una compra, mejor bid ≥ `p` para una
venta) llena el resto: el precio cruzó el nivel. El timeout es 5 s; al vencer se
cancela el resto. Un fill parcial se registra y, si la otra pata no llenó, se
hace unwind.

El escenario central no se usa para decidir; se incluye para mostrar cuánto
depende el resultado de la hipótesis de cancelación. El modelo no pretende replicar el
match engine: no hay MBO ni prioridad de orden individual.

### 7.5 Latencia y secuencia de patas

- Escenario base: ambas patas a 150 ms.
- Estrés: 50 ms, 400 ms y asimetría 150/300 ms.
- La orden se coloca en `t_decision + L`; el libro que se usa es el estado
  capturado en ese instante, no el que se conocía en `t_decision`. Así se mide
  el efecto de la latencia, no se corrige.
- La latencia del feed se reporta aparte; no se suma a `L`. Si el p99 del feed
  supera 250 ms, el episodio se marca `feed_latency_high` y no entra en la
  decisión.
- Si la etiqueta de decisión cambia entre 50 y 400 ms, `latency_sensitive`.

### 7.6 Fees y coste

- P0: spot taker 10 pb + perp taker 5 pb, por lado; 30 pb por round trip.
- P1: entrada maker 8 + 2 = 10 pb; salida taker 10 + 5 = 15 pb; 25 pb por round
  trip. Si una orden maker se rechaza y se reemplaza, no se asume fee taker: se
  registra `would_cross` y no hay fill.
- El coste se mide como **implementation shortfall** contra el mid de decisión:
  `cost_usd = −PnL_realizado_del_round_trip` (la posición queda plana), y
  `cost_bp = cost_usd / notional_objetivo × 10.000`. Incluye spread, impacto,
  deriva de mid por latencia, fills parciales, unwind y fees.
- `round_trip_bp = cost_bp − fees_bp`; es lo comparable con el 19,64 pb
  histórico. `cost_bp` es lo comparable con el 49,64 pb histórico.
- No se usa el modelo `alpha × notional / ADV`: el coste es medido, no modelado.

### 7.7 Riesgo de pierna

Para cada pata se registra el fill y el mid en ese instante. Si una pata llena y
la otra no:

- `naked_ms` = tiempo desde el primer fill hasta el unwind o el fill de la otra
  pata.
- `naked_mark_bp` = PnL de la pata llena contra el mid durante la ventana
  desnuda, con signo de la posición.
- `leg_loss_bp = max(0, −naked_mark_bp)`; se reporta también el PnL con signo.
- `unwind_bp` = coste del cierre a mercado de la pata llena, contra su mid.
- `leg_loss_total_bp` = `leg_loss_bp + unwind_bp`, sobre el notional objetivo.

El coste total ya incluye el unwind; `leg_loss_total_bp` es un **diagnóstico**
para saber cuánto del coste es riesgo de pierna, no se suma dos veces. Para P1 se
mide además el markout adverso a 1 s y 10 s:
`adverse = (px_fill − mid_{fill+Δ}) / px_fill × side`, con `side=+1` para buy y
`−1` para sell; positivo si el mid se mueve en contra. Se reporta el p95 de los
valores adversos; no se suma al coste.

## 8. Métricas

### 8.1 Primarias

| Métrica | Definición | Uso |
|---|---|---|
| `delta_all_in` | Mediana de `C_hist_i − C_fwd_i`, con `C_hist_i = 30 + round_trip_hist_i` y `C_fwd_i = 25 + round_trip_P1_pes_i` (ver 10.1) | Efecto económico de la ruta maker; decide |
| `delta_exec_P1` | Mediana de `round_trip_hist_i − round_trip_P1_pes_i` | Co-primario; aísla la ejecución del fee maker |
| `delta_exec_P0` | Mediana de `round_trip_hist_i − round_trip_P0_i` | Ruta taker; decide la ruta secundaria |
| `net_P1` / `net_P0` | Medianas de `gross_i − C_fwd_i` y `gross_i − (30 + round_trip_P0_i)` | Compuerta de neto por ruta |
| `completion` | Episodios `complete` / episodios válidos | Compuerta operativa |
| `one_leg_only` | Episodios con una pata con fill >0 y la otra con 0 % / válidos; los parciales en ambas se reportan aparte | Compuerta operativa |
| `leg_loss_p95` | Percentil 95 de `leg_loss_total_bp` | Compuerta de riesgo de pierna |
| `markout_1s_p95` | Percentil 95 del markout adverso a 1 s en P1 | Compuerta de selección adversa |

### 8.2 Secundarias

- `round_trip_P0` y `round_trip_P1` (mediana, p25, p75, p95).
- `cost_bp` total y por componente (spread, impacto, latencia, unwind, fees).
- `fill_time_ms` y `queue_ahead_usd` en P1.
- `book_age_ms` en el placement y `feed_lag_ms` por canal.
- `naked_ms`, `naked_mark_bp`, `unwind_bp`.
- `depth_10bp_usd` y `depth_5bp_usd` en el momento de entrada.
- Por símbolo, por hora UTC, por lado y por tamaño.
- `T1` vs `T2` y `T0` vs `T2`, por política (P0/P1).

### 8.3 Calidad

| Chequeo | Umbral / acción |
|---|---|
| Gaps de secuencia | Cualquiera en ±5 s del placement invalida el episodio |
| Libro cruzado | Invalida |
| `stale` | Invalida si hay prints/BBO en la ventana |
| Offset de reloj | >10 ms pausa la captura |
| Feed p99 | >250 ms marca `feed_latency_high` |
| `book_trade_mismatch` | >5 % de prints sin cambio de tamaño en 200 ms → P1 `invalid_for_queue` |
| `would_cross` P1 | Se registra; no es fill |
| `late_book` | Snapshot >2 s tras el trigger: excluido |
| `invalid_for_queue` | >20 % de episodios P1 sin consistencia libro-print: P1 no interpretable |

## 9. Muestreo, potencia y duración

- **T1:** 43 eventos en 1.397 días (2023-01-03 a 2026-10-31) ≈ **0,031/día**
  (≈11,2/año); long-basis, 40 ≈ 0,029/día. En 180 días se esperan ~5; en 365,
  ~10.
- **T2:** no hay tasa histórica directa; el supuesto de planificación es
  **0,2–1,0/día**, por cruces intradía de 50–300 pb. En 180 días, 36–180; en 365,
  73–365. T2x (>300 pb) se cuenta aparte y no entra en la tasa ni en el mínimo.
- **Piloto de 7 días:** mide solo la tasa T2 **long-basis**, los gaps, el offset y
  la latencia; **no analiza costes**. Si la tasa es <0,25/día, la captura se fija
  en 365 días; si es ≥0,25/día, en 180 días. Es una decisión de tamaño de muestra, no un
  vistazo al resultado.
- **Mínimo:** 40 episodios T2 **long-basis** válidos, **≥20 símbolo-días**, y 8
  T1 long-basis. Si a los 180 días no se llega, se extiende una vez a 365. Si a
  los 365 no se llega, el estado es `incomplete`; no se alarga más. El mínimo de
  8 T1 suele exigir la extensión a 365, porque en 180 días se esperan ~5. Si la
  tasa long-basis es <0,11/día, ni 365 días alcanzan 40: el diseño termina
  `incomplete` y no se reabre.
- **Potencia del efecto:** con la dispersión histórica del round-trip long-basis
  (IQR 16,50 pb; σ≈12,2 pb) y n=40, el error estándar de la mediana es ≈2,4 pb y
  el IC 95 % ≈±4,7 pb. Un efecto de 10 pb **en el round-trip** es ≈2× el ancho
  del IC; la potencia aproximada es 70 % para 10 pb y 90 % para 12 pb. Si la
  dispersión forward es
  menor (σ≈8 pb), la potencia sube. Es un **cribado**, no un ensayo
  confirmatorio. El cálculo supone 40 episodios independientes; con clustering el
  SE de la mediana sube. Con 40 episodios en 10 símbolo-días, el SE es ≈4,8 pb y
  el IC inferior de 10 pb ≈2,0 pb, no >4. Por eso se exigen ≥20 símbolo-días y se
  reporta el efecto de diseño; si el IC cluster-robust no supera el umbral, la
  etiqueta es `incomplete` o `no_change`, no `reopen`. La potencia de 70 % es para
  un efecto de **10 pb en el round-trip** (ejecución); con 5 pb de fee, equivale a
  15 pb all-in. El gate mínimo de 10 pb all-in (5 pb de ejecución) está en el
  límite; el diseño está pensado para 7–10 pb de ejecución, que implican 12–15 pb
  all-in (ver 10.1).
- **Secuencia estadística:** la ruta maker se prueba primero con un límite
  inferior unilateral del 95 %. Solo si falla se prueba la taker con 97,5 %. Es
  una prueba secuencial fija; no hay inflación de alpha por mirar dos rutas.
- **Sin vistazos al resultado:** a los 7, 30 y 90 días solo se revisan calidad y
  operación. El análisis de coste se hace al cierre (180/365 días) o al alcanzar
  40 T2, lo que ocurra después.

## 10. Regla de decisión

### 10.1 Re-pricing

Para cada uno de los 40 eventos long-basis:

```
C_hist_i        = 30 + round_trip_hist_i        # coste total histórico
C_fwd_i         = 25 + round_trip_P1_pes_i      # coste total forward maker
delta_all_in_i  = C_hist_i − C_fwd_i            # = 5 + delta_exec_P1_i
delta_exec_P1_i = round_trip_hist_i − round_trip_P1_pes_i
delta_exec_P0_i = round_trip_hist_i − round_trip_P0_i
net_P1_i        = gross_i − C_fwd_i
net_P0_i        = gross_i − (30 + round_trip_P0_i)
```

`C_fwd_i` se toma de la distribución medida de episodios T2 (o T1 si la
transportabilidad lo exige), con bootstrap de 10.000 remuestreos **agrupado por
símbolo-día** en ambos lados. Si los 40 episodios T2 provienen de menos de 20
símbolo-días, la muestra es `incomplete`. Se reportan la mediana de `delta_all_in`,
`delta_exec_P1` y `delta_exec_P0`, su límite inferior unilateral del 95 %, la
mediana de `net_P1` y `net_P0`, la fracción `net > 0` por ruta y el p25. No se
suman medianas: la proyección es evento por evento. El bootstrap es la unidad de
decisión; `net_P1` es un puente descriptivo, no la prueba primaria. La
reapertura maker exige que `delta_all_in` pase la compuerta económica **y** que
`delta_exec_P1_i` tenga mediana ≥5 pb con límite inferior 95 % >0 pb: el ahorro de
fee no puede sustituir a la mejora de ejecución. Con el clustering, un efecto de
ejecución de 5 pb puede quedar en el límite; el diseño está pensado para un
efecto de 7–10 pb. Si el efecto es 5 pb, el resultado puede ser `no_change`, no
`reopen`. La ruta taker usa `delta_exec_P0_i` y `net_P0_i`; no se evalúa con el
fee maker.

### 10.2 Etiquetas

| Etiqueta | Condiciones | Efecto |
|---|---|---|
| `reopen_maker` | `delta_all_in` mediana ≥10 pb; límite inferior 95 % >4 pb; `delta_exec_P1` mediana ≥5 pb y límite inferior 95 % >0 pb; completion ≥95 %; one-leg-only ≤5 %; leg-loss p95 ≤5 pb; markout p95 ≤5 pb; latencia estable; T1/T2 conservador; `net_P1` mediano ≥+15 pb y ≥60 % positivos | Reabrir para un piloto maker, paper, con control de riesgo |
| `reopen_taker` | Solo si maker falla: `delta_exec_P0` mediana ≥10 pb; límite inferior 97,5 % >4 pb; completion ≥95 %; one-leg-only ≤5 %; leg-loss p95 ≤5 pb; `net_P0` mediano ≥+15 pb y ≥60 % positivos; latencia estable; T1/T2 conservador; sin markout ni cola (son de P1) | Reabrir para un piloto taker |
| `confirmed_closed` | `delta_all_in` mediana ≤0 pb **y** `delta_exec_P0` mediana ≤0 pb; o completion <80 % en ambas políticas; o one-leg-only >15 % en ambas; o leg-loss p95 >15 pb en ambas; o `net_P1` y `net_P0` medianos ≤0 | Confirmar la negativa y cerrar la línea |
| `no_change` | Todo lo demás | La línea sigue cerrada; el proxy se mantiene; la pregunta sigue abierta |
| `incomplete` | <40 T2, <20 símbolo-días o <8 T1 al día 365 en la política evaluada; o `transportability_unverified` | No hay conclusión; no se reabre |

Precedencia: `incomplete` > `confirmed_closed` > `no_change` > `reopen_*`. Una
compuerta fallida no se compensa con otra mejor. No se elige la etiqueta más
favorable.

### 10.3 Qué **no** cambia la conclusión

- Un resultado positivo con completion <80 % o one-leg-only >15 %.
- Un resultado que solo funciona con el escenario optimista de cola.
- Un resultado que solo funciona a 50 ms de latencia.
- Un resultado impulsado por los 3 eventos short-basis.
- Un resultado de un solo símbolo o de una sola hora UTC.
- Un resultado de $25k o $100k que no se repite a $2k.
- Un resultado con markout adverso >5 pb: el fill maker es barato pero
  seleccionado.
- Un T2 no transportable a T1 sin una muestra T1 suficiente.
- Un `net_P1` positivo con p25 muy negativo: no es edge robusto; como
  mucho, piloto con riesgo controlado.

### 10.4 Ejemplos ilustrativos

| Escenario | `delta_all_in` | Completion | One-leg | Leg p95 | Etiqueta |
|---|---:|---:|---:|---:|---|
| Maker barato y fiable | 11,6 pb | 96 % | 2,5 % | 4 pb | `reopen_maker` |
| Maker caro o incompleto | 4,6 pb | 72 % | 18 % | 8 pb | `no_change` (pendiente de taker) |
| Intermedio | 8,6 pb | 88 % | 8 % | 7 pb | `no_change` |

Los números son ilustrativos, no datos. El primer caso cumple el umbral de 10 pb
y las compuertas; con 5 pb de fee, `delta_exec_P1` es 6,6 pb y pasa el co-primario.
El segundo falla por coste y por cola en la ruta maker, pero **no** se etiqueta
`confirmed_closed`: la ruta taker no se evaluó; queda `no_change` hasta que P0
falle también. El tercero mejora pero no alcanza el umbral.

## 11. Controles y falsificación

1. **Control negativo T0.** En horas sin dislocación, el coste debe ser bajo y
   estable. Si T0 es más caro que T2, el simulador o la captura están mal; no se
   interpreta T2.
2. **Control positivo sintético.** Se inyecta un libro con fills conocidos
   (niveles, cola, prints y trade-through) y el simulador debe recuperar el fill,
   el precio y el coste. Si no, el simulador no está calibrado.
3. **Determinismo.** El mismo raw y la misma semilla deben dar el mismo fill y el
   mismo coste. Se corre dos veces y se comparan hashes.
4. **Consistencia libro-print.** Un print en `p` debe reducir el tamaño exhibido
   en `p` (salvo reposición). Un mismatch >5 % invalida P1 en ese episodio; P0
   sigue siendo válido.
5. **Inyección de fallos.** Se simulan gaps de `seqId`, heartbeats, resets,
   libros cruzados y offsets de reloj; el colector debe marcarlos, no repararlos
   en silencio.
6. **Ancla P0.** Si el round-trip P0 se aleja >5 pb del 19,64 histórico, se
   investiga antes de interpretar P1: puede ser que el libro vivo sea más
   profundo, más fino o que la latencia pese.
7. **Sin búsqueda de variantes.** No se prueban timeouts, colas, fees, símbolos,
   horas ni tamaños alternativos para “hacer pasar” la regla. Una variante es
   otro pre-registro.

## 12. Trials y multiplicidad

- **1 familia confirmatoria secuencial con 2 rutas:** maker (P1) al 95 %; taker
  (P0) al 97,5 % solo si la maker falla. Ambas a $2k, long-basis, escenario
  pesimista.
- **3 exploratorios:** $25k, short-basis, $100k; T2x (>300 pb) es un estrato
  exploratorio, no un trial. No deciden.
- El timeout (5 s), los escenarios de latencia (50/150/400) y los escenarios de
  cola (pesimista/central/optimista) son **fijos**, no una grilla. El central y
  el optimista son diagnósticos.
- No hay barrido de umbrales, semillas, ventanas ni símbolos. El trial count es
  **1 familia con 2 rutas + 3 exploratorios**; no se presenta como 4
  confirmatorios.

## 13. Activación

Este documento **no se activa ahora**. La captura no empieza hasta que exista
`docs/evidence/forward-execution-activation.json` con:

- `preregistration_id` y `preregistration_sha256` de este archivo;
- `activated_at`, `commit`, `collector_run_id`, `first_capture_ts`;
- `endpoint` (443), `subscription_plan_sha256`, `schedule_seed`,
  `schedule_sha256`, `instruments_sha256`, `config_sha256`, `code_sha256`;
- `clock_offset_ms`, `clock_mad_ms`, `lake_write_guard: true`,
  `orders_enabled: false`, `live_enabled: false`;
- `pilot_t2_per_day` y la duración elegida (180/365).

Antes de activar hay que: implementar el colector; pasar los tests de libro,
cola, unidades y path guard; hacer un dry-run de 24 h sin escritura; verificar el
offset de reloj; confirmar la licencia con OKX; y congelar este archivo. No se
edita después de activar: un cambio de regla, fee, timeout o umbral exige un
pre-registro nuevo con otro ID.

## 14. Límites

- **Fills contrafactuales.** No hay órdenes reales; el fill es una inferencia del
  libro y los prints bajo un modelo de cola. No prueba que una orden real se
  habría llenado.
- **Cola sin MBO.** No se ven las órdenes individuales ni las cancelaciones; el
  escenario pesimista es conservador, no una cota estricta (puede haber liquidez
  oculta o reglas pro-rata). El central es una aproximación.
- **400 niveles y 100 ms.** Más allá del nivel 400 no se ve; el book-walk es una
  estimación conservadora. La resolución del libro es 100 ms; la de los prints,
  1 ms.
- **Una venue.** No se mide el riesgo de pierna entre venues ni el borrow del
  spot. La pata short spot requiere borrow, que no se prueba.
- **Sin funding ni tenencia.** El round trip es inmediato; no se mide funding,
  borrow ni PnL de la estrategia.
- **Fees VIP0.** Si la cuenta cambia de tier, el coste cambia; el pre-registro
  usa los fees de `config/costs.yaml` y los congela.
- **Transportabilidad.** El coste forward 2026–2027 se aplica a eventos
  2023–2026; es un puente contrafactual, no una reescritura de la historia. Si
  T1 y T2 difieren, se usa la distribución más cara **por política** (P1 para
  maker, P0 para taker).
- **Muestra.** 40 T2, ≥20 símbolo-días y 40 eventos históricos dan un cribado,
  no una prueba definitiva. La cola sigue siendo gruesa y el p25 proyectado,
  negativo. Si la tasa long-basis es <0,11/día, 365 días no alcanzan 40 episodios
  y el estado es `incomplete`.
- **Licencia.** La captura continua de datos públicos para investigación interna
  no está confirmada por escrito; es una precondición, no un supuesto.

## 15. Relación con la evidencia y qué significaría cada salida

- **`reopen_maker`:** el coste forward cae ≥10 pb y las compuertas pasan. La
  línea se reabre para un piloto paper, no para producción. El resultado
  histórico no se reescribe: se añade evidencia forward de que el proxy era
  conservador. 75/8 se evalúa en un pre-registro separado; este experimento no
  reabre la regla por sí solo.
- **`reopen_taker`:** la ruta maker no pasa, pero la taker sí. Se reabre un
  piloto taker; la conclusión sobre la cola maker es negativa.
- **`confirmed_closed`:** el coste forward no mejora o la ejecución no es fiable.
  La conclusión negativa se confirma con datos forward y la línea se cierra; no
  se buscan variantes.
- **`no_change`:** el coste mejora algo pero no lo suficiente. La línea sigue
  cerrada, el proxy se mantiene y la pregunta sigue abierta. No se presenta como
  validación.
- **`incomplete`:** no hay muestra o no es transportable. No hay conclusión; no
  se reabre ni se cierra por un resultado parcial.

## 16. Fuentes

- OKX API v5, order book `books`: snapshot de 400 niveles e incrementos cada 100
  ms; `seqId`/`prevSeqId`. <https://www.okx.com/docs-v5/en>
- OKX API v5, `trades`: `sz` en moneda base para spot y en contratos para
  SWAP/FUTURES; `side` es el lado taker; `count` agrega matches.
  <https://www.okx.com/docs-v5/en>
- OKX, WebSocket port 8443 discontinuation: público desde 2026-10-31, solo 443.
  <https://www.okx.com/docs-v5/log_en>
  <https://www.okx.com/en-gb/help/okx-websocket-port-8443-discontinuation-announcement>
- OKX, order book checksum deprecation: desde 2026-06-23 el campo vale 0; usar
  secuencia.
  <https://www.okx.com/help/okx-order-book-channels-checksum-field-deprecation>
- OKX, límites de WebSocket: 480 subscribe/unsubscribe por conexión y hora; 3
  conexiones por segundo por IP. <https://www.okx.com/docs-v5/en>
- OKX Historical Data Terms y API Agreement 9.4: uso personal no comercial; no
  redistribuir ni publicar.
  <https://www.okx.com/help/historicaldata-terms-and-conditions>
  <https://www.okx.com/en-us/help/okx-api-agreement>
- Evidencia del proyecto:
  [`basis-execution-2026-11-29.json`](evidence/basis-execution-2026-11-29.json),
  [`basis-execution-book-2026-11-29.json`](evidence/basis-execution-book-2026-11-29.json),
  [`okx-l2-source-2026-11-29.md`](studies/okx-l2-source-2026-11-29.md),
  [`basis-execution-book-2026-11-29.md`](studies/basis-execution-book-2026-11-29.md),
  [`basis-execution-2026-11-29.md`](studies/basis-execution-2026-11-29.md).

## 17. Qué no se hizo

No se descargaron datos, no se abrió una conexión WebSocket, no se implementó el
colector, no se compró ninguna licencia y no se envió ninguna orden. No se
escribió en `data/lake`. Este documento es un pre-registro de diseño; la
activación y la captura son pasos posteriores y separados.

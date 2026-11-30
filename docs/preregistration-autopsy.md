# Pre-registro cerrado — Autopsia del walk-forward OOS

**ID:** `autopsy-walkforward-okx-perp-41w-2026-11-29`  
**Estado:** cerrado para lectura. El sello de bytes se registra al archivar; este
documento aún no está commiteado ni sellado. **Fecha:** 2026-11-29. **Modo:**
paper, `live_enabled=false`.  
**Árbol:** HEAD `0f78bca`, con cambios locales no commiteados.  
**Evidencia base:** walk-forward de 41 ventanas sobre OKX/perp, desde 2023-01-01,
con IS 180 d, OOS 30 d, paso 30 d.  
**Naturaleza:** pre-registro de **lectura posterior**, no ciego: el resultado
primario ya existe y se conoce. Este documento no pretende ocultarlo; congela
qué se va a leer, cómo se decide y qué no se va a correr, para impedir que la
autopsia derive en una búsqueda de la variante ganadora.

Este pre-registro **no autoriza ninguna variante nueva**. Solo permite leer y
reconciliar artefactos ya guardados. No se vuelve a ejecutar el walk-forward, el
screen, el control positivo, el nulo, el bootstrap, la estabilidad ni ninguna
combinación de flags, semillas, costes, ventanas, universo o kill.

## 1. Objeto y decisión congelada

La autopsia responde una sola pregunta:

> ¿El resultado negativo del walk-forward se explica por la maquinaria, por la
> contabilidad, por el kill, por la selección/muestra o por la estadística de
> cola; o queda simplemente como un **no edge** dentro de lo que la evidencia
> permite distinguir?

No busca un par, una ventana, un umbral ni una variante que convierta la pérdida
en ganancia. No cambia el gate, el universo, la estrategia ni el kill. No
promueve ninguna variante a paper operativo ni a producción.

La autopsia es **válida** solo si se respetan estas condiciones:

1. Los cinco diagnósticos se ejecutan en el orden D1 → D2 → D3 → D4 → D5.
2. Cada uno usa exclusivamente los artefactos listados en la sección 2.
3. Un campo de diagnóstico ausente se marca `blocked`; un input ausente o con
   hash distinto se marca `invalid_input`. Ninguno se reemplaza por una corrida
   nueva.
4. Las reglas de decisión de este documento no se cambian después de ver los
   resultados.
5. El archivo se cierra con la regla de la sección 6, no con una edición
   retroactiva del pre-registro.

Si D1 falla, la autopsia termina como `invalid_control`; si D2 falla, termina
como `invalid_accounting`. En ambos casos **no se interpreta** el resultado del
walk-forward. Si D3, D4 o D5 queda `blocked`, la autopsia puede cerrarse como
`incomplete`, pero no se convierte en una conclusión de edge.

## 2. Evidencia permitida

Solo se permite leer estos artefactos. Los hashes SHA-256 corresponden a la
copia congelada el 2026-11-29; el manifiesto de archivo debe repetirlos completos.
No existe un commit único para toda la evidencia: la procedencia se registra por
input.

| Rol | Ruta | Bytes | SHA-256 |
|---|---|---:|---|
| Base OOS | `data/reports/walkforward_okx_perp_2023-01-01_41w.json` | 162.576 | `0070f326f2e8779381892b904a9766286bb85227f1765c68033d004f1af76468` |
| Diagnóstico sin kill, ya existente | `data/reports/walkforward_okx_perp_2023-01-01_41w_nokill.json` | 1.318.533 | `b0dbe39296aff7d51b314a294b78e6ac5e8bee12785696812ca36fc05edace8d` |
| Estabilidad y calibración IS | `data/reports/stability_okx_perp_2023-01-01_41w.json` | 59.481 | `3733a3f5ed43ea63da62ae8118e2ba39c83102e6a114f207e7019734c60f56a9` |
| Control positivo del motor | `data/reports/controls/positive_control_7_41x180_30_30_b8bee96498.json` | 4.236 | `7c7f8b63816fb7897ed7c02252d6f71a352ccb77ae4197921b2a7d74026fff74` |
| Pre-registro original | `docs/preregistration.md` | 4.002 | `0fd91fab4c438d387f52c9e03812f479ee647a503712e0d4d33a6314aa4bc059` |
| Enmienda de horizonte | `docs/decisions/walkforward-horizon-2026-11-28.md` | 1.873 | `1d3489514b95d0467df2f2e873d398d406c9c539e83d9991b1cce19f507bc1df` |
| Estudio base legible | `docs/studies/walkforward_okx_perp_2023-01-01_41w.md` | 5.108 | `9dc2880348735121b4fbccf1048df8794497ae4bbb3e97ce564b5d402b95c443` |
| Estudio de estabilidad | `docs/studies/stability-2026-11-28.md` | 15.184 | `0c4e33bf8858e0633769cb81a76bddb41e0089846dc4ade97bd7b7f234fece08` |

El control positivo es una comprobación de maquinaria, no un trial de estrategia.
El informe sin kill es un diagnóstico exploratorio ya generado; **no se vuelve a
correr** y no reemplaza el resultado primario. El informe de estabilidad es un
diagnóstico IS; sus repeticiones nulas y de potencia no son trials OOS.

La procedencia declarada por los propios artefactos es:

- Base: `meta.commit = 671d8c3`, `meta.generated = 2026-11-28 22:31 UTC`.
- Sin kill: `meta.commit = 671d8c3`, `meta.generated = 2026-11-28 23:15 UTC`.
- Estabilidad: `meta.commit = 18edc12`, `meta.generated = 2026-11-28`.
- Control: sin `meta.commit` ni `meta.generated`; es sintético y su procedencia
  es el propio JSON y el código del árbol, no un commit que no declara.
- Documentos: copias del árbol de trabajo; su hash es la referencia, no un
  `meta.commit` que no existe.

Si un hash no coincide, el archivo declara el estado global `invalid_input` y el
detalle `input_hash_mismatch`; no reconstruye el dato desde la memoria, desde un
log o desde una corrida nueva.

## 3. Reglas de lectura

- El resultado primario es la corrida **base con kill**. El informe sin kill solo
  alimenta D3 como sensibilidad al horizonte y al kill.
- No se elige la mejor columna, ventana, par o semilla. Se reportan todas las
  columnas preexistentes del payload base: base, estrés de slippage, delay de dos
  barras y funding realizado cuando exista.
- Los importes se leen del JSON en USD; las identidades contables se comprueban
  también en micro-USD cuando el payload las exponga. No se redondea antes de
  comparar.
- Los percentiles del nulo y los intervalos bootstrap se leen tal como están
  guardados. No se agregan repeticiones, no se cambia la semilla y no se
  “mejora” el nulo con un subconjunto de ventanas.
- Un valor `null`, `NaN`, ausente o no finito se reporta como `blocked` con
  detalle `not_available`; no se imputa y no se crea un estado nuevo.
- La autopsia no puede concluir “edge” por un neto positivo aislado. Para
  siquiera usar la etiqueta `edge_candidate`, deben cumplirse **todas** las
  condiciones de D5 y D1/D2 deben estar en `pass`.
- Toda conclusión se limita al plan 41×30 perp, al universo y a los costes
  congelados. No se extrapola a spot, a otro venue, a otro universo ni a un
  régimen futuro.

## 4. Los cinco diagnósticos

Los cinco diagnósticos son de **lectura**. Ninguno crea un trial nuevo, una
variante de estrategia ni un resultado OOS adicional.

### D1 — Control de máquina y causalidad

**Pregunta:** ¿El motor que produjo el walk-forward recupera un edge plantado y
respeta fills y causalidad, o el resultado negativo puede ser un artefacto de la
maquinaria?

**Fuente:** únicamente el control positivo guardado. No se ejecuta el control ni
ningún test de fill/look-ahead otra vez; esos resultados ya están dentro de
`checks` del control.

**Comprobaciones obligatorias:**

- `passed = true` y `real_autopsy_interpretable = true`.
- `engine.fills_ok = true` y `engine.lookahead_ok = true`, además de los checks
  con esas mismas etiquetas.
- El par plantado A–B fue seleccionado en la mayoría de las ventanas, sin pares
  ajenos en ningún shortlist.
- β y half-life recuperadas dentro de las tolerancias del control.
- Al menos 10 trades, neto positivo después de costes, estrés positivo, Sharpe
  base y estrés positivos.
- Kill activo sin dispararse y panel sin edge con 0 trades.
- El check `Los fills se ejecutan al open de su barra` está en `passed=true`:
  cada fill declarado es el open de su propia barra.
- El check `Mutación del futuro no cambia ninguna entrada` está en
  `passed=true`: la mutación del futuro no cambia ninguna entrada.

El control expone esos dos resultados tanto en `engine.{fills_ok,
lookahead_ok}` como en `checks`, con las etiquetas citadas. Se exigen ambos; si
falta cualquiera de los dos, D1 es `blocked`, no `pass`.

**Decisión:** se aplica en este orden:

- `blocked`: falta el JSON, `passed`, `real_autopsy_interpretable`, `engine` o
  alguno de los checks citados.
- `fail`: todos los campos están, pero alguna comprobación es falsa.
- `pass`: todas las comprobaciones son verdaderas.

Un `fail` deja el estado global en `invalid_control`; D2–D5 no se usan para
afirmar nada sobre el edge. No se autoriza repetir el control con otra semilla
para “hacerlo pasar”.

### D2 — Contabilidad y atribución de costes

**Pregunta:** ¿El neto reportado es internamente consistente y los costes están
completamente atribuidos, o la pérdida incluye un error de suma, de signo o de
unidad?

**Fuente:** payload base; para estrés, delay y funding realizado se usan sus
agregados de `performance`. Solo se leen sus campos; no se recalcula la
estrategia.

**Comprobaciones obligatorias:**

La identidad contable es única:

```text
neto = bruto - fees - slippage + funding
costes = fees + slippage - funding
```

- **Base, agregado:** `performance.base.trades.{gross_usd, fees_usd,
  slippage_usd, funding_usd, net_usd}` debe cerrar con tolerancia de **0,01 USD**.
- **Base, ventanas:** para cada `windows[i]` deben existir `gross_usd`,
  `fees_usd`, `slippage_usd`, `funding_usd` y `net_usd`, y la identidad debe
  cerrar con la misma tolerancia.
- **Base, trades:** la suma de `trades[].{gross_usd, fees_usd, slippage_usd,
  funding_usd, net_usd}` debe coincidir con el agregado base, y su número debe
  coincidir con `summary.trades` y `performance.base.trades.count`.
- **Base, suma de ventanas:** la suma de `windows[].{trades, net_usd}` debe
  coincidir con `summary.{trades, net_usd}` dentro de la tolerancia; una ventana
  con `error` no se suma en silencio.
- **Estrés, delay y funding:** solo se exige la identidad en el agregado de
  `performance.<modo>.trades`, porque esos modos no exponen `windows[]` ni
  `trades[]`. Su ausencia de desagregación no es un fallo de D2.
- Los cuatro componentes deben estar presentes y con signo explícito; el funding
  negativo es un costo y el positivo un rebate, no se suma dos veces.
- Se reporta la descomposición: bruto, fees, slippage, funding, neto y
  neto/costes. Una diferencia se reporta como `accounting_mismatch`, con la
  celda exacta.

**Decisión:** se aplica en este orden:

- `blocked`: falta cualquiera de los campos base exigidos (`summary`,
  `performance.base`, `windows[]`, `trades[]` o sus importes), o falta el
  agregado de `performance.{stress, delay_2_bars, realized_funding}.trades` que
  D2 debe reconciliar.
- `fail`: los campos están, pero alguna identidad exigida no cierra dentro de la
  tolerancia; se registra `accounting_mismatch` con la celda exacta.
- `pass`: todas las identidades exigidas cierran.

Un `fail` deja el estado global en `invalid_accounting`; la autopsia no emite
veredicto de edge hasta corregir el reporte, y la corrección no puede ser una
variante nueva: debe ser una corrección del artefacto o un nuevo pre-registro.

### D3 — Kill y horizonte

**Pregunta:** ¿El kill ocultó una estrategia que habría sido positiva, o solo
recortó una pérdida que ya era negativa?

**Fuente:** corrida base con kill y el diagnóstico sin kill **ya existente**. No
se corre un nuevo `--no-kill`.

**Métricas obligatorias:**

- Base: `summary.active_windows`, `summary.active_days`, `summary.active_end`,
  `meta.plan.active_windows`, `meta.plan.active_end`, `summary.net_usd`,
  `summary.net_return`, `summary.trades`, `summary.max_drawdown`, y
  `kill.{passed, checks, reasons}`. `summary.active_end` es una **fecha de corte
  activo**, no un timestamp del kill; el payload no guarda un timestamp de kill.
- Base, ventanas: `windows[].{killed, trades, net_usd, max_drawdown_usd}`; se
  reporta en qué ventanas se activó `killed`.
- Sin kill: `summary.{active_windows, active_days, active_end, net_usd,
  net_return, trades, max_drawdown}`, `kill.{passed, checks, reasons}`, y
  `null.{random_pairs, random_all}.{p_value, sharpe_p_value}`, marcados como
  exploratorios y con `reps`.
- Diferencia base → sin kill y explicación de si el kill cambió el signo, solo
  el tamaño o el horizonte.

**Decisión:** se aplica en este orden y se registra una sola etiqueta:

- `blocked`: falta cualquiera de los campos obligatorios de D3:
  `base.summary.{active_windows, active_days, active_end, net_usd, net_return,
  trades, max_drawdown}`, `base.meta.plan.{active_windows, active_end}`,
  `base.kill.{passed, checks, reasons}`, `base.windows[].{killed, trades,
  net_usd, max_drawdown_usd}`, `nokill.summary.{active_windows, active_days,
  active_end, net_usd, net_return, trades, max_drawdown}`,
  `nokill.kill.{passed, checks, reasons}` o
  `nokill.null.{random_pairs, random_all}.{p_value, sharpe_p_value, reps}`. No se
  genera un diagnóstico nuevo.
- `kill_sensitive`: `base.summary.net_usd <= 0` **y**
  `nokill.summary.net_usd > 0`. Quitar el kill cambia el signo de no positivo a
  positivo. Se registra como sensibilidad; **no** se promueve la variante sin
  kill ni se usa como edge.
- `kill_not_primary`: cualquier otra combinación de signos con datos completos:
  base ≤0 y sin kill ≤0; base >0 y sin kill ≤0; o base >0 y sin kill >0. En
  estos casos el kill no convierte una pérdida en ganancia. El motivo distingue
  la combinación concreta.

No se usa una diferencia de magnitud ni un percentil del nulo para cambiar entre
`kill_not_primary` y `kill_sensitive`: la etiqueta es solo por el signo de los
netos. La significación se decide en D5, no aquí.

### D4 — Selección, muestra y potencia

**Pregunta:** ¿La muestra y la selección permiten distinguir un edge, o el
walk-forward midió una selección inestable con muy pocas ventanas y trades?

**Fuente:** estabilidad IS y ventanas del walk-forward base.

**Métricas obligatorias:**

- Pares distintos que pasaron al menos una vez (`persistence_summary.passed`),
  proporción por ventana en `persistence[].fraction`, máximo de esa proporción y
  Jaccard entre ventanas no vacías. `persistence[].fraction` usa el denominador
  `persistence[].tested` (ventanas en que el par fue testeado), no 41; se
  reportan siempre `windows` y `tested` para no mezclar denominadores. La
  persistencia máxima se calcula solo sobre pares con `tested >= 2`: una única
  observación no cuenta como persistencia.
- Ventanas con selección en el walk-forward de estabilidad
  (`wf_power.windows = 11`), ventanas planificadas (`planned_windows = 41`), y
  ventanas realmente activas de la corrida base (`summary.active_windows`). No
  se confunden las tres: `wf_power.windows` alimenta la curva de potencia, no es
  el número de ventanas activas del walk-forward.
- Mínimo Sharpe anualizado detectable al 80 % de potencia
  (`wf_power.min_sharpe_80`), su margen iid (`wf_power.ci_half_width`), el valor
  planificado (`wf_power.planned.min_sharpe_80`) y el resultado observado. No se
  presenta `ci_half_width` como un IC bootstrap: no lo es.
- Relación entre el mínimo detectable y el resultado observado; no se recalcula
  una curva de potencia nueva.

**Decisión:** se aplica en este orden:

- `blocked`: faltan `persistence_summary.passed`, `persistence[]` con
  `{pair, windows, tested, fraction}`, `jaccard`, `wf_power.{windows,
  planned_windows, min_sharpe_80, ci_half_width, planned.min_sharpe_80}`,
  `summary.{active_windows, active_days}` o `performance.base.trades.count`. No
  se corre una nueva estabilidad.
- `selection_unstable`: no hay ningún par con `tested >= 2` y
  `fraction >= 0,30`; es decir, la persistencia máxima elegible es <0,30 o no
  existe. No se cuenta una sola observación como persistencia.
- `sample_insufficient`: existe un par elegible con `fraction >= 0,30`, pero
  la corrida base tiene `summary.active_days < 60` o
  `performance.base.trades.count < 40`, que son los mínimos de muestra del kill
  ya pre-registrados.
- `selection_stable`: existe un par elegible con `fraction >= 0,30` y la base
  tiene `summary.active_days >= 60` y `performance.base.trades.count >= 40`.
  Esta etiqueta no implica edge.

Si se cumplen `selection_unstable` y `sample_insufficient`, se registra
`selection_unstable` y se deja constancia de la segunda condición en el motivo.

### D5 — Nulo, costes y robustez estadística

**Pregunta:** ¿El resultado primario supera a los nulos y sobrevive a costes,
slippage, delay y funding, o el negativo es robusto?

**Fuente:** base, estrés, delay, funding con su cobertura declarada, nulo
integrado, bootstrap y BTC del payload base. Se leen los valores guardados; no
se agregan repeticiones.

**Métricas obligatorias:**

- `performance.base.trades.net_usd`, `performance.stress.trades.net_usd`,
  `performance.delay_2_bars.trades.net_usd` y sus `sharpe`; los campos de
  costes son los de D2. D5 no repite la identidad contable, consume el
  resultado de D2.
- `null.{random_pairs, random_all}.{p_value, sharpe_p_value}` y `reps` sobre el
  mismo horizonte activo; `bootstrap.{sharpe_low, return_low, reps}`.
- `funding.{coverage, actual_events, events, realized_net_usd,
  realized_delta_usd, break_even_8h_bps}`. Una cobertura de 0 no es “funding
  realizado disponible”.
- `benchmark.{label, start, end, total_return, sharpe, max_drawdown, net_usd}`
  en el mismo tramo.
- `kill.{passed, checks}` y `summary.{active_days, trades, max_drawdown}`.

**Decisión:** se aplica en este orden:

- `blocked`: falta `performance.{base, stress, delay_2_bars}.trades.net_usd`,
  `null.*.{p_value, sharpe_p_value}`, `bootstrap.{sharpe_low, return_low}`,
  `funding.{coverage, actual_events, realized_net_usd}`,
  `kill.{passed, checks}`, `benchmark.*` o
  `summary.{active_days, trades, max_drawdown}`. No se completa con una corrida
  nueva.
- `no_edge`: `performance.base.trades.net_usd <= 0`, o
  `performance.stress.trades.net_usd <= 0`, o
  `performance.delay_2_bars.trades.net_usd <= 0`. Un resultado que desaparece
  con cualquiera de las dos robusteces no es edge, aunque la columna base sea
  positiva.
- `edge_candidate`: solo si se cumplen **todas** estas condiciones:
  1. D1 y D2 están en `pass`.
  2. `performance.base.trades.net_usd > 0`,
     `performance.stress.trades.net_usd > 0` y
     `performance.delay_2_bars.trades.net_usd > 0`.
  3. `null.random_pairs.p_value < 0,05`, `null.random_pairs.sharpe_p_value <
     0,05`, `null.random_all.p_value < 0,05` y
     `null.random_all.sharpe_p_value < 0,05`.
  4. `bootstrap.sharpe_low > 0` y `bootstrap.return_low > 0`.
  5. `funding.coverage > 0`, `funding.actual_events > 0` y
     `funding.realized_net_usd > 0`; con cobertura 0 no hay funding realizado
     y la etiqueta no se usa.
  6. `kill.passed = true` con todos sus `checks[].passed = true`, y D4 es
     `selection_stable`.
- `inconclusive`: la base, el estrés y el delay son > 0, pero falla al menos una
  de las condiciones 3–6. No se promueve ni se presenta como edge.

`edge_candidate` no autoriza una variante nueva: exige un pre-registro
prospectivo separado y no cambia el gate ni el modo paper.

**Regla de cierre:** el veredicto de la autopsia es el de D5, condicionado por
D1/D2. D3 y D4 explican el resultado; no pueden cambiarlo. No se elige la
etiqueta más favorable entre diagnósticos.

## 5. Tabla de salida obligatoria

El informe de autopsia debe incluir exactamente esta tabla, con una fila por
diagnóstico y una decisión terminal:

| ID | Diagnóstico | Estado | Evidencia | Decisión | Motivo |
|---|---|---|---|---|---|
| D1 | Control de máquina y causalidad | `pass` / `fail` / `blocked` | control | | |
| D2 | Contabilidad y costes | `pass` / `fail` / `blocked` | base + variantes | | |
| D3 | Kill y horizonte | `kill_not_primary` / `kill_sensitive` / `blocked` | base + sin kill | | |
| D4 | Selección, muestra y potencia | `selection_stable` / `selection_unstable` / `sample_insufficient` / `blocked` | estabilidad + base | | |
| D5 | Nulo, costes y robustez | `no_edge` / `inconclusive` / `edge_candidate` / `blocked` | base + nulo + bootstrap | | |

Estados globales permitidos (vocabulario único):

- `invalid_protocol`: se corrió una variante nueva, se editó una regla después
  de ver resultados o se reemplazó un `blocked` por un valor inventado.
- `invalid_input`: falta un input, no verifica su hash o se perdió la copia.
- `invalid_control`: D1 falla con datos completos.
- `invalid_accounting`: D2 falla con datos completos.
- `incomplete`: D3, D4 o D5 bloqueado; no hay conclusión de edge.
- `closed_no_edge`: D1/D2 pasan, D3–D5 están completos y D5 concluye `no_edge`.
- `closed_inconclusive`: D1/D2 pasan, D3–D5 están completos y D5 concluye
  `inconclusive`.
- `closed_edge_candidate`: D1/D2 pasan, D3–D5 están completos y D5 concluye
  `edge_candidate`; no es una promoción ni una autorización para correr
  variantes.

Precedencia única, de arriba abajo:

| Orden | Condición | Estado |
|---:|---|---|
| 1 | variante nueva, edición de reglas o `blocked` inventado | `invalid_protocol` |
| 2 | input ausente, hash distinto o copia perdida | `invalid_input` |
| 3 | D1 `fail` | `invalid_control` |
| 4 | D2 `fail` | `invalid_accounting` |
| 5 | D3, D4 o D5 `blocked` | `incomplete` |
| 6 | D1/D2 `pass` y D5 `no_edge` | `closed_no_edge` |
| 7 | D1/D2 `pass` y D5 `inconclusive` | `closed_inconclusive` |
| 8 | D1/D2 `pass` y D5 `edge_candidate` | `closed_edge_candidate` |

Un `closed_*` exige que D3, D4 y D5 tengan una etiqueta distinta de `blocked`.
Si D3 está bloqueado y D5 dice `no_edge`, el estado global es `incomplete`, no
`closed_no_edge`.

## 6. Regla de archivo

### 6.1 Identidad y ruta

- `autopsy_id`: `autopsy-walkforward-okx-perp-41w-2026-11-29`.
- Archivo: `docs/evidence/autopsies/autopsy-walkforward-okx-perp-41w-2026-11-29/`.
- El directorio se crea una sola vez y no se renombra. Si se necesita una
  corrección, se crea `...-v2` y se enlaza el anterior; el `v1` no se edita.
- El `autopsy_id` no se reutiliza para otra corrida ni para otra evidencia.
- **Sellado externo:** este documento no puede contener su propio SHA-256 sin
  circularidad. Se sella al copiarlo a `preregistration.md` y registrar su hash
  en `manifest.json`; hasta entonces es un contenido cerrado, no un archivo
  sellado. Una edición antes del sellado exige un `v2`; después del sellado, la
  copia es inmutable.

### 6.2 Contenido del archivo

```text
autopsy-walkforward-okx-perp-41w-2026-11-29/
  preregistration.md        # copia byte a byte de este documento
  report.md                 # autopsia legible, con la tabla D1–D5
  diagnostics.json          # estados, métricas y decisión de cada D
  manifest.json             # hashes, tamaños, HEAD/procedencia y estado
  inputs/                   # copias de los artefactos de la sección 2
  checksums.sha256          # hashes de todos los archivos del archivo
```

- `inputs/` contiene copias **byte a byte** de los JSON y Markdown de la sección
  2. No se usan enlaces simbólicos ni se transforman los archivos.
- `manifest.json` debe incluir: `version`, `autopsy_id`, `generated_at`,
  `head_commit`, `worktree_dirty`, `input_provenance`, `control_code`,
  `mode: paper`, `live_enabled: false`, `new_variants: false`,
  `trial_count: 0`, `preregistration_sha256`, `input_hashes`, `output_hashes`,
  `bytes`, `archive_complete`, `interpretable` y `status`. `input_provenance`
  es un mapa por ruta con `meta_commit`, `meta_generated` y `source`; no hay un
  `commit` único inventado. Para el control, `meta_commit` y `meta_generated`
  son `null`, y `source` declara que es sintético y que su referencia es el hash
  del JSON. Para los documentos, `source` es `worktree`.
- `control_code` registra los SHA-256 del código que acompaña al control:
  `src/pares/backtest/positive_control.py`,
  `src/pares/backtest/runner.py`, `src/pares/backtest/walkforward.py`,
  `src/pares/backtest/costs.py` y `src/pares/cli.py`.
  Con la copia actual son
  `624a52957b8986deb4577324373c983d2d3a73ac53f5dcdabf4bc4d4e46c532f`,
  `4bb15d20f7ebd60de53818b53e588aea233c6000c72bef523067ea1d558cc74d`,
  `1b5545f2339e9ba4692d12fd03f6f23b6857ddff1c3c46a508b69c7a797ed2a4`,
  `bff8b2a5be1d0e7ea650afe9471175549c2e7f093d14574acf7ef378893465ad` y
  `57b37711e13a42dff7847bacb957b49dad2974c78c6549056dbe077ce737f80e`.
  El control no declara `meta.commit`: estos hashes
  son **código en el momento del archivo**, no prueba de qué código generó el
  JSON. Si faltan, `archive_complete=false` y D1 conserva su trazabilidad solo
  por el hash del JSON y de `engine`.
- `archive_complete` es `true` solo si todos los inputs, outputs y copias
  esperados existen y `checksums.sha256` verifica. `interpretable` es `true`
  solo para los estados `closed_*`. Un estado `invalid_*` o `incomplete` no es
  interpretable aunque el archivo se conserve.
- `diagnostics.json` debe incluir las cinco filas de la tabla, los valores
  numéricos usados, la decisión y el motivo. Un `blocked` debe nombrar el campo
  o artefacto faltante; no se rellena con una corrida nueva.
- `checksums.sha256` usa rutas relativas al directorio del archivo y cubre
  `preregistration.md`, `report.md`, `diagnostics.json`, `manifest.json` e
  `inputs/`.

### 6.3 Inmutabilidad y append-only

- El archivo está **sellado** cuando `manifest.json` tiene un `status`
  terminal de la sección 5 y su `preregistration_sha256` coincide con la copia
  `preregistration.md`.
- `archive_complete=true` solo si todos los inputs, outputs y copias esperados
  existen y `checksums.sha256` verifica. Un `invalid_input` no puede tener
  `archive_complete=true`: se conserva como archivo parcial, no como archivo
  íntegro.
- `interpretable=true` solo para los estados `closed_*`. Los estados
  `invalid_input`, `invalid_control`, `invalid_accounting`, `invalid_protocol`
  e `incomplete` son terminales, pero **no interpretables**: no autorizan una
  conclusión de edge ni una promoción.
- Cerrar no significa que el resultado sea favorable; un archivo `incomplete`
  o `invalid_*` se conserva para auditoría, no se borra.
- No se sobrescribe ningún archivo sellado. Una corrección posterior se hace en
  `...-v2` con `supersedes` y `superseded_by` en los manifiestos.
- El registro de autopsias `docs/evidence/autopsies/archive.jsonl` es
  append-only. Cada línea contiene `autopsy_id`, `closed_at`, `status`,
  `archive_complete`, `interpretable`, `manifest_sha256`, `report_sha256`,
  `new_variants: false` y `trial_count: 0`.
- **No** se escribe este archivo en `docs/evidence/runs.jsonl`: no es una corrida
  y no debe alterar el inventario de trials. El total existente no cambia.
- No se guardan credenciales, rutas de datos personales ni secretos en el
  archivo. Los artefactos son de paper.

### 6.4 Qué invalida el archivo

El archivo queda en un estado no concluyente y no puede usarse como autopsia si:

1. Falta un input, no coincide su SHA-256 con la tabla de la sección 2 o se
   perdió la copia: `invalid_input`.
2. Se ejecutó una variante nueva durante la autopsia (walk-forward, control,
   nulo, estabilidad o cualquier flag/semilla alternativo): `invalid_protocol`.
3. Se editó una regla de decisión, un umbral o la lista de diagnósticos después
   de ver los resultados: `invalid_protocol`.
4. Se reemplazó un `blocked` por un valor inventado o por una corrida nueva:
   `invalid_protocol`.
5. D1 falla: `invalid_control`. D2 falla: `invalid_accounting`.

En esos casos se conserva el archivo con ese estado y se abre un pre-registro
nuevo; no se “arregla” el mismo `autopsy_id`.

## 7. Enmiendas y reproducción

Este pre-registro está cerrado: no admite enmiendas que cambien los cinco
diagnósticos, sus fuentes, sus umbrales o sus decisiones. Cualquier cambio exige
un documento nuevo con otro `autopsy_id`, escrito antes de mirar la nueva
evidencia. No se admite una enmienda posterior para elegir un subconjunto de
ventanas, un nulo más favorable o una variante sin kill.

La reproducción permitida es de **lectura**: verificar hashes, abrir los JSON y
repetir las sumas de D2 sobre los mismos bytes. No se permite:

```text
pares walkforward ...          # ninguna bandera, ninguna semilla
pares stability ...            # ninguna grilla nueva
pares positive-control ...     # no se repite el control
```

Tampoco se permite cambiar `config/`, el universo, los costes, el gate, el kill,
la semilla, el número de repeticiones o la ventana OOS para “ver si mejora”. Esa
corrida sería otra pregunta y otro pre-registro.

## 8. Límites conocidos de esta autopsia

- No es un pre-registro ciego: el resultado base ya se observó y está en los
  artefactos. Congela la lectura, no la recolección.
- El diagnóstico sin kill es exploratorio y tiene pocas repeticiones; D3 no lo
  trata como confirmación.
- `funding.coverage = 0.0` y `funding.actual_events = 0` en la base y en el sin
  kill: **no hay dato de funding realizado** en estos artefactos. D5 no puede
  tratarlo como disponible; el neto usa el modelo conservador y la etiqueta
  `edge_candidate` queda fuera por la condición 5.
- El universo son los 23 símbolos supervivientes del lake, no un universo
  point-in-time completo.
- La autopsia no convierte un `no_edge` en una prueba de que el mercado sea
  eficiente ni de que ninguna estrategia de pares pueda funcionar. Solo dice qué
  concluye esta evidencia con este diseño.
- Este documento no cambia el gate, el universo ni la estrategia; no envía
  órdenes y no activa `live_enabled`.

# Pre-registro — carry spot/perp prospectivo

**ID:** `carry-spot-perp-okx-2026-11-29`
**Estado:** `preregistered`; cerrado para lectura, pendiente de colector y **sin
activar**. No hay cohorte abierta ni observaciones: `docs/evidence/carry-activation.json`
todavía no existe. **Fecha:**
2026-11-29. **Modo:** paper, `live_enabled=false`.
**Relación con el proyecto:** línea separada de la selección de pares. No
comparte capital, kill, ledger ni pre-registro con el walk-forward de pares.
**Evaluación que justifica abrirlo:** [decisión](decisions/basis-carry-2026-11-29.md).

**Naturaleza:** pre-registro **no ciego**. El tramo de 89 días ya fue observado
para decidir si la línea merece abrirse; las reglas se congelan para la cohorte
futura y no se presentan como validación de ese tramo. El umbral de funding se
deriva del hurdle de costes, no de una búsqueda sobre los 89 días.

## Hipótesis

Una regla simple que mantiene long spot / short perp en los contratos con funding
positivo persistente, cobrando el funding realizado y pagando costes taker,
produce PnL neto positivo en una cohorte prospectiva de 180 días. La hipótesis
nula es que el PnL neto es ≤ 0 después de costes y que el resultado se explica
por el régimen de funding de una sola ventana.

No se afirma edge por el ejercicio descriptivo de los 89 días previos: ese tramo
es diagnóstico y queda fuera de la cohorte. No se usa funding sintético.

## Por qué es una línea separada

El carry tiene dos patas spot/perp, exposiciones de basis y funding, y un riesgo
de financiamiento distinto del arbitraje estadístico entre dos perps. Mezclarlo
con la selección de pares cambiaría el universo, el kill y la lectura del
walk-forward. Esta línea se evalúa sola y no promueve nada a producción.

## Datos y cobertura

- Precios OKX spot y perp de 1 h; funding OKX realizado por contrato.
- **Regla de cobertura:** una posición solo se abre si en los últimos 30 días al
  menos 95 % de los pagos esperados del contrato están presentes y el intervalo
  (4 h u 8 h) es conocido. Si falta un pago durante la tenencia, la posición se
  marca `coverage_gap` y se cierra al siguiente open; no se interpola ni se
  sustituye por la tasa conservadora.
- El tramo histórico 2026-08-31 a 2026-11-28 (23 series, 89 días) es
  diagnóstico y **no** se usa como OOS. Gate BTC (179 días) es solo un control
  de que la tasa existe en otra fuente, no un segundo universo.
- La cohorte empieza en el primer lunes 00:00 UTC con el colector corriendo y
  este pre-registro congelado. No se rellenan fechas anteriores.

## Activación verificable

El estado pasa de `preregistered` a `active` solo cuando exista
`docs/evidence/carry-activation.json` con:

- `preregistration_sha256`: SHA-256 de este archivo antes de la primera marca;
- `activated_at`, `commit`, `collector_run_id` y `first_data_ts`;
- `observations_before_activation: 0` y la lista de series/intervalos cubiertos.

No se acepta ninguna marca anterior a `first_data_ts`. Si el colector cambia una
regla, se cierra esta cohorte y se abre un pre-registro nuevo; no se edita este
archivo después de activar.

## Contrato mínimo del colector

El colector debe escribir, como mínimo, un JSONL diario a las 00:00 UTC con:
`ts`, `symbol`, `spot_close`, `perp_close`, `basis_bp`, `funding_expected`,
`funding_actual`, `coverage_ok`, `position_id` y `event`. Las barras faltantes se
marcan; no se interpolan precios ni funding. Un `coverage_ok=false` impide abrir
una posición y obliga a cerrar al siguiente open si ya existe. El colector no
ejecuta órdenes ni usa credenciales.

## Universo

En cada revisión semanal, un símbolo es elegible si:

1. tiene spot y perp en OKX;
2. listado ≥365 días y ADV 30 d del perp ≥25 M USD (la misma regla del proyecto);
3. tiene ≥95 % de los pagos de funding esperados en los últimos 30 días;
4. el intervalo de funding es 4 h u 8 h y está observado, no inferido del
   default de `instruments`.

Se usan como máximo 5 símbolos. No se agregan símbolos muertos ni un universo
point-in-time que no esté en el lake.

## Señal y ejecución

Revisión semanal, lunes 00:00 UTC. Para cada elegible se calcula la mediana de
los últimos 7 días de funding **normalizada a 8 h**:

`r_8h = rate × 8 / intervalo_h`.

Entra long spot / short perp en los 5 símbolos con `mediana_7d(r_8h) > 0,0001`
(1 pb por 8 h, ≈10,95 % anualizado) y mayor mediana. Si hay menos de 5, entra
menos. La entrada es al open de la barra siguiente; nunca al close de la señal.

- Tamaño: 2.000 USD por pata y símbolo; máximo 5 símbolos (10.000 USD spot y
  10.000 USD perp, sobre 20.000 USD de equity). Dollar-neutral por símbolo.
- Salida: revisión semanal; sale si la mediana 7 d cae a ≤0 o al cumplir 30 días
  de tenencia, al open siguiente. Si los 30 días vencen antes de una revisión,
  sale en la primera barra horaria después del vencimiento, al open.
- Stop de basis: se marca al cierre diario de 00:00 UTC; si el basis sube 100 pb
  desde la entrada (el perp se encarece frente al spot), cierra al open de la
  barra siguiente. Si falta la barra de marca, no se inventa el precio: se usa la
  última marca válida y se reporta el hueco. Es un control de riesgo fijo, no un
  parámetro a optimizar.
- Reentrada: tras un stop de basis, el símbolo queda fuera 7 días y no vuelve
  antes de la revisión semanal siguiente. Tras una salida normal, puede volver en
  la siguiente revisión si cumple la señal.
- No hay stop de precio ni tiempo discrecional fuera de esas reglas.

## Costes

- Fees taker: spot 10 pb por lado; perp 5 pb por lado; cuatro fills por
  operación (entrada y salida de dos patas).
- Slippage: modelo lineal `alpha × notional / ADV`, con `alpha = 0,15`, floor
  1 pb por fill y cap 50 pb por fill; estrés ×2. Son los valores de
  `config/costs.yaml` y se congelan en la activación; si cambian, la cohorte se
  cierra y se abre un pre-registro nuevo.
- Funding realizado con convención estándar: el perp corto cobra tasa positiva y
  paga tasa negativa. No se usa borrow (la pata spot es larga) ni se financia el
  capital.

## Métricas y decisión

Se reportan PnL neto, retorno sobre capital bruto, funding capturado, PnL de
basis, costes, MaxDD, cobertura por posición y resultados por mes. `MaxDD` es
mark-to-market diario a las 00:00 UTC sobre 20.000 USD de capital bruto. La
decisión se toma a los 180 días o 6 cohortes mensuales, lo que ocurra después.
Si el drawdown marcado alcanza 5 % en cualquier día, se cierra todo al open
siguiente, no se reabre y la cohorte termina como `closed_maxdd` (fallo).

**Controles obligatorios**, con los mismos costes y timing, pero **forzando la
posición** en los 5 elegibles aunque su funding sea ≤0 (el filtro de señal es el
tratamiento que se quiere medir):

- carry equal-weight de los 5 símbolos elegibles con mayor ADV (sin ranking de
  funding);
- 100 selecciones aleatorias de 5 elegibles, semilla 7, reportando la
  distribución del PnL neto;
- efectivo 0 % como referencia de capital no invertido.

La regla solo puede continuar si su PnL neto supera el percentil 95 de las 100
selecciones aleatorias y no es inferior al carry equal-weight de los 5 mayores
por ADV. Un resultado positivo que no supere esos controles es régimen, no
selección. Los benchmarks se reportan siempre, aunque la regla falle.

**Continuar** solo si se cumplen todas:

1. PnL neto base > 0 y PnL neto con slippage estresado > 0;
2. cobertura de funding ≥95 % de los pagos esperados en las posiciones;
3. MaxDD ≤5 % del capital bruto;
4. al menos 4 de 6 meses con PnL neto positivo;
5. ningún símbolo concentra >50 % del PnL neto.
6. supera el percentil 95 de las 100 selecciones aleatorias y no es inferior al
   carry equal-weight de los 5 mayores por ADV.

Si falla cualquiera, la línea se cierra y se documenta. Si hay <120 días válidos
por falta de cobertura, el estado es `incomplete`, no `continue`. No se alarga
por resultados ni se cambia el umbral, el universo o el stop después de mirar la
cohorte; una variante exige un pre-registro nuevo.

## Trials y archivo

Una especificación base y una de estrés de slippage: **2 trials**. Los controles
aleatorios son benchmarks, no trials de estrategia. No hay barrido de umbrales,
semillas, ventanas ni símbolos. El colector debe guardar `run_id`,
commit, hashes de configuración y datos, cobertura y una entrada en
`docs/evidence/runs.jsonl` cuando exista. Este pre-registro no crea una corrida
ni modifica `runs.jsonl`.

## Límites

- Cohorte de 180 días: es un piloto operativo, no una prueba de significación
  estadística; no se reportará como edge demostrado.
- Un solo venue (OKX) y funding realizado de 4/8 h; Gate BTC es control, no
  universo alternativo.
- El universo se construye con los símbolos presentes en el lake; no hay
  reconstrucción point-in-time de listados y delistados, así que hay sesgo de
  supervivencia en la elegibilidad histórica.
- El carry es sensible a funding negativo, basis y liquidez; el stop de 100 pb
  puede realizarse con slippage en una dislocación.
- No incluye borrow, financing de capital, impacto de tamaño grande ni
  ejecución maker.
- No hay órdenes reales ni credenciales; todo queda en paper.

## Criterio de lectura

Un resultado positivo en 180 días solo habilita seguir observando o pasar a un
pre-registro OOS más largo; no habilita producción. Un resultado negativo cierra
la línea sin buscar la variante ganadora.

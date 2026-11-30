# Pares — Hoja de ruta propuesta

*Actualizado: 2026-11-29 · propuesta; #2 y #3 cerrados, #4 y #5 con dos
corridas: la vigente es [stability-2026-11-29](studies/stability-2026-11-29.md)
con gate de 5 d; la anterior queda como histórica con
[errata](studies/stability-2026-11-28-errata.md). #12 cerrada.*

Estado de partida: Fase 1 cerrada (lake de 3,9 años, gate de calidad PASS), tablero
de lectura en `127.0.0.1:8088`, selección de pares por ventana (Fase 2, primer
paso) y un primer walk-forward OOS con costes, funding y nulo. No hay ledger. El
walk-forward murió en la ventana 0 y la corrida diagnóstica sin kill tampoco
mostró edge; ver [el estudio](studies/walkforward_okx_perp_2023-01-01_41w.md).

**Baseline con la regla del diseño (2026-11-28).** El snapshot de `instruments`
fija el `listTime` del perp: al 2023-01-01 APT tiene 74 d y OP 214 d, así que no
cumplen los 365 d. El filtro completo sobre los 23 declarados —listado ≥365 d,
ADV 30 d del perp ≥25 M USD y spot+perp— deja **13 símbolos**: salen APT, OP,
SUI, SEI, TIA, INJ, ARB y POL por listado, y TRX (18,2 M) y UNI (21,7 M) por ADV;
BCH entra al borde (25,17 M). El embudo sobre esos 13 da **78 pares → 73 con
ρ ≥ 0,50 → 16 con p(EG) ≤ 0,05 → 9 con q ≤ 0,10 → 6 pasan OU → 3 pasan
ADF+KPSS → 1 marcado por β → 2 pares**:

| Par | q(BH) | half-life |
|---|---:|---:|
| SOL–ADA | 0,011 | 4,1 d |
| AVAX–DOT | 0,043 | 3,5 d |

El baseline anterior (15 símbolos, techo 8 d) daba 4: SOL–ADA, AVAX–DOT,
NEAR–UNI y ETH–XRP. Con el universo del diseño y el mismo techo quedan 3:
SOL–ADA, AVAX–DOT y ETH–XRP; NEAR–UNI sale porque UNI no pasa el ADV, no por el
gate estadístico. Con el corte operable de 5 d quedan 2.

El orden es **por valor para responder la pregunta del proyecto**: ¿existe edge
neto de costes, fuera de muestra, que sobreviva a la corrección por múltiples
pruebas? El esfuerzo es para una persona con un agente: **S** ≤ 1 día, **M** 2–5
días, **L** > 1 semana.

| # | Idea | Esfuerzo | Depende de | ¿En el diseño? | ¿Nueva acá? |
|---|---|---|---|---|---|
| 1 | Walk-forward OOS con costes y benchmark | L | 2, 3 | §7.2, §13 | no |
| 2 | Cerrar el gate estadístico | S–M | — | §7.1 | no |
| 3 | Universo por liquidez y listado | M | — | §7.1.1 | no |
| 4 | Calibración del embudo: nulo y potencia | S | 2 | no | **sí** |
| 5 | Estabilidad de selección y sensibilidad | S | 2 | no | **sí** |
| 6 | Riesgo de clúster/factor | M | 1, 3 | §16 (parcial) | parcial |
| 7 | Deflated Sharpe / Reality Check | S–M | 1 | no | **sí** |
| 8 | Funding: cobertura y break-even | S–M | 1 | §4.3 | no |
| 9 | Ranking coste-consciente + 1 m | M–L | 1, 8 | §7.1.8 | no |
| 10 | β dinámico (Kalman/rolling) | M | 1 | no | **sí** |
| 11 | Quiebres estructurales y régimen | M | 1 | §7.3 | parcial |
| 12 | Panel de selección en la interfaz + API | S | — | no | **sí** |
| 13 | Manifiesto de corridas + screening nocturno | S | — | §5.2 (parcial) | parcial |
| 14 | Ledger SQLite + replay + paper trading | L | 1 | §5.2, §13 | no |
| 15 | Exploratorio: baskets, basis-carry, cross-venue | M–L | 1 | §13.1 (Johansen) | pre-registrada (prospectiva) |

---

## 1. Walk-forward OOS con costes y benchmark

**Antes de correr.** Un pre-registro (`docs/preregistration.md` o JSON) con la
hipótesis, los umbrales, el universo, el número de trials y el commit; se commitea
antes de mirar OOS y no se toca después.

**Qué.** Iterar las 41 ventanas del diseño (IS 180 d, OOS 30 d, paso 30 d) desde
2023-01-01. En cada una: correr `screen` solo con IS; congelar β (de cierres diarios) y μ/σ
**del spread horario de la IS**; calcular z = (s_h − μ_IS)/σ_IS sobre el spread
horario; simular entradas y salidas con
cuatro fills por operación, fees taker, slippage, funding y time-stop/stop/breaker.
**El fill va al open de la barra siguiente** (o a un delay de una barra), nunca al
close de la barra que generó la señal; la sensibilidad al delay se reporta.
Métricas completas (PnL bruto/neto, Sharpe, Sortino, MaxDD MTM, Calmar, hit rate,
holding, turnover, neto/costes, half-life IS vs OOS) y cuatro comparaciones:
cartera BTC buy-and-hold; benchmark nulo con timestamps y lados aleatorios;
**selección aleatoria de N pares entre los candidatos de cada ventana**, con el
mismo N que la estrategia y las mismas reglas y costes; y bootstrap por bloques.
Kill criteria con muestra mínima.

**Por qué.** Es la pregunta del proyecto. Sin OOS ni costes, los 2 pares son una
hipótesis in-sample; con 41 ventanas, benchmark nulo y bootstrap se convierten en
un veredicto defendible o descartable. Todo lo demás alimenta o audita este paso.

**Frecuencia del z.** μ y σ se estiman sobre el spread horario de la IS, no sobre
cierres diarios: con μ/σ diarios un spread rápido nunca llega a |z| = 2 en la
escala horaria. La frecuencia de estimación se declara en el reporte.

**Criterio de aceptación.** Reporte con 41 ventanas, columna base y estrés,
percentil del benchmark nulo, IC bootstrap y veredicto; test de no-lookahead que
muta el futuro y no cambia ninguna decisión; misma semilla ⇒ mismo resultado bit a
bit; la barra de entrada es posterior a la señal; el pre-registro está commiteado
antes de la primera corrida.

**Primera corrida (2026-11-28).** La base murió en la ventana 0: 1 de 41
ventanas activas, 24,4 días OOS, **-977,18 USD (-4,89 %)** y 195 trades. Los
nulos quedan en percentil 2 % / 1 % (p 0,980 / 0,990) y BTC pierde 4,15 % en el
mismo tramo. El diagnóstico sin kill recorre 12 ventanas y pierde 47,48 %, también
por debajo del nulo. Veredicto: sin edge OOS; no se promueve ninguna variante. El
pre-registro se incorporó en el mismo commit que el motor, después de la primera
corrida: no cumple el «antes de mirar OOS» del criterio y se declara como límite.

## 2. Cerrar el gate estadístico

**Qué.** Cuatro decisiones, con la evidencia medida y un default propuesto. Se
volcan en `config/strategy.yaml`, no en constantes.

| Decisión | Opciones | Evidencia | Default propuesto |
|---|---|---|---|
| Hurst | Estimador corregido (Anis–Lloyd, DFA), o retirarlo | El R/S a n=180 da H≈0,62 en ruido blanco y ≈0,98 en AR(0,95); H<0,5 rechaza hasta ruido blanco y contradice HL ≤ 30 d | Retirarlo hasta tener un estimador corregido; declararlo en el reporte |
| ADF/KPSS | Aceptar el techo, alargar la IS, o aflojar KPSS | Pase ADF/KPSS-only 92,2 % con HL 1 d, 72,1 % con 5 d, 46,8 % con 8 d, 6,4 % con 30 d | Techo absoluto 8 d; corte operable 5 d (≥70 % de potencia ADF/KPSS-only), documentado; revisar alargar la IS en el walk-forward |
| Dirección | Exigir bidireccional, elegir por menor p, o reportar | Sobre los candidatos: ETH–XRP 0,233 falla al 10 %; SOL–ADA 0,099 y NEAR–UNI 0,089 al borde; AVAX–DOT 0,004 | Reportar `reverse_eg_p` y marcar los direction-dependent; no exigir bidireccionalidad todavía |
| β | Excluir, o operar con tamaño reducido | Con el techo de 8 d llegan vivos SOL–LTC (70 %) y SOL–LINK (31 %); con el corte de 5 d SOL–LTC sale por HL y SOL–LINK por β | Excluir del shortlist y revisar la variante reducida solo en OOS |

**Cerrada 2026-11-28.** Las cuatro decisiones están en
[`docs/decisions/gate-2026-11-28.md`](decisions/gate-2026-11-28.md) y en
`config/strategy.yaml`: Hurst `off`; HL operable 5 d (techo absoluto ADF/KPSS
8 d); EG A→B con `reverse_eg_p` reportado y `direction_dependent` marcado, sin
exigir bidireccionalidad; β divergente excluida. Corrida de referencia: 13
símbolos (universo del diseño), 2023-01-01 + 180 d, **2 pares** (SOL–ADA,
AVAX–DOT); NEAR–UNI queda fuera por el ADV de UNI y ETH–XRP por HL 7,9 d. El set
es para esa ventana: en la corrida de estabilidad 2026-11-29 con el gate de 5 d
y el universo por ventana, SOL–ADA aparece 1/41 y AVAX–DOT 1/41; ninguno alcanza
el 30 %, así que no se congela como cartera estable.

**Por qué.** El walk-forward hereda estas reglas y produciría una respuesta
precisa a la pregunta equivocada. Es barato y cambia qué pares puede ver el OOS.

**Criterio de aceptación.** Una nota de decisión con la medición de cada
trade-off y los valores en `config/strategy.yaml`; ningún umbral escondido.

## 3. Universo por liquidez y listado

**Cerrada 2026-11-28.** `pares instruments` guarda un snapshot versionado de
`instruments` de OKX (spot y perp: `listTime`, `tickSz`, `lotSz`, `ctVal`,
intervalo de funding) con `valid_from`/`valid_to`; `pares screen` aplica por
ventana listado ≥365 d, ADV 30 d del perp ≥25 M USD y spot+perp, y escribe el
universo y el motivo de cada símbolo en el JSON del reporte.

**Cómo se mide el ADV.** Sobre los primeros 30 días de la IS, con días UTC
completos (≥20 velas horarias) y dividiendo por 30: el lake arranca con la
primera ventana, así que no hay 30 días previos. Es in-sample, igual que el
resto del screening; el universo se congela con los pares antes del OOS.

**Sensibilidad honesta.** El corte de 25 M depende del mes elegido. Con los
primeros 30 d de la IS entran 13 símbolos y el set de 5 d tiene 2 pares; con el
promedio de los 180 d entran 11 (salen ATOM y NEAR) y el set sigue en 2; con los
últimos 30 d de la IS entran 8 (salen AVAX, LINK, DOT, ATOM y NEAR) y el set cae
a 1 (SOL–ADA; 2 con el techo de 8 d). El set de 2 es estable entre el primer
tramo y el promedio, no ante el último mes. BCH entra con 25,17 M (0,7 % de
margen): es el símbolo más frágil al umbral, pero no aporta ningún par al set.

**Límite.** El snapshot es de hoy: `listTime` es inmutable, pero tick/lot/ctVal y
la presencia de instrumentos son de hoy. Los símbolos muertos (LUNA, FTT) no
están en el lake ni en el snapshot; el universo es el de los 23 supervivientes.
OKX no publica el intervalo de funding en `instruments`: el snapshot guarda el
default de 8 h y ese campo no se usa para el filtro; hay que inferirlo del
historial cuando se use para costes.

**Criterio de aceptación.** La ventana reporta qué símbolos entran y por qué; un
símbolo cuyo primer bar es el inicio del lake se decide por `listTime`; el
universo queda snapshoteado. **Cumplido:** el reporte trae
`universe.decisions` con `listed_days`, `adv_usd` y `reason`, y el snapshot con
`valid_from`/`valid_to`.

## 4. Calibración del embudo: nulo y potencia

**Qué.** Dos experimentos baratos:

- **Nulo completo:** generar paneles sintéticos de 15–17 símbolos con un **factor
  de mercado común** más caminatas idiosincráticas (correlación alta, sin
  cointegración), o remuestrear un modelo de factores ajustado a los retornos
  reales; pasar cada panel por el embudo entero —correlación, EG, OU, ADF/KPSS, β
  y BH— y contar cuántos pares pasan. Caminatas independientes no sirven: ρ≈0 y el
  pre-filtro elimina todo, el nulo sería vacuo. Repetir 200+ veces.
- **Potencia:** con 41 ventanas y el número esperado de operaciones, simular la
  distribución del Sharpe bajo una gama de edges y calcular el efecto mínimo
  detectable al 80 % de potencia; reportar el ancho del IC.

**Por qué.** El primero responde «¿el gate inventa pares?»: si sobre caminatas
aleatorias pasa más de lo que el q nominal permite, el embudo tiene un agujero y
los 2 pares no valen nada. El segundo responde «¿la muestra alcanza?»: si el IC del
Sharpe es ±0,8, un edge de 0,5 no se puede distinguir de cero y conviene saberlo
antes de construir el motor.

**Criterio de aceptación.** Reporte con la tasa de falsos pases del embudo y la
curva de potencia; si el efecto mínimo detectable supera el edge esperado, se dice
y se ajusta el diseño (más ventanas, más pares o nada).

**Primera corrida (2026-11-28).** 100 paneles con factor común: 31/100 con al
menos un par, 88 pases, 6/100 con 4 o más y todos q ≤ 0,06. El placebo de
caminatas independientes da 0 pares con ρ. La potencia de detección cae de 83 %
(HL 1–2 d) a 27 % (4 d) y 13 % (8 d).

## 5. Estabilidad de selección y sensibilidad

**Qué.** Correr el screening en las 41 ventanas IS y medir: cuántas ventanas
aparece cada par (persistencia), Jaccard entre ventanas adyacentes, dispersión de
β y half-life, y una grilla chica sobre `min_corr` (0,4/0,5/0,6), `q`
(0,05/0,10/0,20) y HL máximo (10/30/60 d). Reportar qué pares sobreviven a todo.

**Por qué.** Dos pares en una ventana pueden ser un artefacto de esa ventana.
Si las ventanas vecinas no comparten nada, el sistema es un generador de pares
aleatorio y el walk-forward va a medir ruido con precisión. Es barato (41 × 13 s
≈ 9 min) y da la señal más temprana sobre si vale la pena construir el motor.

**Criterio de aceptación.** Tabla de persistencia y mapa de sensibilidad; una
regla explícita de «par estable» (p. ej., aparece en ≥ 30 % de las ventanas).

**Primera corrida (2026-11-28, histórica pre-universo).** 41 ventanas, 15
símbolos fijos y HL ≤ 30 d: 34 pares distintos, ninguno en ≥ 30 % de las
ventanas (máximo 3/41). Se conserva en
[`stability-2026-11-28-errata.md`](studies/stability-2026-11-28-errata.md) solo como
comparación; no es la persistencia del set actual.

**Segunda corrida (2026-11-29, gate de 5 d y universo por ventana).** 41
ventanas, 23 símbolos declarados y filtro de listado/ADV al inicio de cada IS
(unión efectiva 21; primera ventana 13). Resultado: 54 pares distintos,
**ninguno en ≥30 %** (máximo DOT–ARB 4/41, 10 %; 4/18 = 22 % de las ventanas en
que se testeó), 29/41 ventanas vacías y máximo 19 pares en una ventana. De 202
pares testeados, 148 nunca pasaron; 8 combinaciones de la unión no llegaron a
test. SOL–ADA 1/41, AVAX–DOT 1/41, NEAR–UNI 0/41 y ETH–XRP 0/41. Jaccard entre
vecinas no vacías 0,24; el nulo produjo al menos un pase en 29/100 paneles (93
pases). La persistencia sigue siendo negativa. El detalle está en
[`stability-2026-11-29.md`](studies/stability-2026-11-29.md).

## 6. Riesgo de clúster/factor y construcción de cartera

**Qué.** Clusterizar por correlación de retornos en la selección; limitar pares
por clúster y por pata (máx. 1–2); medir la varianza explicada por PC1; comparar
dollar-neutral contra beta-neutral; reportar el número efectivo de apuestas
independientes.

**Por qué.** 73 de 78 pares pasan el pre-filtro y PC1 explica 70,8 % en esa
ventana (matriz de correlación de los 13 símbolos, 179 retornos diarios): dos
pares pueden ser dos apuestas al mismo factor. Sin este límite, el MaxDD y el
kill #3 se subestiman, y el «dollar-neutral» deja de serlo en una crisis.

**Criterio de aceptación.** En las 41 ventanas la cartera nunca supera el límite
por clúster; el reporte muestra apuestas efectivas, no solo número de pares.

## 7. Deflated Sharpe / Reality Check

**Qué.** Contar los trials implícitos (pares × ventanas × umbrales) y reportar el
Deflated Sharpe Ratio o un Reality Check/SPA de Hansen contra la nula de «sin
skill», al lado del Sharpe anualizado.

**Por qué.** BH controla los pares dentro de una ventana, no la búsqueda
completa. Con 41 ventanas, ~100 pares y una grilla de umbrales, el Sharpe ganador
está sesgado hacia arriba; el deflated Sharpe pone un número a ese sesgo. Es la
diferencia entre un reporte creíble y uno que se cae en la primera revisión.

**Criterio de aceptación.** El reporte declara el número de trials del
pre-registro de #1 y el p-valor deflactado; una estrategia que solo pasa sin
deflactar se rechaza.

## 8. Funding: cobertura y break-even

**Qué.** Implementar las tres capas del diseño y reportar PnL con cada una;
calcular la tasa de funding a la que el edge se anula; medir cuánto cambia el
resultado entre modelo conservador y realizado en las ventanas donde hay dato.

**La cobertura real, medida en el lake:** OKX tiene funding del 2026-08-31 al
2026-11-28 (89 días, 23 series); Gate solo BTC, del 2026-06-02 al 2026-11-28 (179
días). **No hay funding OKX antes del 2026-08-31** (tampoco en enero–agosto de
2026); Gate sí tiene BTC desde junio. De las 41 ventanas OOS, **2 lo tienen
completo, 1 parcial y 38 no tienen nada**; ninguna tiene la IS completa cubierta
(2 la tienen parcial en su tramo final, 39 ninguna). El modelo
conservador aditivo es la única opción para casi todo el backtest; la columna
realizada existe solo en el tramo final y el proxy de Gate solo para BTC.

**Por qué.** El funding puede cambiar el signo del resultado. No es un contraste
opcional: es la única forma de costear las patas perp durante casi todo el
backtest, y hay que decir en el reporte qué parte del PnL usa supuesto y qué parte
usa dato.

**Criterio de aceptación.** Dos columnas con la cobertura declarada y una tabla de
break-even; si la conservadora mata el edge, se dice.

## 9. Ranking coste-consciente + calibración de slippage con 1 m

**Qué.** Implementar el ranking del §7.1.8: edge neto esperado = amplitud
esperada del ciclo (σ_spread × (z_entrada − z_salida)) × tamaño − fees − slippage
− funding; ordenar por eso, no por q. Bajar 90 días de velas 1 m para los símbolos
del shortlist y calibrar slippage, time-stop y stop intrabar contra el modelo.

**Por qué.** Un par con half-life 4 d tiene que cubrir ~6,5 USD de ida y vuelta
por 2.000 USD por pata; el q-valor no dice si el ciclo alcanza. El 1 m también
responde si el stop se ejecuta donde el backtest cree.

**Volumen de descarga.** 90 días × 1.440 velas/día ÷ 300 por request ≈ 432
requests por símbolo; ~4.300 para 10 símbolos en perp y ~8.600 sumando spot. El
universo completo de 48 series son ~20.700; se puede correr de noche.

**Criterio de aceptación.** El orden por edge neto difiere del orden por q y el
reporte muestra el desglose; error del modelo de slippage medido contra 1 m.

## 10. β dinámico (Kalman/rolling) vs β estático

**Qué.** Estimar β con un filtro de Kalman o una regresión rodante de 60/90 d;
usarla para el spread y el z; comparar OOS contra β estática de 180 d con el mismo
selection, costes y benchmark.

**Por qué.** La β fija es la fragilidad principal de un par: el chequeo TLS
detecta divergencias grandes, no la deriva lenta. Un β que se mueve puede reducir
stops y half-life OOS. Riesgo: más parámetros, más sobreajuste; solo se acepta si
mejora OOS después de costes y del benchmark nulo.

**Criterio de aceptación.** Comparación OOS pre-registrada (Sharpe, MaxDD, hit,
half-life) sin tunear sobre OOS; si no mejora, se descarta y se documenta.

## 11. Quiebres estructurales y régimen

**Qué.** CUSUM/Chow sobre el spread, correlación y half-life rodantes (el breaker
que especifica el diseño) y una etiqueta de régimen (tendencia/volatilidad de
BTC); medir cuántos quiebres hubo en las 41 ventanas y con cuánta anticipación los
detecta el breaker; calibrar umbrales.

**Por qué.** Las peores pérdidas de pairs no vienen del ruido del z, vienen de un
quiebre estructural. El breaker del diseño es reactivo (ventana de 60 d); medir su
lead time y sus falsos positivos es lo que lo convierte en una regla útil.

**Criterio de aceptación.** Tabla de quiebres y detecciones con lead time y
falsos positivos; umbrales en config.

## 12. Panel de selección en la interfaz + `/api/screen`

**Cerrada 2026-11-28.** `GET /api/screen` lee el JSON guardado en
`data/reports/`: sin parámetro devuelve la última corrida y la lista de ventanas;
con `?window=<id>` devuelve esa. El tablero agrega el panel «Selección de pares»
con el embudo, β, β_TLS, q, half-life, ADF/KPSS y flags, más el selector de
reportes guardados (ventana y mercado). Un reporte viejo sin bloque `universe`
se muestra como «no registrado», y si sus flags β/dir por par no fueron
guardados lo dice; si no hay ningún JSON, el panel dice que no hay corrida. No
recalcula nada.

**Qué.** Leer el JSON de screening, exponer `/api/screen` (última ventana por
defecto, y por ventana con `?window=`) y agregar un panel «Selección» al tablero:
embudo de conteos, tabla de pares con β, β_TLS, q, half-life, ADF/KPSS, flags y
selector de reportes guardados (ventana y mercado); estado vacío si no hay reporte.

**Por qué.** Hoy la investigación vive en la terminal y en un JSON; el tablero
muestra precios, funding, base y red, pero no la selección. Llevarlo a la interfaz
permite revisar y discutir los pares sin abrir una shell, y es el paso natural de
«todo hasta la interfaz». No agrega estadística nueva.

**Criterio de aceptación.** El panel muestra la última ventana y coincide con el
JSON; sin reporte, dice que no hay corrida en vez de inventar datos. **Cumplido:**
la API tiene tests de última ventana, selector, reporte viejo sin `universe`,
JSON corrupto y estado vacío; el panel muestra 73 pares en la ventana de
referencia (2 en shortlist) y 122 en el reporte spot previo.

## 13. Manifiesto de corridas + screening nocturno

**Qué.** Cada corrida (screen y backtest) escribe un manifiesto: `run_id`, commit
de git, hash de config, hash de datos, parámetros, universo y timestamp; extender
el timer nocturno para correr `screen` sobre la ventana más reciente y archivar;
un índice de reportes.

**Por qué.** Reproducibilidad y archivo rodante. El reporte de calidad, el screen,
la estabilidad y el walk-forward ya escriben `meta.evidence.run_id`, hashes y una
entrada en `docs/evidence/runs.jsonl`; falta el índice de reportes y el timer
nocturno. Sin ese archivo rodante, comparar dos corridas sigue siendo más manual
de lo necesario.

**Criterio de aceptación.** Dos corridas con los mismos insumos producen el mismo
hash de config y de datos y el mismo resultado (el `run_id` es distinto por
definición); el archivo muestra la historia y la config de cada corrida.

## 14. Ledger SQLite + replay + paper trading

**Qué.** Tablas append-only (`runs`, `pair_windows`, `signals`, `orders`,
`fills`, `cost_entries`, `position_state`, `equity_snapshots`, `kill_events`),
replay desde `fills` y el invariante contable; luego el loop de paper trading de
Fase 3 usando el mismo código de selección/backtest.

**Por qué.** Es el puente de investigación a paper y la auditoría de cada decisión.
Solo tiene sentido después de que el OOS muestre algo; antes es infraestructura
sin pregunta.

**Criterio de aceptación.** `Σ(PnL de fills) − Σ(costes) == Δ equity` al
micro-USD; el replay reproduce la curva del motor.

## 15. Exploratorio: Johansen/baskets, basis-carry, cross-venue

**Qué.** (a) Johansen sobre cestas de 2–3 patas en vez de EG par a par; (b) basis
spot–perp y carry de funding con el lake actual; (c) Gate como segunda fuente para
más símbolos, para validar precios/funding y explorar dislocaciones.

**Por qué.** EG par a par es frágil; una cesta puede ser más robusta y capturar el
factor común que hoy domina la correlación. El basis/carry es otra línea de edge
con datos que ya están en el lake. Cross-venue mejora la calidad de datos y abre
una pregunta distinta. Alto riesgo de que no haya edge; por eso va al final.

**Criterio de aceptación.** Una nota descriptiva con cobertura y límites, más un
pre-registro prospectivo; no exige IS/OOS histórico porque no hay funding
suficiente, y no es una feature de producción.

**Decisión 2026-11-29.** La regla incondicional de basis no cubre los costes y
la cobertura de funding es corta, así que no hay backtest histórico defendible.
Queda **solo** la línea de carry, prospectiva, paper, pre-registrada y no
activa, separada del walk-forward de pares, con
[pre-registro propio](preregistration-basis-carry.md); el carry reciente no
muestra edge neto. Ver [la evaluación](decisions/basis-carry-2026-11-29.md).
Las colas diarias y las dislocaciones horarias con salida fija no dieron una
regla robusta que pague los costes; una salida por banda deja mediana agregada
positiva en el holdout, pero el contraste pareado no muestra mejora típica, se
apoya en muy pocos eventos del lado alto (la fija 50/8 tiene los mismos con
mejor mediana) y no es confirmatoria.
La revisión de ejecución no confirma el floor de 4 pb: la pata spot es más
fina, el tick supera el floor en parte de los eventos y el modelo con ADV por
pata empeora con el tamaño; con el proxy trailing, la mayoría no habría pasado
el filtro de ADV (detalle en el estudio). **No se pre-registra: la línea
se cierra como hipótesis operable y queda como evidencia negativa; 75/8 queda
como referencia de reapertura condicionada a datos de ejecución**:
[estudio](studies/basis-tails-2026-11-29.md). El experimento forward que define
esos datos y la condición de reapertura está en el
[pre-registro](preregistration-forward-execution.md).

---

## Orden de ejecución sugerido

El orden por valor no es el orden de trabajo. Para llegar al veredicto con el
menor riesgo de construir sobre arena:

1. **#13** (manifiesto, horas), **#4** (calibración) y **#5** (estabilidad): #4 y
   #5 ya están corridos y el resultado es que la selección no es estable; antes
   de #1 hay que decidir si se agrega un filtro de persistencia o se alarga la
   IS. La interfaz **#12** ya está cerrada y no depende del veredicto.
2. **#2** (decisiones del gate) y **#3** (universo): cerrados. El baseline pasó
   de 4 a 3 con el techo de 8 d y a 2 con el corte operable de 5 d; el
   walk-forward hereda la regla de universo por ventana (13 en la ventana de
   referencia; 15 en 2024-01-01), no un universo fijo.
3. **#1** (walk-forward con costes), con **#8** (funding) adentro y **#6**
   (clúster) antes de creer el MaxDD; **#7** (deflated Sharpe) al cerrar.
4. **#9** (coste/1 m), **#10** (β dinámico), **#11** (quiebres): mejoras con OOS.
5. **#14** (ledger/paper) y **#15** (exploratorio): después del veredicto.

## Lo que no haría todavía

Paper trading en vivo, ML, alta frecuencia, arbitraje cross-venue como estrategia,
más indicadores, más símbolos porque sí, y optimizar umbrales sobre OOS. Todas
comparten el mismo problema: agregan superficie antes de tener un veredicto OOS
del núcleo.

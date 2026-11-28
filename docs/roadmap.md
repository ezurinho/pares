# Pares — Hoja de ruta propuesta

*As of 2026-11-28 · propuesta, nada de esto está implementado*

Estado de partida: Fase 1 cerrada (lake de 3,9 años, gate de calidad PASS), tablero
de lectura en `127.0.0.1:8088` y primer paso de la Fase 2 (selección por ventana).
La ventana 2023-01-01 + 180 d deja 17 símbolos, 136 pares, 122 con correlación
≥ 0,50, 30 con p(EG) ≤ 0,05, 14 con q(BH) ≤ 0,10, 8 tras ADF+KPSS y **6 tras el
chequeo de β**. No hay walk-forward, ni motor de costes, ni ledger.

Este documento ordena las ideas de seguimiento **por valor para responder la
pregunta del proyecto**: ¿existe edge neto de costes, fuera de muestra, que
sobreviva a la corrección por múltiples pruebas? El esfuerzo es para una persona
con un agente: **S** ≤ 1 día, **M** 2–5 días, **L** > 1 semana.

| # | Idea | Por qué (resumen) | Esfuerzo | ¿Nueva? |
|---|---|---|---|---|
| 1 | Walk-forward OOS con costes, kill criteria y benchmark nulo | Es la única forma de convertir 6 pares IS en evidencia | L | no |
| 2 | Cerrar el gate estadístico (Hurst, sesgo ADF/KPSS, dirección, β) | El set de 6 es condicional a un gate incoherente | S–M | no |
| 3 | Universo por liquidez y listado (instruments + ADV por ventana) | Hoy entra cualquier símbolo con 180 cierres | M | no (diseño) |
| 4 | Estabilidad de selección y sensibilidad de umbrales | 6 pares de una ventana pueden ser ruido | S | **sí** |
| 5 | Riesgo de clúster/factor y construcción de cartera | 6 pares pueden ser 2 apuestas al mismo factor | M | parcial |
| 6 | Deflated Sharpe / Reality Check / SPA | BH controla pares, no la búsqueda completa | S–M | **sí** |
| 7 | Ranking coste-consciente + calibración de slippage con 1 m | Hoy se ordena por q, no por edge neto | M–L | **sí** |
| 8 | Funding: doble columna y punto de equilibrio | Solo hay ~6 meses de funding real para 3,9 años | S–M | no (diseño) |
| 9 | β dinámico (Kalman/rolling) vs β estático | β fija 180 d es la fragilidad principal | M | **sí** |
| 10 | Quiebres estructurales y régimen | El breaker actual es reactivo (60 d) | M | **sí** |
| 11 | Panel de selección en la interfaz + `/api/screen` | La investigación vive solo en la terminal | S–M | **sí** |
| 12 | Manifiesto de corridas + screening nocturno | Reproducibilidad y archivo rodante | S | **sí** |
| 13 | Ledger SQLite + replay + paper trading | Puente a Fase 3, solo tras un veredicto OOS | L | no (diseño) |
| 14 | Exploratorio: Johansen/baskets, basis-carry, cross-venue | Líneas nuevas con los datos que ya existen | M–L | **sí** |

---

## 1. Walk-forward OOS con costes, kill criteria y benchmark nulo

**Qué.** Iterar las 41 ventanas del diseño (IS 180 d, OOS 30 d, paso 30 d) desde
2023-01-01. En cada una: correr `screen` solo con IS; congelar β, μ y σ; simular
entradas/salidas al cierre horario con z = (s_h − μ_IS)/σ_IS; 4 fills por
operación; fees taker; slippage del modelo; funding conservador y realizado;
stop z, time-stop y breaker; métricas completas (PnL bruto/neto, Sharpe, Sortino,
MaxDD MTM, Calmar, hit rate, holding, turnover, neto/costes, half-life IS vs OOS);
benchmark nulo con timestamps y lados aleatorios, mismos costes; bootstrap por
bloques; los tres kill criteria con muestra mínima.

**Por qué.** Es la pregunta del proyecto. Sin OOS ni costes, «6 pares» es una
hipótesis in-sample; con 41 ventanas y un benchmark nulo se convierte en un
veredicto que se puede defender o descartar. Todo lo demás de esta lista alimenta
o audita este paso.

**Depende de.** #2 (qué gate se congela) y #3 (qué símbolos existen). El motor
puede empezar con las reglas actuales y re-correrse cuando cambien.

**Criterio de aceptación.** Un reporte con las 41 ventanas, columna base y estrés,
percentil del benchmark nulo, IC bootstrap y veredicto de kill criteria; test de
no-lookahead que muta el futuro y no cambia ninguna decisión; misma semilla ⇒
mismo resultado bit a bit.

## 2. Cerrar el gate estadístico antes de congelar el universo

**Qué.** Cuatro decisiones, con números y volcadas en config, no en constantes:

- **Hurst:** elegir un estimador corregido (Anis–Lloyd, DFA) o retirar el gate y
  documentar por qué. El R/S actual a n=180 da H≈0,62 en ruido blanco y ≈0,98 en
  AR(0,95); un corte H<0,5 rechaza hasta ruido blanco y contradice HL ≤ 30 d.
- **ADF+KPSS:** el pase conjunto es 91 % con HL 1 d, 71 % con 5 d, 50 % con 8 d y
  9 % con 30 d (Monte Carlo, 400 réplicas). Decidir: aceptar el techo efectivo
  (~8 d), alargar la IS de selección, o aflojar KPSS con un α distinto.
- **Dirección:** hoy EG se corre A→B por orden del universo; 2 de los 6 no
  rechazan la dirección inversa (SOL–APT 0,149; ETH–XRP 0,233). Decidir si se
  exige bidireccionalidad, se elige la dirección con menor p, o se reporta y se
  sigue.
- **β:** hoy los marcados (>20 % TLS vs OLS) no se operan. Confirmar si es
  exclusión o tamaño reducido.

**Por qué.** El walk-forward hereda estas reglas y produciría una respuesta
precisa a la pregunta equivocada. Es barato y cambia qué pares puede ver el OOS.

**Criterio de aceptación.** Una nota de decisión con la medición de cada
trade-off y los valores en `config/strategy.yaml`; ningún umbral escondido en el
código.

## 3. Universo por liquidez y listado (instruments + ADV por ventana)

**Qué.** Guardar snapshots de `instruments` de OKX y Gate (`listTime`, `tickSz`,
`lotSz`, `ctVal`, intervalo de funding) con `valid_from`/`valid_to`; calcular
ADV 30 d en el perpetuo desde el lake por ventana; aplicar ADV ≥ 25 M USD,
listado ≥ 365 d y spot+perp disponibles; guardar el universo usado por ventana.

**Por qué.** Hoy la entrada se decide por disponibilidad de datos: un token
listado hace cuatro meses con 180 cierres entra igual. `Instrument.listed_ts` ya
existe y OKX devuelve `listTime`, pero nada lo persiste; el ADV solo se calcula
para el grafo del tablero (spot, ventana actual), no para el screening. Además
da tick sizes y valor de contrato, que hacen falta para costes y ejecución.

**Ejemplo concreto.** OP se listó en OKX a mediados de 2022: al 2023-01-01 no
cumple 12 meses, así que DOT–OP no debería existir en esa ventana aunque tenga
180 cierres en el lake.

**Depende de.** Nada. Es prerequisito de #1.

**Criterio de aceptación.** La ventana reporta qué símbolos entran y por qué; un
símbolo cuyo primer bar es el inicio del lake se decide por `listTime`, no por el
primer bar; el universo queda snapshoteado en el reporte.

## 4. Estabilidad de selección y sensibilidad de umbrales

**Qué.** Correr el screening en las 41 ventanas IS y medir: cuántas ventanas
aparece cada par (persistencia), Jaccard entre ventanas adyacentes, dispersión de
β y half-life, y una grilla chica sobre `min_corr` (0,4/0,5/0,6), `q`
(0,05/0,10/0,20) y HL máximo (10/30/60 d). Reportar qué pares sobreviven a todo.

**Por qué.** Seis pares en una ventana pueden ser un artefacto de esa ventana. Si
las ventanas vecinas no comparten nada, el sistema es un generador de pares
aleatorio y el walk-forward va a medir ruido con precisión. Es barato (41 × 13 s
≈ 9 min) y da la señal más temprana sobre si vale la pena construir el motor.

**Criterio de aceptación.** Tabla de persistencia y mapa de sensibilidad; una
regla explícita de «par estable» (p. ej., aparece en ≥ 30 % de las ventanas).

## 5. Riesgo de clúster/factor y construcción de cartera

**Qué.** Clusterizar por correlación de retornos en la selección; limitar pares
por clúster y por pata (máx. 1–2); medir la varianza explicada por PC1; comparar
dollar-neutral contra beta-neutral; reportar el número efectivo de apuestas
independientes.

**Por qué.** 122 de 136 pares pasan el pre-filtro y PC1 explica ~68 %: seis pares
pueden ser dos apuestas al mismo factor. Sin este límite, el MaxDD y el kill #3
se subestiman, y el «dollar-neutral» deja de serlo en una crisis.

**Criterio de aceptación.** En las 41 ventanas la cartera nunca supera el límite
por clúster; el reporte muestra apuestas efectivas, no solo número de pares.

## 6. Deflated Sharpe / Reality Check / SPA

**Qué.** Contar los trials implícitos (pares × ventanas × umbrales) y reportar el
Deflated Sharpe Ratio o un Reality Check/SPA de Hansen contra la nula de «sin
skill», al lado del Sharpe anualizado.

**Por qué.** BH controla los pares dentro de una ventana, no la búsqueda
completa. Con 41 ventanas, 122 pares y una grilla de umbrales, el Sharpe ganador
está sesgado hacia arriba; el deflated Sharpe pone un número a ese sesgo. Es la
diferencia entre un reporte creíble y uno que se cae en la primera revisión.

**Depende de.** #1 (necesita la serie de retornos).

**Criterio de aceptación.** El reporte declara el número de trials y el p-valor
deflactado; una estrategia que solo pasa sin deflactar se rechaza.

## 7. Ranking coste-consciente + calibración de slippage con 1 m

**Qué.** Implementar el ranking del §7.1.8: edge neto esperado = amplitud
esperada del ciclo (σ_spread × (z_entrada − z_salida)) × tamaño − fees −
slippage − funding; ordenar por eso, no por q. Bajar 90 días de velas 1 m para
los símbolos del shortlist y calibrar slippage, time-stop y stop intrabar contra
el modelo.

**Por qué.** Un par con half-life 4 d tiene que cubrir ~6,5 USD de ida y vuelta
por 2.000 USD por pata; el q-valor no dice si el ciclo alcanza. El 1 m también
responde si el stop se ejecuta donde el backtest cree. Es la diferencia entre
seleccionar pares estadísticamente lindos y pares operables.

**Esfuerzo.** La descarga de 1 m son ~20.700 requests (horas), se puede correr de
noche.

**Criterio de aceptación.** El orden por edge neto difiere del orden por q y el
reporte muestra el desglose; error del modelo de slippage medido contra 1 m.

## 8. Funding: doble columna y punto de equilibrio

**Qué.** Implementar las tres capas del diseño (realizado OKX, proxy Gate,
conservador aditivo) y reportar PnL con cada una; calcular la tasa de funding a
la que el edge se anula.

**Por qué.** Solo hay ~6 meses de funding real (89 d OKX + 179 d Gate) para 3,9
años; el resto es un supuesto. El funding puede cambiar el signo del resultado y
el diseño ya exige las dos columnas, pero no hay código que las calcule.

**Criterio de aceptación.** Dos columnas en el reporte y una tabla de
break-even; si la conservadora mata el edge, se dice.

## 9. β dinámico (Kalman/rolling) vs β estático

**Qué.** Estimar β con un filtro de Kalman o una regresión rodante de 60/90 d;
usarla para el spread y el z; comparar OOS contra β estática de 180 d con el
mismo selection, costes y benchmark.

**Por qué.** La β fija es la fragilidad principal de un par: el chequeo TLS
detecta divergencias grandes, no la deriva lenta. Un β que se mueve puede reducir
stops y half-life OOS. Riesgo: más parámetros, más sobreajuste; solo se acepta si
mejora OOS después de costes y del benchmark nulo.

**Criterio de aceptación.** Comparación OOS pre-registrada (Sharpe, MaxDD, hit,
half-life) sin tunear sobre OOS; si no mejora, se descarta y se documenta.

## 10. Quiebres estructurales y régimen

**Qué.** CUSUM/Chow sobre el spread, correlación y half-life rodantes (el breaker
del diseño) y una etiqueta de régimen (tendencia/volatilidad de BTC); medir
cuántos quiebres hubo en las 41 ventanas y con cuánta anticipación los detecta el
breaker; calibrar umbrales.

**Por qué.** Las peores pérdidas de pairs no vienen del ruido del z, vienen de un
quiebre estructural. El breaker actual es reactivo (ventana de 60 d); medir su
lead time y sus falsos positivos es lo que lo convierte en una regla útil.

**Criterio de aceptación.** Tabla de quiebres y detecciones con lead time y
falsos positivos; umbrales en config.

## 11. Panel de selección en la interfaz + `/api/screen`

**Qué.** Leer el JSON de screening, exponer `/api/screen/latest` (y por ventana)
y agregar un panel «Selección» al tablero: embudo de conteos, tabla de pares con
β, β_TLS, q, half-life, ADF/KPSS, flags y selector de ventana; estado vacío si no
hay reporte.

**Por qué.** Hoy la investigación vive en la terminal y en un JSON; el tablero
muestra precios, funding, base y red, pero no la selección. Llevarlo a la
interfaz permite revisar y discutir los pares sin abrir una shell, y es el paso
natural de «todo hasta la interfaz».

**Criterio de aceptación.** El panel muestra la última ventana y coincide con el
JSON; sin reporte, dice que no hay corrida en vez de inventar datos.

## 12. Manifiesto de corridas + screening nocturno

**Qué.** Cada corrida (screen y backtest) escribe un manifiesto: `run_id`, commit
de git, hash de config, hash de datos, parámetros, universo y timestamp; extender
el timer nocturno para correr `screen` sobre la ventana más reciente y archivar;
un índice de reportes.

**Por qué.** Reproducibilidad y archivo rodante. El reporte de calidad ya tiene
`run_id`; el de screening no. Sin esto, comparar dos corridas es adivinar qué
cambió, y la persistencia de #4 no se puede auditar.

**Criterio de aceptación.** Dos corridas con los mismos insumos producen el mismo
`run_id`/hash; el archivo muestra la historia y qué config usó cada una.

## 13. Ledger SQLite + replay + paper trading

**Qué.** Tablas append-only (`runs`, `pair_windows`, `signals`, `orders`,
`fills`, `cost_entries`, `position_state`, `equity_snapshots`, `kill_events`),
replay desde `fills` y el invariante contable; luego el loop de paper trading de
Fase 3 usando el mismo código de selección/backtest.

**Por qué.** Es el puente de investigación a paper y la auditoría de cada
decisión. Solo tiene sentido después de que el OOS muestre algo; antes es
infraestructura sin pregunta.

**Criterio de aceptación.** `Σ(PnL de fills) − Σ(costes) == Δ equity` al
micro-USD; el replay reproduce la curva del motor.

## 14. Exploratorio: Johansen/baskets, basis-carry, cross-venue

**Qué.** (a) Johansen sobre cestas de 2–3 patas en vez de EG par a par; (b) basis
spot–perp y carry de funding con el lake actual; (c) Gate como segunda fuente
para más símbolos, para validar precios/funding y explorar dislocaciones.

**Por qué.** EG par a par es frágil; una cesta puede ser más robusta y capturar
el factor común que hoy domina la correlación. El basis/carry es otra línea de
edge con datos que ya están en el lake. Cross-venue mejora la calidad de datos y
abre una pregunta distinta. Alto riesgo de que no haya edge; por eso va al final.

**Criterio de aceptación.** Una nota de investigación con IS y OOS, no una
feature de producción.

---

## Orden de ejecución sugerido

El orden por valor no es el orden de trabajo. Para llegar al veredicto con el
menor riesgo de construir sobre arena:

1. **#12** (manifiesto, horas) y **#4** (estabilidad, una tarde): baratos y dicen
   si el resto tiene sentido.
2. **#2** (decisiones del gate) y **#3** (universo): cambian el set de pares.
3. **#1** (walk-forward con costes): el núcleo; **#8** entra dentro de #1.
4. **#5** (clúster) antes de creer el MaxDD; **#6** (deflated Sharpe) al cerrar.
5. **#7** (coste/1 m), **#9** (β dinámico), **#10** (quiebres): mejoras con OOS.
6. **#11** (UI), **#13** (ledger/paper) y **#14** (exploratorio): después del
   veredicto.

## Quick wins

- **#11** panel de selección: visible, barato, y cierra el circuito hasta la
  interfaz.
- **#12** manifiesto: una tarde, y hace reproducible todo lo demás.
- **#4** persistencia entre ventanas: una tarde, y evita construir el motor sobre
  pares que no se repiten.

## Lo que no haría todavía

Paper trading en vivo, ML, alta frecuencia, arbitraje cross-venue como estrategia,
más indicadores, más símbolos porque sí, y optimizar umbrales sobre OOS. Todas
comparten el mismo problema: agregan superficie antes de tener un veredicto OOS
del núcleo.

# Pares — Hoja de ruta propuesta

*Actualizado: 2026-11-28 · propuesta; #4 y #5 ya tienen una primera corrida
(ver [docs/studies/stability-2026-11-28.md](studies/stability-2026-11-28.md))*

Estado de partida: Fase 1 cerrada (lake de 3,9 años, gate de calidad PASS), tablero
de lectura en `127.0.0.1:8088` y selección de pares por ventana (Fase 2, primer
paso). No hay walk-forward, ni motor de costes, ni ledger.

**Baseline con la regla del diseño.** El embudo de la ventana 2023-01-01 + 180 d
da 6 pares usando el universo por disponibilidad de datos. Pero al 2023-01-01 el
`listTime` de OKX marca APT = 2022-10-19 (73 días) y OP = 2022-06-01 (213 días):
ninguno cumple los 365 días de `universe_filters.min_listed_days`. Sacándolos, el
embudo sobre 15 símbolos da **105 pares → 97 con ρ ≥ 0,50 → 23 con p(EG) ≤ 0,05 →
12 con q ≤ 0,10 → 12 pasan OU → 6 pasan ADF+KPSS → 4 pares**:

| Par | q(BH) | half-life |
|---|---:|---:|
| SOL–ADA | 0,013 | 4,1 d |
| AVAX–DOT | 0,044 | 3,5 d |
| NEAR–UNI | 0,044 | 3,8 d |
| ETH–XRP | 0,060 | 7,9 d |

El 6 incluye SOL–APT y DOT–OP, que no deberían existir con la regla del propio
diseño. El ADV todavía no se aplica: puede sacar más símbolos. Este es el
argumento más fuerte para la idea #3 y la razón por la que el baseline hay que
re-correrlo antes de congelarlo.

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
| 15 | Exploratorio: baskets, basis-carry, cross-venue | M–L | 1 | §13.1 (Johansen) | parcial |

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

**Por qué.** Es la pregunta del proyecto. Sin OOS ni costes, los 4 pares son una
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

## 2. Cerrar el gate estadístico

**Qué.** Cuatro decisiones, con la evidencia medida y un default propuesto. Se
volcan en `config/strategy.yaml`, no en constantes.

| Decisión | Opciones | Evidencia | Default propuesto |
|---|---|---|---|
| Hurst | Estimador corregido (Anis–Lloyd, DFA), o retirarlo | El R/S a n=180 da H≈0,62 en ruido blanco y ≈0,98 en AR(0,95); H<0,5 rechaza hasta ruido blanco y contradice HL ≤ 30 d | Retirarlo hasta tener un estimador corregido; declararlo en el reporte |
| ADF/KPSS | Aceptar el techo, alargar la IS, o aflojar KPSS | Pase conjunto 91 % con HL 1 d, 71 % con 5 d, 50 % con 8 d, 9 % con 30 d | Aceptar el techo efectivo (~8 d) y documentarlo; revisar alargar la IS en el walk-forward |
| Dirección | Exigir bidireccional, elegir por menor p, o reportar | Sobre los 4 pares: ETH–XRP 0,233 falla al 10 %; SOL–ADA 0,099 y NEAR–UNI 0,089 al borde; AVAX–DOT 0,004 | Reportar `reverse_eg_p` y marcar los direction-dependent; no exigir bidireccionalidad todavía |
| β | Excluir, o operar con tamaño reducido | Con el universo actual llegan vivos SOL–LTC (70 %) y SOL–LINK (31 %) | Excluir del shortlist y revisar la variante reducida solo en OOS |

**Por qué.** El walk-forward hereda estas reglas y produciría una respuesta
precisa a la pregunta equivocada. Es barato y cambia qué pares puede ver el OOS.

**Criterio de aceptación.** Una nota de decisión con la medición de cada
trade-off y los valores en `config/strategy.yaml`; ningún umbral escondido.

## 3. Universo por liquidez y listado

**Qué.** Guardar snapshots de `instruments` de OKX y Gate (`listTime`, `tickSz`,
`lotSz`, `ctVal`, intervalo de funding) con `valid_from`/`valid_to`; calcular ADV
30 d en el perpetuo desde el lake por ventana; aplicar ADV ≥ 25 M USD, listado
≥ 365 d y spot+perp disponibles; guardar el universo usado por ventana.

**Por qué.** Hoy la entrada se decide por disponibilidad de datos. El caso APT/OP
del baseline lo muestra: dos de los seis pares no deberían existir. Además
`Instrument.listed_ts` ya existe y OKX devuelve `listTime`, pero nada lo persiste;
el ADV solo se calcula para el grafo del tablero (spot, ventana actual), no para
el screening. El snapshot también da tick sizes y valor de contrato, necesarios
para costes y ejecución.

**Límite honesto.** El universo son los 23 símbolos de hoy: los que murieron
(LUNA, FTT y compañía) no están en el lake. El snapshot por ventana evita usar un
símbolo antes de tiempo, pero no resucita a los que no sobrevivieron; hay que
declararlo en el reporte.

**Criterio de aceptación.** La ventana reporta qué símbolos entran y por qué; un
símbolo cuyo primer bar es el inicio del lake se decide por `listTime`; el
universo queda snapshoteado.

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
los 4 pares no valen nada. El segundo responde «¿la muestra alcanza?»: si el IC del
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

**Por qué.** Cuatro pares en una ventana pueden ser un artefacto de esa ventana.
Si las ventanas vecinas no comparten nada, el sistema es un generador de pares
aleatorio y el walk-forward va a medir ruido con precisión. Es barato (41 × 13 s
≈ 9 min) y da la señal más temprana sobre si vale la pena construir el motor.

**Criterio de aceptación.** Tabla de persistencia y mapa de sensibilidad; una
regla explícita de «par estable» (p. ej., aparece en ≥ 30 % de las ventanas).

**Primera corrida (2026-11-28).** 41 ventanas, 15 símbolos fijos: 34 pares
distintos, ninguno en ≥ 30 % de las ventanas (máximo 3/41); SOL–ADA 1/41,
AVAX–DOT 2/41, NEAR–UNI 1/41, ETH–XRP 1/41. Jaccard entre vecinas no vacías
0,34; la grilla de 27 combinaciones no cambia el veredicto.

## 6. Riesgo de clúster/factor y construcción de cartera

**Qué.** Clusterizar por correlación de retornos en la selección; limitar pares
por clúster y por pata (máx. 1–2); medir la varianza explicada por PC1; comparar
dollar-neutral contra beta-neutral; reportar el número efectivo de apuestas
independientes.

**Por qué.** 97 de 105 pares pasan el pre-filtro y PC1 explica 69,6 % en esa
ventana: cuatro pares pueden ser dos apuestas al mismo factor. Sin este límite, el MaxDD y el kill #3 se
subestiman, y el «dollar-neutral» deja de serlo en una crisis.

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
días). **No hay funding realizado en 2023–2025.** De las 41 ventanas OOS, **2 lo
tienen completo, 1 parcial y 38 no tienen nada**; ninguna tiene la IS completa
cubierta (8 la tienen parcial en su tramo final, 33 ninguna). El modelo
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

**Qué.** Leer el JSON de screening, exponer `/api/screen/latest` (y por ventana) y
agregar un panel «Selección» al tablero: embudo de conteos, tabla de pares con β,
β_TLS, q, half-life, ADF/KPSS, flags y selector de ventana; estado vacío si no hay
reporte.

**Por qué.** Hoy la investigación vive en la terminal y en un JSON; el tablero
muestra precios, funding, base y red, pero no la selección. Llevarlo a la interfaz
permite revisar y discutir los pares sin abrir una shell, y es el paso natural de
«todo hasta la interfaz». No agrega estadística nueva.

**Criterio de aceptación.** El panel muestra la última ventana y coincide con el
JSON; sin reporte, dice que no hay corrida en vez de inventar datos.

## 13. Manifiesto de corridas + screening nocturno

**Qué.** Cada corrida (screen y backtest) escribe un manifiesto: `run_id`, commit
de git, hash de config, hash de datos, parámetros, universo y timestamp; extender
el timer nocturno para correr `screen` sobre la ventana más reciente y archivar;
un índice de reportes.

**Por qué.** Reproducibilidad y archivo rodante. El reporte de calidad ya tiene
`run_id`; el de screening no. Sin esto, comparar dos corridas es adivinar qué
cambió, y la persistencia de #5 no se puede auditar.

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

**Criterio de aceptación.** Una nota de investigación con IS y OOS, no una feature
de producción.

---

## Orden de ejecución sugerido

El orden por valor no es el orden de trabajo. Para llegar al veredicto con el
menor riesgo de construir sobre arena:

1. **#13** (manifiesto, horas), **#4** (calibración) y **#5** (estabilidad): #4 y
   #5 ya están corridos y el resultado es que la selección no es estable; antes
   de #1 hay que decidir si se agrega un filtro de persistencia o se alarga la
   IS. Si la prioridad es la interfaz, **#12** se adelanta: es una tarde y no
   depende del veredicto.
2. **#2** (decisiones del gate) y **#3** (universo): cambian el set de pares; el
   baseline pasa de 6 a 4 y hay que re-correr el embudo.
3. **#1** (walk-forward con costes), con **#8** (funding) adentro y **#6**
   (clúster) antes de creer el MaxDD; **#7** (deflated Sharpe) al cerrar.
4. **#9** (coste/1 m), **#10** (β dinámico), **#11** (quiebres): mejoras con OOS.
5. **#12** (UI), **#14** (ledger/paper) y **#15** (exploratorio): después del
   veredicto.

## Lo que no haría todavía

Paper trading en vivo, ML, alta frecuencia, arbitraje cross-venue como estrategia,
más indicadores, más símbolos porque sí, y optimizar umbrales sobre OOS. Todas
comparten el mismo problema: agregan superficie antes de tener un veredicto OOS
del núcleo.

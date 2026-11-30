# Basis en colas y dislocaciones grandes — evaluación separada

**Fecha:** 2026-11-29. **Modo:** paper, `live_enabled=false`. **Estado:**
diagnóstico exploratorio de solo lectura; **no** es una estrategia, un
pre-registro ni una cohorte confirmatoria. **La línea se cierra como hipótesis
operable**; el estudio queda como evidencia negativa. No se mezcla con el carry
ni con el walk-forward de pares.

**Estatus de las reglas.** Ninguna está pre-registrada. La cola diaria
(2,5σ · 10 d) es una definición convencional, no pre-registrada. La
dislocación horaria **50 pb · 8 h** es una elección **exploratoria y post-hoc**:
sale de una grilla de sensibilidad y la evidencia recalcula que es el menor
umbral con media positiva en ese horizonte
(`hourly_selection.smallest_positive_threshold_bp`). Su media positiva **no es
confirmación**. La variante de **salida por banda (±10 pb) o tope de 24 h**
también es exploratoria y post-hoc; su mediana positiva en el holdout se reporta
como hallazgo, no como confirmación. Ninguna de estas celdas se pre-registra.

## Pregunta y veredicto

La evaluación anterior descartó la regla **incondicional** de estar siempre en
basis, pero dejó abierta la pregunta de si una regla condicional en colas o
dislocaciones grandes puede pagar los **34 pb** de ida y vuelta. La respuesta
con los datos actuales es:

- **Colas diarias:** **no**. La convergencia media es demasiado pequeña frente a
  34 pb, incluso con umbrales de 2–3 desvíos robustos y horizontes de 5–20 días.
- **Dislocaciones horarias con horizonte fijo:** **no hay evidencia robusta de
  que cubran 34 pb**. La celda 50 pb/8 h se eligió después de ver la grilla,
  depende de pocos eventos y de outliers; la mediana del holdout es negativa y
  el lado implementable sin *borrow* tiene cinco eventos en casi cuatro años.
- **Salida por banda o tope de horas:** la variante 50 pb/±10 pb/24 h **sí deja
  mediana agregada positiva** en el holdout (+8,17 pb) y con coste estresado
  (+4,17 pb), pero no es confirmación: el contraste pareado por entrada tiene
  mediana 0,0 pb (media +7,21 pb, 17/35 positivas), el lado bajo (33 de 35
  eventos, exige *borrow*) queda en 0,0 pb, el lado alto tiene 3 eventos (la
  fija 50/8 tiene los mismos 3 con mediana +37,32 pb, mejor que +23,31 pb de la
  banda), la tasa de acierto es 51,4 % y el resultado desaparece con entradas de
  35–40 pb.
  **No se pre-registra**: la línea se cierra como hipótesis operable. La mediana
  del holdout deja solo +8,17 pb de colchón sobre 34 pb (coste de equilibrio
  42,17 pb); un slippage adicional de 8,17 pb ida y vuelta la lleva a cero. Las
  celdas de 75 pb tienen medianas más altas, pero 1 evento del lado alto y casi
  todo el resultado es del lado bajo con *borrow*.

No se agrega ninguna de estas reglas al carry. El basis sigue siendo una métrica
de riesgo, no una fuente de PnL aceptada; la línea de colas se cierra como
hipótesis operable.

La revisión de ejecución de los 50–300 pb se documenta por separado en
[basis-execution-2026-11-29.md](basis-execution-2026-11-29.md).

## Por qué no es carry

El probe evalúa **solo convergencia de basis**: no usa funding, no modela
*borrow* y no toca `src/pares/carry.py`, su pre-registro ni su colector. Los 34 pb
son cuatro fills taker (30 pb) más el floor de slippage (4 pb); no incluyen
funding, borrow ni impacto de tamaño. Es una prueba del hurdle de ejecución del
basis, no del carry.

## Datos y calidad

- 23 símbolos OKX con spot y perp; 727.530 barras horarias alineadas y 30.317
  observaciones diarias (00:00 UTC).
- Gate de calidad del proyecto sobre las 46 series de precio: **46/46 pasan**;
  cobertura mínima 99,994 %, hueco máximo 1 barra y 0 % de barras planas.
- El basis diario extremo observado es −312,2 pb (TRX, 2026-10-31). Los eventos
  más grandes se revisaron como dislocaciones horarias; el libro histórico se
  midió aparte en OKX, pero no hay modelo de fills/cola para confirmar que sean
  ejecutables al slippage floor. El volumen/ADV local se usa solo como proxy en
  el [estudio de ejecución](basis-execution-2026-11-29.md) y el libro en el
  [estudio de order book](basis-execution-book-2026-11-29.md).
- Ventana completa: 2023-01-01 a 2026-11-29. Holdout retrospectivo:
  2025-01-01 a 2026-11-29. No es un OOS prospectivo ni un pre-registro.

**Snapshot y reproducción.** La evidencia canónica de colas se generó sobre un
lake con 727.530 barras alineadas y 30.317 filas diarias. El lake local creció a
727.852 barras y 30.340 filas. Se reprocesó con ese lake: los **67 eventos
`hourly_both` y los 43 filtrados son los mismos**, sin altas ni bajas y con
campos idénticos; la liquidez y el modelo de ejecución tampoco cambian. La
evidencia canónica se conserva; la corrida nueva está en
[`basis-tails-2026-11-29-current.json`](../evidence/basis-tails-2026-11-29-current.json)
y la comparación en
[`basis-execution-2026-11-29-current-comparison.json`](../evidence/basis-execution-2026-11-29-current-comparison.json).
Las tablas primarias no cambian; las rejillas de sensibilidad y la cobertura
mínima cambian ligeramente por las 322 barras nuevas (n ±1–3), y se reportan en
la corrida nueva. Las celdas afectadas son 8 diarias, 10 horarias y 2 de banda,
listadas con sus deltas en `tail.changed_sensitivity_deltas` del reporte:

| Rejilla | Celdas afectadas | Mayor delta absoluto de mediana neta |
|---|---:|---:|
| Diaria | 8 | 0,10 pb |
| Horaria | 10 | 0,19 pb |
| Banda | 2 | 0,05 pb |

El `source_sha256` identifica cada snapshot; las tablas publicadas siguen siendo
el snapshot canónico y la corrida actual es una reproducción, no una nueva
fuente de verdad.

## Ejecutabilidad

La revisión de ejecución tiene su propio estudio:
[basis-execution-2026-11-29.md](basis-execution-2026-11-29.md). Mide las dos
patas, el ADV por pata, el tick y el slippage a $2k/$25k/$100k. El lake no tiene
L2, quotes ni prints; un probe separado mide el order book histórico público de
OKX y confirma que el coste es mayor que el modelo
([basis-execution-book-2026-11-29.md](basis-execution-book-2026-11-29.md)). Sus
medianas no se mezclan con las de las reglas de colas.

## Reglas evaluadas

Las tres familias se reportan con su grilla completa; el probe no congela ninguna
como especificación confirmatoria.

1. **Cola diaria (exploratoria, convencional).** Mediana y MAD de los 90 días
   **anteriores** (mínimo 30), en el cierre diario de 00:00 UTC. Señal si
   `|z| >= 2,5`; se entra en el cierre del día siguiente y se sale 10 días
   después. Dirección hacia la mediana: basis alto → short basis; basis bajo →
   long basis. La celda 2,5σ · 10 d es convencional y no está pre-registrada; la
   grilla 2,0/2,5/3,0σ × 5/10/20 días se reporta completa.
2. **Dislocación horaria con salida fija (exploratoria, post-hoc).** Señal si
   `|basis| >= 50 pb` en el cierre horario; se entra en el **open de la hora
   siguiente** y se sale 8 horas después. La dirección también es hacia cero.
3. **Dislocación horaria con salida por banda o tope (exploratoria,
   post-hoc).** Misma señal y entrada. Se sale en el **open posterior al primer
   cierre con `|basis| <= 10 pb`**, o en el open de las 24 h si la banda no se
   toca. Banda y tope son convencionales, no pre-registrados; la grilla
   5/10/20 pb × 8/24/48 h y los umbrales de entrada 35/40/50/75 pb se reportan
   completos.

En las tres reglas hay una posición por símbolo a la vez, sin solapamientos. Como
el bloqueo se recalcula en cada corrida por lado, los n de alto y bajo no suman
el n de ambos lados. Se reportan los dos lados, alto y bajo. El lado bajo
requiere short spot/long perp y por tanto *borrow*; el lado alto es long
spot/short perp. Ninguno incluye funding.

## Estatus de la elección 50 pb · 8 h

La celda horaria **no** se congeló antes de mirar los resultados y no tiene
pre-registro. El probe reporta 4 umbrales × 3 horizontes × 3 lados (36 celdas) y
la media neta sube de forma monótona con el umbral:

| Umbral | 4 h | 8 h | 24 h |
|---:|---:|---:|---:|
| 35 pb | −22,27 (n=437) | −21,75 (n=378) | −22,14 (n=300) |
| 40 pb | −13,45 (n=198) | −10,09 (n=171) | −10,68 (n=141) |
| **50 pb** | +4,57 (n=78) | **+15,57 (n=67)** | +18,92 (n=50) |
| 75 pb | +34,54 (n=35) | +58,39 (n=28) | +78,91 (n=21) |

Neto medio en pb (n), coste base 34 pb, ambos lados. Las medianas son negativas
en todas las celdas de 35 y 40 pb; a 50 pb pasan a +1,39 pb con 8 h y +6,64 pb
con 24 h, pero siguen en −3,37 pb con 4 h.

Dos lecturas son compatibles con esta tabla y el probe no puede separarlas:

- **Hipótesis plausible:** las dislocaciones grandes convergen más de lo que
  cuesta operarlas, y el gradiente monótono lo sugiere.
- **Selección:** la celda reportada es la de menor umbral con media positiva en
  una grilla con 36 celdas; el gradiente también puede venir de unos pocos
  eventos extremos y de haber elegido el corte después de ver el resultado.

Lo que la tabla **no** sostiene es una confirmación. La celda 50 pb/8 h tiene
media +15,57 pb, pero mediana +1,39 pb y 53,7 % de eventos positivos: el test de
signos bilateral da p ≈ 0,63, indistinguible de una moneda. En el holdout
2025–2026 la mediana es −13,14 pb con 40,9 % positivos. A 75 pb/8 h el test de
signos sí es nominalmente significativo (23/28, p ≈ 0,001), pero son 28 eventos
elegidos después de ver la grilla y el lado alto —el único sin *borrow*— tiene 2
eventos en la muestra y 1 en el holdout (frente a 5 y 3 en 50 pb/8 h). Para
tratar cualquiera de estas celdas como hipótesis habría hecho falta un
pre-registro nuevo, con la celda congelada y datos prospectivos; no se hizo y la
revisión final cierra la línea.

## Resultados

### Colas diarias

| Regla 2,5σ · 10 d | n | Bruto medio | Neto 34 pb medio | Neto mediano | Positivos |
|---|---:|---:|---:|---:|---:|
| Ambos lados | 801 | +1,45 pb | **−32,55 pb** | −33,34 pb | 0,2 % |
| Lado alto | 447 | +1,60 pb | −32,40 pb | −32,73 pb | 0,0 % |
| Lado bajo | 461 | +0,98 pb | −33,02 pb | −33,99 pb | 0,4 % |

Holdout 2025–2026, ambos lados: 417 eventos, bruto +2,26 pb, neto **−31,74 pb**
y mediana −33,26 pb. La sensibilidad completa (2,0–3,0σ; 5–20 días) deja el
neto medio entre −33,2 y −31,7 pb. **Ninguna variante se acerca al hurdle.**

### Dislocaciones horarias

Los números siguientes describen la celda **post-hoc** 50 pb · 8 h. No son un
resultado confirmatorio: la celda se eligió por su media dentro de la grilla y
esa selección está documentada arriba y en `hourly_selection` de la evidencia.

| Regla 50 pb · 8 h (post-hoc) | n | Bruto medio | Neto 34 pb medio | Neto mediano | Positivos |
|---|---:|---:|---:|---:|---:|
| Ambos lados | 67 | +49,57 pb | **+15,57 pb** | +1,39 pb | 53,7 % |
| Lado alto | 5 | +76,64 pb | +42,64 pb | +37,32 pb | 100 % |
| Lado bajo | 64 | +48,86 pb | +14,86 pb | +0,23 pb | 51,6 % |

El resultado agregado es engañoso:

- Los **5 mejores** eventos suman **1.230,8 pb**, más que el total de
  **1.043,2 pb**; el resto suma −187,6 pb. Es un resultado de cola, no una regla
  repetible.
- El test de signos bilateral sobre 36/67 positivos da p ≈ 0,63: la proporción
  de ganadores no se distingue de una moneda. La media positiva viene del tamaño
  de unos pocos eventos, no de la frecuencia.
- En el holdout 2025–2026, ambos lados: 44 eventos, media +12,38 pb pero
  **mediana −13,14 pb**, solo **40,9 %** positivos; los 5 mejores suman 1.039,5 pb
  frente a un total de 544,5 pb (el resto −495,0 pb).
- Con el coste de estrés de 38 pb, el neto mediano de la regla de 50 pb/8 h es
  **−2,61 pb** y solo 47,8 % de los eventos quedan positivos.
- El signo cambia en 50 pb/8 h: 35 pb/8 h da −21,75 pb de media y 40 pb/8 h da
  −10,09 pb, mientras que 50 pb/8 h da +15,57 pb. La monotonía con el umbral es
  la parte que mantiene abierta la pregunta, y también es lo que produce la
  selección de la celda.
- El lado alto, que no exige *borrow*, tiene **5 eventos en casi cuatro años**.
  El lado bajo, con 64 eventos, sí exigiría short spot/*borrow*, no modelado.

### Salida por banda o tope de horas

La regla de 50 pb con salida fija a 8 h no es la única forma de cerrar la
dislocación. Esta variante espera a que el basis vuelva a una banda de ±10 pb y
sale en el open siguiente; si no vuelve en 24 h, sale al tope. Banda y tope son
una elección exploratoria, no un pre-registro, y la grilla se reporta completa.

| 50 pb · banda 10 pb · tope 24 h | n | Bruto medio | Neto 34 pb medio | Neto mediano | Positivos |
|---|---:|---:|---:|---:|---:|
| Muestra completa | 57 | +59,79 pb | +25,79 pb | **+15,24 pb** | 65,0 % |
| Holdout 2025–2026 | 35 | +62,68 pb | +28,68 pb | **+8,17 pb** | 51,4 % |

El holdout ya se usó para la regla de salida fija y se reutiliza aquí; no es un
OOS limpio. La mediana agregada del holdout queda en +8,17 pb después de 34 pb,
pero el desglose por lado muestra que el resultado se apoya en el lado alto:

| Lado | n full | Neto mediano full | n holdout | Neto mediano holdout | Positivos holdout |
|---|---:|---:|---:|---:|---:|
| Alto (sin *borrow*) | 5 | +23,31 pb | 3 | +23,31 pb | 100 % |
| Bajo (con *borrow*) | 53 | +11,78 pb | 33 | −0,00 pb | 48,5 % |

El lado alto tiene solo 3 eventos en el holdout; el lado bajo, que es el 94 % de
los eventos y exige short spot/*borrow*, queda en mediana 0,0 pb y 48,5 %
positivos. La mejora típica no está demostrada en el lado implementable sin
*borrow*, y el agregado positivo no es una señal operable.

La mediana de permanencia es 6 h (7 h en el holdout); 7 de 57 eventos llegan al
tope de 24 h (7 de 35 en el holdout).

**El contraste pareado no muestra mejora típica.** Con las mismas entradas de la
banda, la salida fija a 24 h deja mediana +0,50 pb y la banda +8,17 pb, pero la
diferencia pareada (el coste se cancela) tiene mediana 0,0 pb (media +7,21 pb;
17/35 positivas, 7 empates; p ≈ 1,0 con los empates como no positivos). Con las
entradas de la salida fija, la banda deja +4,08 pb frente a −2,05 pb, pero la
diferencia pareada vuelve a tener mediana 0,0 pb (media +7,24 pb; 15/32
positivas, 6 empates; p ≈ 0,86). Los 5 mejores deltas suman 190,2 pb de
252,5 pb (75,3 %), así que la media positiva también es de cola. La mediana
agregada sube, pero no hay mejora en el trade típico: la media positiva viene de
la cola y de que la banda libera el bloqueo antes y permite entradas distintas.

Pero la media no es robusta. En la muestra completa los 5 mejores suman
1.177,2 pb de 1.470,3 pb (80,1 %); en el holdout los 5 mejores suman 1.139,7 pb
frente a un total de 1.003,9 pb, así que el resto suma −135,9 pb. El mejor evento
aporta 681,5 pb y el peor pierde 79,7 pb. La tasa de acierto es 18/35 (51,4 %;
test de signos bilateral p ≈ 1,0), indistinguible de una moneda.

Con el coste de estrés de 38 pb, el neto medio/mediano es +21,79/+11,24 pb en la
muestra completa y **+24,68/+4,17 pb en el holdout**; los positivos quedan en
65,0 % y 51,4 %. La mediana aguanta el estrés, la media sigue dependiendo de la
cola: en el holdout estresado los 5 mejores suman 1.119,7 pb sobre un total de
863,9 pb.

**Sensibilidad de banda y tope.** Neto mediano del holdout, ambos lados, en pb:

| Banda | 8 h | 24 h | 48 h |
|---:|---:|---:|---:|
| 5 pb | −13,14 | +0,50 | −0,95 |
| 10 pb | −13,14 | **+8,17** | +4,08 |
| 20 pb | −3,98 | −2,27 | +0,11 |

Solo cuatro de las nueve celdas quedan en positivo y la celda reportada
(10 pb, 24 h) es la mejor del holdout: eso es selección, no confirmación. Con el
umbral de entrada fijo en 50 pb, variarlo confirma la dependencia:

| Entrada | n full | Mediana full | n holdout | Mediana holdout | Positivos holdout |
|---:|---:|---:|---:|---:|---:|
| 35 pb | 366 | −25,45 pb | 309 | −27,34 pb | 7,4 % |
| 40 pb | 156 | −22,00 pb | 120 | −24,35 pb | 16,7 % |
| **50 pb** | 57 | **+15,24 pb** | 35 | **+8,17 pb** | 51,4 % |
| 75 pb | 23 | +53,12 pb | 13 | +52,79 pb | 92,3 % |

La variante no rescata las entradas de 35–40 pb. A 75 pb la mediana es más
fuerte (+52,79 pb) y el 92,3 % de los 13 eventos del holdout son positivos
(p ≈ 0,003), pero sigue siendo una celda extrema elegida después de ver la
grilla; el desglose por lado de la celda reportada está arriba.

**No es el único ni el más fuerte.** Las celdas de 75 pb tienen una mediana
agregada más alta en el holdout: 75 pb/8 h deja +46,77 pb (n=17, 82,4 %
positivos, p ≈ 0,013), 75 pb/24 h +51,13 pb (n=13, 92,3 %, p ≈ 0,003) y la
banda 75/10/24 +52,79 pb (n=13, 92,3 %, p ≈ 0,003). Pero las celdas de 75 pb
—fijas y banda— tienen solo 1 evento del lado alto en el holdout; las fijas
suman 16/12 del lado bajo y la banda 75/10/24, 12. Ese lado exige *borrow*; la banda 50/10/24
conserva 3 eventos del lado alto. Ninguna es confirmación: todas son post-hoc,
con pocos eventos y sin modelo de *borrow*. La banda 50 no es la única ni la más
fuerte: la fija 50/8 tiene los mismos 3 eventos altos con mediana +37,32 pb,
mejor que +23,31 pb de la banda; frente a las celdas de 75 pb, la banda conserva
3 altos, pero eso no la convierte en candidata. Ninguna de estas celdas se
pre-registra: la selección post-hoc y la falta de modelo de fills/cola cierran
la línea; el libro histórico se midió aparte.

## Revisión crítica: por qué se cierra la línea

La evaluación aporta un resultado negativo útil, no un candidato. El análisis
incondicional ya mostraba que la amplitud media del basis (~5,3 pb) es seis
veces menor que el coste de 34 pb; las colas diarias lo confirman (neto medio
−32,55 pb y ninguna variante cerca del hurdle). La parte horaria tampoco
encuentra una regla robusta: la celda fija 50 pb/8 h tiene mediana +1,39 pb y
holdout −13,14 pb, y la salida por banda deja +8,17 pb de mediana agregada en el
holdout, pero no una mejora del trade típico. El valor marginal es el registro
negativo: cierra la hipótesis, no abre un candidato.

**Selección.** El umbral de 50 pb se eligió después de ver una grilla de 36
celdas; la celda de banda 10/24, convencional pero no pre-registrada, resulta
ser la mejor de las 9 celdas de banda/tope a 50 pb en el holdout; las celdas de
75 pb se miraron después.
El holdout ya se había usado para la regla fija y se reutiliza aquí. Sin
pre-registro ni corrección por búsqueda, un positivo aislado es exactamente lo
que produce la selección.

**Ejecución.** El coste base es un floor: 30 pb de fees y 4 pb de slippage
(1 pb por fill × 4 fills). La mediana del holdout deja +8,17 pb, así que el
coste de equilibrio es 42,17 pb; unos 2 pb más de slippage por fill la llevan a
cero. Con 38 pb de estrés solo quedan +4,17 pb. La revisión de ejecución
([estudio separado](basis-execution-2026-11-29.md)) muestra que el floor no es
un coste universal: el spot es la pata fina y el tick supera el floor en parte
de los eventos. El lado bajo, que es 33/35 en la banda y 40/43 en esta muestra,
ya está en 0,0 pb en la banda; el lado alto tiene 3 eventos.

| Celda (lado alto) | n alto | Mediana alta | Equilibrio alto |
|---|---:|---:|---:|
| fija 50/8 | 3 | +37,32 pb | 71,32 pb |
| banda 50/10/24 | 3 | +23,31 pb | 57,31 pb |
| fija 75/8 | 1 | +46,77 pb | 80,77 pb |

Sin *borrow*, la fija 50/8 es la mejor referencia, no la banda 50: con los mismos
3 eventos, su mediana alta es +37,32 pb frente a +23,31 pb. Pero 3 eventos
post-hoc no sostienen un pre-registro. La banda 50 no mejora el lado sin
*borrow*; su +8,17 pb agregado mezcla 3 altos y 33 bajos con *borrow* y entradas
distintas. Con *borrow* y ejecución modelados, la referencia es 75/8 por tamaño
de muestra (17 eventos, 1 alto/16 bajos, equilibrio 80,77 pb); 75/24 y la banda
75 tienen algo más de mediana (13 eventos, equilibrio 85,13/86,79 pb) pero menos
muestra. El cierre es actual, no permanente; no hay candidato ahora y no se
pre-registra ninguna celda. La conclusión negativa se sostiene; el positivo de la
banda no.

**Alternativa más simple.** La alternativa defendible es no buscar una regla:
quedarse con el análisis incondicional y con el basis como métrica de riesgo.
Si se quiere reabrir la pregunta, el mínimo es una sola celda congelada, un
modelo de ejecución (libro/ADV/borrow) y una muestra prospectiva; no otra grilla
ni otro holdout reutilizado. El probe se conserva como diagnóstico archivado; no
se amplía ni se usa como motor de búsqueda.

Este estudio es la fuente canónica de la decisión. La decisión es **ajustar a
la baja**: conservar el estudio
como evidencia negativa y cerrar la línea como hipótesis operable; no
pre-registrar la banda ni las celdas de 75 pb.

## Lectura

1. **Las colas diarias no cubren 34 pb.** La señal media de convergencia es de
   pocos pb; el coste es seis veces mayor. Aumentar el umbral o el horizonte no
   cambia el signo.
2. **La salida fija a 8 h no cubre el trade típico; la salida por banda mejora
   la mediana agregada, pero no confirma un edge.** La celda 50 pb/8 h tiene
   mediana +1,39 pb y holdout −13,14 pb. La variante 50 pb/±10 pb/24 h sube la
   mediana a +15,24 pb (holdout +8,17 pb) y la mantiene positiva con 38 pb
   (+4,17 pb), pero el contraste pareado por entrada tiene mediana 0,0 pb, el
   lado bajo (33 de 35 eventos) queda en 0,0 pb, el lado alto tiene 3 eventos,
   acierta el 51,4 %, la media depende de cinco eventos, el resultado desaparece
   con entradas de 35–40 pb y solo cuatro de nueve celdas de banda/tope quedan
   positivas. No se pre-registra: la selección
   post-hoc y la falta de modelo de fills/cola cierran la línea; el libro
   histórico se midió aparte.
3. **El resultado no es implementable tal como está.** El probe de colas no
   usaba ADV; la revisión de ejecución añade un proxy de volumen y tick, pero no
   hay modelo de fills/cola ni *borrow*. El libro histórico se midió aparte en el
   [estudio de order book](basis-execution-book-2026-11-29.md); el floor de 4 pb
   no es un coste universal y las dos patas deben ejecutarse simultáneamente.

4. **No se declara edge ni se abre una línea.** La variante por banda no se
   pre-registra: las celdas de 75 pb tienen mediana más alta en el holdout, pero
   casi todo su resultado es del lado bajo con *borrow*, y ninguna tiene modelo
   de fills/cola. La línea se cierra como hipótesis operable; no se agrega al
   carry ni al walk-forward.

## Decisión

- **No** se incorpora una regla de basis en colas al carry.
- **No** se pre-registra ninguna celda de dislocación: la banda 50/±10/24 y las
  celdas de 75 pb quedan descartadas como candidatas. La selección post-hoc, el
  holdout reutilizado y la falta de modelo de fills/cola no sostienen un
  pre-registro; el libro histórico se midió aparte.
- **La revisión de ejecución no demuestra ejecutabilidad**: el detalle está en
  [el estudio de ejecución](basis-execution-2026-11-29.md); el libro histórico
  mide spread y profundidad, pero no fills/cola, así que el floor de 4 pb queda
  como cota para un trade pequeño y líquido, no como coste confirmado.
- **No** se modifica el pre-registro de carry ni se activa su cohorte.
- El basis se conserva como métrica de riesgo y como diagnóstico separado.
- **La línea de colas se cierra** como hipótesis operable; el estudio se
  conserva como evidencia negativa. El cierre es actual, no permanente. Si se
  reabre, la primera celda a revisar es 75/8 (17 eventos, equilibrio 80,77 pb),
  con datos de ejecución (libro/ADV/borrow) y una muestra prospectiva; no se
  pre-registra ahora y no se reutiliza esta grilla.

## Reproducción

```bash
./.tools/uv run python tools/basis_tail_probe.py \
  --json docs/evidence/basis-tails-2026-11-29.json
```

Para la reproducción con el lake actual:

```bash
./.tools/uv run python tools/basis_tail_probe.py \
  --json docs/evidence/basis-tails-2026-11-29-current.json
```

El probe es de solo lectura: no descarga datos, no escribe en el lake y no envía
órdenes. La evidencia canónica es
[`docs/evidence/basis-tails-2026-11-29.json`](../evidence/basis-tails-2026-11-29.json);
incluye reglas, calidad, resultados por familia y lado, sensibilidad y los
eventos. La variante por banda vive en `primary.hourly_band`, `band_sensitivity`
(banda × tope), `band_threshold_sensitivity` (umbral de entrada) y
`band_vs_fixed` (contraste pareado por entrada con la salida fija de 24 h, más
la celda fija), `fixed_75` (celdas fijas de 75 pb, con lados) y `band_75` (banda
75/10/24, con lados); `band_exit` fija
la celda reportada y su permanencia, `band_selection` documenta que la celda
elegida es la mejor mediana del holdout y `primary.hourly_band.confirmatory =
false` impide leerla como confirmación. El JSON marca la celda horaria fija con
`design.hourly = "exploratory_post_hoc"`, `primary.hourly.confirmatory = false`
y `hourly_selection`, que documenta la grilla, la celda elegida, si esa celda es
el menor umbral positivo, el gradiente monótono y los controles que no acompañan
la media (mediana del holdout, test de signos, dependencia de los 5 mejores
eventos y tamaño del lado alto).
`probe_sha256` ata la evidencia a la versión del probe que la generó.

La revisión de ejecución tiene su propio comando y evidencia en
[el estudio de ejecución](basis-execution-2026-11-29.md).

El `source_sha256` de la evidencia de colas fija el snapshot de 727.530 barras.
La corrida con el lake actual (727.852) reprodujo los mismos 67 eventos
`hourly_both` y los mismos 43 filtrados, sin altas ni bajas; solo cambian las
rejillas de sensibilidad y la cobertura mínima (n ±1–3 y deltas de mediana neta
de hasta 0,19 pb). Para los números publicados se conserva el snapshot congelado;
la corrida actual está en
[`basis-tails-2026-11-29-current.json`](../evidence/basis-tails-2026-11-29-current.json).

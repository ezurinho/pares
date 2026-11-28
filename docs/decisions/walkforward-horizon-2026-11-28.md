# Enmienda de horizonte del walk-forward OOS

Fecha: 2026-11-28. Estado: paper only. No cambia el gate ni el universo.

## Qué pasó

La corrida completa de 41 ventanas mostró que el kill de drawdown se activa en
la ventana 0: la estrategia queda con 24,4 días OOS efectivos y las otras 40
ventanas planas. Comparar ese resultado contra un nulo o un BTC que recorren
todo 2023-06-30 → 2026-11-11 mezcla dos horizontes y hace que el percentil no
sea interpretable.

## Decisión

La comparación primaria usa el **horizonte activo**: desde el primer inicio OOS
hasta el timestamp del kill (o el último mark si no hay kill). El nulo, el
bootstrap, el estrés, el delay y BTC se recortan al mismo horizonte. Las 41
filas planificadas se conservan en el reporte para dejar visible dónde se
detuvo la estrategia.

Esto es una enmienda metodológica posterior a observar el kill, no una
optimización de umbrales: no se probaron variantes ni se cambió el gate. Se
documenta aquí para que el reporte no se lea como si la base hubiera recorrido
41 ventanas activas.

## Diagnóstico sin kill

Se corrió una variante diagnóstica con `--no-kill` y un nulo exploratorio de
20 repeticiones por modo: 12 ventanas con selección, 1 080 días OOS, 2 178
trades y un neto de **-9 496,30 USD (-47,48 %)** en
`data/reports/walkforward_okx_perp_2023-01-01_41w_nokill.json`. Los percentiles
del nulo son 25 % (pares) y 10 % (entradas y lados), con p 0,762 y 0,905: el
diagnóstico tampoco supera al azar. No es una variante pre-registrada, sus 20
repeticiones son pocas para un p-valor fino y no reemplaza el veredicto
primario; solo confirma que el problema no es únicamente el kill.

## Consecuencia

El veredicto se lee sobre 1 ventana activa de 41 y 24,4 días OOS. El kill no
cumple por días OOS, drawdown y neto/costes; el neto es negativo. No se promueve
ninguna variante.

# Pre-registro del walk-forward OOS

Fecha: 2026-11-28. Estado: paper only, `live_enabled=false`.
Commit base: `671d8c3`. El motor, el reporte y este pre-registro se incorporan en
el commit de este estudio, posterior a la corrida; no existía un commit previo
con el pre-registro.

## Hipótesis

La selección de pares del gate actual, aplicada sólo con información de la IS y
ejecutada con costes realistas, produce un PnL neto OOS positivo y superior a un
benchmark nulo que conserva el mismo horizonte activo, reglas y costes
(la enmienda de horizonte recorta ambos si el kill se activa).

No se afirma edge si el OOS no supera a los nulos, si el IC bootstrap del Sharpe
incluye cero o si el resultado desaparece con slippage estresado.

## Diseño congelado antes de mirar OOS

- 41 ventanas: IS 180 días, OOS 30 días, paso 30 días, desde 2023-01-01.
- La IS corre el `screen` con el gate y el universo actuales; no se cambian
  umbrales, filtros ni la regla de listado/ADV en este estudio.
- β se congela con los cierres diarios de la IS; μ y σ se congelan con el spread
  horario de la IS. El z OOS usa esos parámetros sin reestimar.
- Señal al cierre; fill al open de la barra siguiente. La variante de delay de
  dos barras se reporta como sensibilidad, no como estrategia alternativa.
- Una operación tiene cuatro fills taker (entrada y salida de dos patas).
- Slippage lineal `alpha × notional / ADV`, con floor y cap de `config/costs.yaml`;
  el estrés multiplica el slippage por 2.
- Funding conservador: tasa adversa de `0.0001` por 8 h a cada pata. La variante
  realizada usa la tasa del venue sólo si el intervalo entero está cubierto; si
  no, vuelve al conservador. No se mezclan supuestos dentro de un intervalo.
- Sizing dollar-neutral: 10 % del equity por pata, máximo 5 pares y presupuesto
  de stop risk agregado de 500 USD.
- Kill: 40 trades cerrados, 60 días OOS, drawdown máximo 1 000 USD y neto/costes
  ≥ 2. La muestra mínima se evalúa antes de cualquier conclusión.
- Nulo: 100 repeticiones de `random_pairs` (pares aleatorios entre candidatos,
  señales reales) y 100 de `random_all` (pares, entradas y lados aleatorios, con
  la probabilidad de entrada observada). Semilla 7; misma semilla debe reproducir
  el mismo resultado bit a bit.
- Bootstrap móvil por bloques de 10 días sobre retornos diarios; 1 000 repeticiones.
- Benchmark: BTC buy-and-hold sobre el mismo tramo OOS, sin costes.

## Trials y decisiones que no se tocan

No hay búsqueda de umbrales OOS. Se corre una especificación base, una de estrés
de slippage, una de delay y una de funding realizado. El número de trials es 4;
cualquier cambio posterior del gate o del universo requiere una nota de decisión
separada y no puede presentarse como parte de este pre-registro.

## Criterio de lectura

El resultado se reporta con la columna base y estrés, el percentil del nulo, el IC
bootstrap y el veredicto de kill. Un neto positivo con muestra insuficiente, o que
no supere a los nulos, se reporta como no concluyente. No se promueve ninguna
variante a producción con este estudio.

## Límites conocidos

- La historia de funding de OKX cubre sólo el tramo final; la mayor parte del OOS
  usa el supuesto conservador. La cobertura y la tasa de break-even se reportan.
- El stop y el time-stop se evalúan al cierre y se llenan al open siguiente; no
  hay stop intrabar en esta primera corrida.
- El universo son los 23 símbolos supervivientes del lake; no incluye símbolos
  muertos ni un universo point-in-time completo.
- El benchmark BTC no es una cartera operada ni paga costes.

## Enmienda de horizonte (2026-11-28)

La corrida completa activó el kill en la ventana 0. Para no comparar 24 días de
estrategia contra 41 ventanas de nulo/BTC, la comparación primaria se recorta al
horizonte activo; ver `docs/decisions/walkforward-horizon-2026-11-28.md`. Las 41
ventanas planificadas siguen en el reporte y no se cambió ningún umbral, el gate
ni el universo.

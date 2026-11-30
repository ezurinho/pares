# Repetición de estabilidad — 2026-11-29

**Estado:** cerrada. **Modo:** paper (`live_enabled=false`). **Pedido:** re-correr
la estabilidad de 41 ventanas con gate de 5 d y universo por ventana, para
reemplazar las cifras pre-universo antes de decidir persistencia.

## Qué se corrió

```bash
./.tools/uv run pares stability --from 2023-01-01 --windows 41 \
  --universe-filter --grid --null-reps 100 --power-reps 30 --placebo-reps 20 \
  --report docs/studies/stability-2026-11-29.md \
  --output data/reports/stability_okx_perp_2023-01-01_41w_universe.json
```

La corrida usa `max_half_life_days=5`, el filtro de listado/ADV/spot+perp al
inicio de cada ventana IS y la grilla de sensibilidad 3/5/8. El JSON de la
corrida anterior quedó intacto en
`data/reports/stability_okx_perp_2023-01-01_41w.json`; el nuevo vive en el
sufijo `_universe.json`.

## Resultado

41 ventanas, 23 declarados, unión efectiva de 21 símbolos y primera ventana de
13. De 210 combinaciones de la unión, 202 llegaron a la familia de tests y 8 no.
Pasaron 54 pares distintos; **ninguno en ≥30 %** de las 41 ventanas. El máximo
es DOT–ARB, 4/41 (9,8 %) y 4/18 (22,2 %) de las ventanas en que se testeó.
SOL–ADA 1/41, AVAX–DOT 1/41, NEAR–UNI 0/41 y ETH–XRP 0/41. Hubo 29/41 ventanas
sin ningún par y un máximo de 19 pares en una ventana.

**Decisión:** no hay un par persistente que justifique congelar una cartera. El
set de 2 pares de la primera ventana sigue siendo un candidato para el
walk-forward, no una cartera estable. Persistencia negativa con ambas lecturas
del denominador.

## Relación con el pre-registro de autopsia

[`docs/preregistration-autopsy.md`](../preregistration-autopsy.md) prohíbe
variantes nuevas y conserva sus propios inputs. Esta repetición fue pedida de
forma explícita **fuera** de ese pre-registro: no se usa para D1–D5, no cambia
sus reglas y no reemplaza sus archivos. El JSON pre-universo y el estudio del
2026-11-28 conservan sus hashes.

Hay una discrepancia conocida en D4: el texto dice que `fraction` usa el
denominador `tested`, pero el JSON pre-universo la define sobre 41 ventanas. No
se edita el pre-registro cerrado para corregirlo después de ver resultados. Si
la autopsia se archiva, debe usar los campos literales `windows`, `tested` y
`fraction`, o abrir una v2 con la definición corregida; el estudio nuevo reporta
ambas fracciones para que la conclusión no dependa de esa ambigüedad.

## Reproducibilidad

El JSON nuevo guarda `meta.evidence.run_id`, hashes de código, configuración y
datos, y una entrada en `docs/evidence/runs.jsonl`. El Markdown repite el comando
y la procedencia. El JSON viejo no se sobrescribe: la ruta por defecto de
`pares stability` cambia a `..._universe.json` cuando el filtro de universo está
activo.
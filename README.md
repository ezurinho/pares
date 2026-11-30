# Pares

Arbitraje estadístico sobre pares de cripto. Solo `paper`: no hay ninguna ruta de
ejecución real en este repositorio, y `live_enabled` no puede activarse sin una
aprobación explícita fuera de banda.

El proyecto está en construcción. Hoy existen la **Fase 1** (datos), el tablero de
lectura, la **selección de pares por ventana** y un primer **walk-forward OOS**
con costes, funding y benchmark nulo. La corrida inicial no muestra edge; el
detalle está en [docs/studies/walkforward_okx_perp_2023-01-01_41w.md](docs/studies/walkforward_okx_perp_2023-01-01_41w.md).

## Qué hace hoy

- Descarga velas de 1 h de spot y perp en OKX, y una segunda fuente (Gate) para
  BTC como control cruzado de precios, con reanudación idempotente.
- Guarda todo en un lake Parquet inmutable (`data/lake/...`) con escritura atómica
  y deduplicado por `open_ts`.
- Pasa un gate de calidad: cobertura, huecos, duplicados, barras planas,
  alineación a la grilla, *funding* (tolera una liquidación perdida) y divergencia
  entre venues. Los outliers se miden y se reportan, pero no bloquean la admisión.
- Sirve un tablero local en `127.0.0.1:8088` con precios, funding, base entre
  venues y el estado de cada serie.
- Dibuja la **red de pares**: correlación de retornos diarios entre los 23
  símbolos, calculada del lake, con el ranking de los pares más acoplados.
- Sirve el panel de **selección de pares**: embudo, tabla con β, β_TLS, q,
  half-life, ADF/KPSS y flags, y selector de reporte por ventana. Lee el JSON
  de screening vía `/api/screen`; si no hay corrida guardada, lo dice.
- Selecciona pares por ventana con el pipeline de la Fase 2: pre-filtro de
  correlación diaria, Engle-Granger, ajuste OU con half-life, confirmación
  ADF/KPSS del spread, chequeo de `β_OLS` contra `β_TLS` y corrección de
  Benjamini-Hochberg sobre todos los pares evaluados. Deja un JSON con cada par
  y cada etapa en `data/reports/`.
- Filtra el universo de cada ventana con la regla del diseño: snapshot de
  `instruments` de OKX (`listTime`, tick, lot, `ctVal`), listado ≥365 d, ADV
  30 d del perp ≥25 M USD y spot+perp disponibles. El reporte incluye el
  universo usado y el motivo de cada exclusión.

Sin datos inventados: si una serie no existe, el tablero lo dice.

![Red de pares del tablero](docs/network.png)

*23 símbolos y 54 enlaces a 90 días, con el ranking de los pares más acoplados.*

La captura se regenera con `make screenshot`, con el tablero corriendo; la
primera vez descarga un Chromium headless (~280 MB) fuera del proyecto.

## Arranque

Requiere Python 3.12 y [uv](https://docs.astral.sh/uv/):

```bash
curl -LsSf https://astral.sh/uv/install.sh | sh
```

```bash
uv sync --extra dev                 # dependencias
uv run pares backfill --from 2023-01-01 --timeframe 1h
uv run pares verify-data
uv run pares instruments            # snapshot de instruments para el filtro
uv run pares screen --from 2023-01-01 --days 180
uv run pares serve                  # http://127.0.0.1:8088
uv run pytest
```

`screen` aplica el filtro de universo por defecto; `--no-universe-filter` corre
sin él para diagnóstico y `--snapshot` elige un snapshot concreto. `pares
instruments --venue gate` guarda el segundo snapshot (Gate no publica `listTime`;
sirve para tick/lot/ctVal).

`make test`, `make verify`, `make screen` y `make serve` hacen lo mismo. Si `uv`
no está en el `PATH`, el Makefile usa `./.tools/uv` cuando existe.

`backfill` es reanudable: se puede cortar y relanzar sin duplicar ni perder lo
descargado. `--symbols BTC,ETH` limita el universo; `--venue gate` cambia la fuente.

### Corrida nocturna

`deploy/systemd/` trae un timer de usuario que actualiza el lake y vuelve a pasar
el gate cada noche. Es lo que mantiene el tablero al día sin intervención:

```bash
mkdir -p ~/.config/systemd/user
cp deploy/systemd/pares-nightly.* ~/.config/systemd/user/
systemctl --user daemon-reload
systemctl --user enable --now pares-nightly.timer
systemctl --user list-timers pares-nightly.timer
```

El lake y los reportes viven en `data/`, fuera de git: un clon limpio arranca con
el lake vacío y lo llena con `backfill`.

## Diseño

```
config/         settings, universe (23 símbolos), costs, strategy
src/pares/
  venues/       OKX y Gate: límites, paginación, parseo
  lake/         writer atómico, reader por rango
  quality/      gate de admisión y reporte
  api/          API de solo lectura para el tablero
  evidence.py   inventario, freeze, hashes y registro de corridas
  shadow.py     cohortes prospectivas y liquidación paper
  backtest/positive_control.py  control sintético del motor
web/            tablero sin build: HTML, CSS y JS nativo + uPlot
docs/evidence/  freeze activo, archivo histórico y runs.jsonl
data/           lake, reportes y ledger (fuera de git)
```

Reglas del sistema, fijadas en `config/strategy.yaml`:

| Regla | Valor |
| --- | --- |
| Entrada | `\|z\| ≥ 2,0` |
| Salida | `\|z\| ≤ 0,5` |
| Stop | `\|z\| ≥ 3,5` |
| Time-stop | 7 días |
| Pares simultáneos | 5 |
| Kill por drawdown | 1.000 USD (5 % de 20.000) |
| Gate estadístico | Hurst off · HL ≤ 5 d (techo 8 d) · EG A→B · β divergente excluida ([detalle](docs/decisions/gate-2026-11-28.md)) |
| Universo | listado ≥365 d · ADV 30 d ≥25 M USD · spot+perp ([detalle](docs/roadmap.md#3-universo-por-liquidez-y-listado)) |

La neutralidad es dollar-neutral; el beta se estima en la ventana IS y se congela
para el OOS. Los costes incluyen fees maker/taker, slippage, funding y borrow
(`config/costs.yaml`).

## Hoja de ruta

Las ideas de seguimiento, ordenadas por valor —del walk-forward con costes al
panel de selección en el tablero— están en [docs/roadmap.md](docs/roadmap.md).
El resto de la lista sigue siendo propuesta; #1, #4 y #5 ya tienen una primera
corrida y #12 está cerrada.

## Estudios

- [Estabilidad 2026-11-29 (gate 5 d y universo actual)](docs/studies/stability-2026-11-29.md):
  41 ventanas IS con el filtro de listado/ADV por ventana, persistencia,
  Jaccard, sensibilidad, nulo con factor común y potencia. La corrida vigente
  deja 54 pares distintos, ninguno en ≥30 % de las ventanas, 29/41 vacías y
  148/202 pares testeados que nunca pasaron; el JSON está en
  `data/reports/stability_okx_perp_2023-01-01_41w_universe.json`.
- [Estudio previo de estabilidad (pre-universo, con errata)](docs/studies/stability-2026-11-28-errata.md):
  corrida histórica de 15 símbolos fijos y HL ≤30 d; el original se conserva
  para el pre-registro y la errata explica por qué no decide la persistencia.
- [Repetición de estabilidad 2026-11-29](docs/decisions/stability-rerun-2026-11-29.md):
  alcance de la corrida con gate de 5 d, resultado negativo y relación con el
  pre-registro de autopsia.
- [Basis y funding carry 2026-11-29](docs/decisions/basis-carry-2026-11-29.md):
  evaluación separada; la regla incondicional y las colas diarias no cubren los
  costes y la cobertura de funding es corta, así que la línea de carry queda
  prospectiva, paper, pre-registrada y no activa con
  [pre-registro propio](docs/preregistration-basis-carry.md).
- [Basis en colas y dislocaciones 2026-11-29](docs/studies/basis-tails-2026-11-29.md):
  diagnóstico separado; las colas diarias no pagan 34 pb y las dislocaciones
  horarias con salida fija no son una regla robusta. Una salida por banda deja
  mediana agregada positiva en el holdout, pero el contraste pareado por entrada
  no muestra mejora típica, se apoya en muy pocos eventos del lado alto (la
  fija 50/8 tiene los mismos con mejor mediana) y el lado bajo no tiene colchón;
  sigue siendo post-hoc y no es confirmación. La revisión de ejecución no confirma el
  floor de 4 pb: la pata spot es mucho más fina que la del perp, una parte
  grande de los eventos tiene tick mayor que un fill y el slippage con ADV por
  pata crece con el tamaño; con el proxy trailing, la mayoría de los eventos no
  habría pasado el filtro de ADV. Los números están en el estudio. **No se
  pre-registra: la línea se cierra como hipótesis operable y queda como
  evidencia negativa; 75/8 queda como referencia de reapertura condicionada a
  datos de ejecución.** No se mezcla con el carry.
- [Pre-registro cerrado de la autopsia del walk-forward](docs/preregistration-autopsy.md):
  cinco diagnósticos de lectura sobre la evidencia existente, reglas de decisión
  y regla de archivo. No autoriza variantes nuevas.

## Control positivo del motor

Antes de interpretar el walk-forward real, el motor debe recuperar un edge que
sabemos que está ahí. El control genera un panel sintético determinista con un
par A–B cointegrado (β=1, half-life 2 d), lo pasa por el **mismo screen** y lo
simula con el **mismo motor y costes**:

```bash
pares positive-control
```

El panel cruza el pipeline real, no una copia: snapshot de instruments, reglas
de universo, `prepare_windows`, `daily_closes`, screen, `load_market` y el mismo
engine con kill activo. Usa por defecto el plan real de 41 ventanas × 30 d OOS,
con 180 d IS y paso de 30 d; `pares walkforward` le pasa además su plan efectivo,
su mercado y su estado de `--kill/--no-kill`, y el control ejecuta `run_study`
con base, estrés, delay y bootstrap. `--seed` permite repetirlo con otra semilla
y `--no-save` evita escribir el JSON. El comando independiente usa el plan
completo por defecto.

El control exige que A–B pase el gate en la mayoría de las ventanas (y que no
aparezcan pares ajenos en ningún shortlist), que β y la half-life se recuperen,
que haya al menos 10 trades, que el neto supere costes, que el kill no se
dispare y que el resultado siga positivo con slippage estresado. Comprueba que
cada fill sea el open de su propia barra (no el close de la señal) y muta todas
las barras desde la última entrada exigiendo que **ninguna** entrada cambie de
timestamp ni de z. El panel sin el edge plantado no debe seleccionar A–B ni
producir operaciones. El JSON queda en `data/reports/controls/` y no entra en
el inventario de trials. Los planes que no son la referencia 41×30 perp se
marcan como **diagnóstico** y no se presentan como autopsia certificada.

Si el control falla, `pares walkforward` se detiene antes de leer el lake y la
autopsia real **no se interpreta**. Cuando pasa, el resultado del control se
guarda dentro del payload del walk-forward (`positive_control`) y se imprime en
la sección «Control positivo sintético» del Markdown, para que el reporte real
sea auditable junto con el OOS. El control no lee el lake, no toca el registro
de evidencia y no envía órdenes.

## Evidencia limpia (paper)

El paquete de evidencia no cambia el gate, el universo ni la estrategia:

```bash
pares evidence freeze          # fija YAML, código y docs/preregistration.md
pares evidence verify          # detecta cambios de configuración o código
pares evidence inventory       # cuenta trials y procedencia en data/reports/

# abrir una cohorte nueva en la frontera, antes del primer cierre OOS
pares evidence shadow open --start "<fecha-de-corte>"
pares evidence shadow settle   # solo liquida cuando la ventana ya cerró
pares evidence shadow book     # prospectivas y ensayos, separados
```

`freeze` escribe `docs/evidence/freeze.json` y un archivo histórico en
`docs/evidence/freezes/`. El shadow exige que el freeze sea anterior al inicio
OOS y que no exista ninguna barra OOS observada al abrir; una ventana pasada
solo se puede ensayar con `--allow-complete`, queda marcada como `rehearsal` y
no entra en los totales prospectivos. Cada reporte nuevo guarda hashes de
configuración, código, archivos del lake y pre-registro, y se anota en el
registro append-only `docs/evidence/runs.jsonl`. Los reportes viejos sin esos
hashes se muestran como sin procedencia, no se completan retroactivamente. Todo
sigue en `paper`: no hay ruta de órdenes reales.

## Carry paper (pre-registrado)

La línea de carry spot/perp tiene su propio pre-registro y no comparte el
walk-forward de pares. El colector es de bajo costo: lee solo el lake local, no
descarga datos, no abre posiciones y no envía órdenes.

```bash
pares carry status
pares carry collect --dry-run          # calcula sin escribir
pares carry collect                    # preflight si no hay activación
```

Mientras no exista `docs/evidence/carry-activation.json`, las marcas van a
`data/carry/preflight/marks.jsonl` y son diagnóstico, no observaciones de la
cohorte. La activación se escribe solo con un comando explícito y `--confirm`:

```bash
pares carry activate --first-data-ts 2026-12-07T00:00:00Z --confirm
```

Ese comando no se ejecutó: la cohorte sigue `preregistered`. La activación exige
un lunes 00:00 UTC, checkout limpio, pre-registro con hash estable y al menos una
serie con cobertura de funding ≥95 %. Con activación, las marcas oficiales van a
`data/carry/cohort/marks.jsonl`; una marca anterior a `first_data_ts` se rechaza.
Cada marca guarda `funding_expected` y `funding_actual` como conteos de pagos en
la ventana diaria; la tasa realizada se conserva aparte en `funding_rate_sum`.
Además incluye `run_id`, `commit` y hashes de la configuración y de los archivos
del lake usados. Cada corrida deja un manifiesto en `data/carry/<fase>/runs/` y
una entrada en `docs/evidence/runs.jsonl`; las de preflight se marcan como no
pre-registradas. Como la activación exige un checkout limpio, ese registro debe
estar commiteado antes de activar. Si una corrida encontró un
`coverage_gap` porque el lake aún no tenía un precio, una corrida posterior con
el dato real lo completa y anota `revision`; una marca completa no se sobrescribe.

## Límites verificados de las fuentes

Comprobados contra la API en vivo, no contra la documentación:

- OKX: 300 velas por request, 20 req/2 s, *funding* de 3 meses.
- Gate: 999 puntos por request en spot, *funding* de 180 días (limita la
  antigüedad de `from`, no el ancho del rango), 2.000 puntos en futuros.
- El intervalo de *funding* no es fijo: hay contratos de 4 h y de 8 h, así que se
  infiere de los datos.

## Alcance

Esto es investigación, no una recomendación de inversión. El sistema se detiene en
`paper` hasta que el OOS y una corrida en vivo sobre el VPS lo validen.

## Licencia

MIT. Ver [LICENSE](LICENSE).

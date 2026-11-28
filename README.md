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
web/            tablero sin build: HTML, CSS y JS nativo + uPlot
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

- [Estabilidad y calibración de la selección](docs/studies/stability-2026-11-28.md):
  screening en 41 ventanas IS, persistencia, Jaccard, sensibilidad a los
  umbrales, nulo con factor común y potencia. Se reproduce con
  `pares stability`; el JSON queda en `data/reports/`.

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

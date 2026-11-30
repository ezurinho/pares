# Errata — Estudio de estabilidad 2026-11-28

El [estudio original](stability-2026-11-28.md) se conserva **byte a byte** porque
es uno de los insumos congelados de
[`docs/preregistration-autopsy.md`](../preregistration-autopsy.md). No se edita:
su hash `0c4e33bf…` sigue siendo el que declara el pre-registro.

Ese texto describe el estado del 2026-11-28. En particular, la frase «no se
re-corrieron» y las cifras de 15 símbolos fijos con HL ≤30 d ya no describen la
evidencia vigente. El 2026-11-29 se ejecutó una repetición explícita con gate de
5 d y universo por ventana; sus resultados están en
[`stability-2026-11-29.md`](stability-2026-11-29.md) y su JSON en
`data/reports/stability_okx_perp_2023-01-01_41w_universe.json`.

Para decidir persistencia se usa el estudio nuevo. El original queda como
comparación histórica y como input del pre-registro de la autopsia, no como
estado actual del universo ni del gate.
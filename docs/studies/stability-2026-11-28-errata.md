# Errata — Estudio de estabilidad 2026-11-28

The [original study](stability-2026-11-28.md) is preserved **byte by byte** because it
is one of the frozen inputs of
[`docs/preregistration-autopsy.md`](../preregistration-autopsy.md). It is not edited:
your `0c4e33bf…` hash is still the one declared by the pre-registration.

That text describes the status of 2026-11-28. In particular, the phrase “did not run”
and the figures for 15 fixed symbols with HL ≤30 d no longer describe the current
evidence. On 2026-11-29 an explicit repetition was executed with a 5 d gate and universe
per window; its results are in [`stability-2026-11-29.md`](stability-2026-11-29.md) and
its JSON in `data/reports/stability_okx_perp_2023-01-01_41w_universe.json`.

To decide persistence, the new study is used. The original remains as a historical
comparison and as input to the autopsy pre-record, not as the current state of the
universe or the gate.

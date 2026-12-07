# Stability replay — 2026-11-29

**Status:** closed. **Mode:** paper (`live_enabled=false`). **Request:** re-run the
stability of 41 windows with a 5 d gate and universe per window, to replace the
pre-universe figures before deciding persistence.

## What ran

```bash
./.tools/uv run pares stability --from 2023-01-01 --windows 41 \
  --universe-filter --grid --null-reps 100 --power-reps 30 --placebo-reps 20 \
  --report docs/studies/stability-2026-11-29.md \
  --output data/reports/stability_okx_perp_2023-01-01_41w_universe.json
```

The run uses `max_half_life_days=5`, the listing/ADV/spot+perp filter at the start of
each IS window and the 3/5/8 sensitivity grid. The JSON from the previous run was left
intact in `data/reports/stability_okx_perp_2023-01-01_41w.json`; the new one lives in
the suffix `_universe.json`.

## Resultado

41 windows, 23 declared, effective union of 21 symbols and first window of
13. 13. Of 210 union combinations, 202 made it to the test family and 8 did not.
54 different pairs passed; **none in ≥30%** of the 41 windows. The maximum is DOT–ARB,
4/41 (9.8%) and 4/18 (22.2%) of the windows in which it was tested. SOL–ADA 1/41,
AVAX–DOT 1/41, NEAR–UNI 0/41 and ETH–XRP 0/41. There were 29/41 windows without any
pairs and a maximum of 19 pairs in one window.

**Decision:** There is no persistent pair that justifies freezing a portfolio. The
2-pair set from the first window is still a walk-forward candidate, not a stable
portfolio. Negative persistence with both readings of the denominator.

## Relationship with autopsy pre-registration

[`docs/preregistration-autopsy.md`](../preregistration-autopsy.md) prohibits new
variants and retains its own inputs. This replay was explicitly requested **outside**
that pre-registration: it is not used for D1–D5, it does not change its rules, and it
does not replace its files. The pre-universe JSON and the 2026-11-28 study retain their
hashes.

There is a known discrepancy in D4: the text says that `fraction` uses the denominator
`tested`, but the pre-universe JSON defines it over 41 windows. The closed
pre-registration is not edited to correct it after seeing results. If the autopsy is
archived, you must use the literal fields `windows`, `tested`, and `fraction`, or open a
v2 with the corrected definition; The new study reports both fractions so that the
conclusion does not depend on that ambiguity.

## Reproducibilidad

The new JSON stores `meta.evidence.run_id`, code, configuration and data hashes, and an
entry in `docs/evidence/runs.jsonl`. The Markdown repeats the command and provenance.
Old JSON is not overwritten: the default path of `pares stability` changes to
`..._universe.json` when the universe filter is active.

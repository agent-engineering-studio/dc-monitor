# Plan: the range of an estimate limited by a documented maximum (#197)

## Contract

- `allocate` in `pipeline/estimate.py`: same signature. When `p.high > cap`, the whole range is multiplied by `cap / p.high`.
- `calibration.range_scale` in `sites_XX.geojson`: that factor (0–1), or `null` when no maximum applies. The field is absent in snapshots older than this change, which is how the card tells them apart (R6).
- `capped_at_mw` (the central value was above the maximum) and `range_limit_mw` (the high value was) keep their meaning. `sites_capped` lists every site whose estimate a maximum reduced.
- `web/declared.js`: with `range_scale`, the limit key is `calib.scaled` or `calib.scaledElectric`; `web/facts.js` maps it to `say.how.scaledCap` or `say.how.scaledCapElectric`.

## Tasks

One lead, no agents: the change is small and its parts depend on each other.

- [x] T1 (R1, R2, R3, R4): rule in `pipeline/estimate.py`, comment in `pipeline/config.py`, tests in `tests/test_allocation.py` and `tests/test_declared.py`.
- [x] T2 (R5, R6): `web/declared.js`, `web/facts.js`, `web/steps.js`, `web/i18n/`, with their tests.
- [x] T3 (R7): methodology pages, `docs/` and `docs/en/`; the Eni entry in `docs/esempio.json` recomputed with the rule from its own figures.
- [x] T4 (R1–R7): full tests, a run for Italy before and after, browser check of the Eni card in both languages, `check-spec`.

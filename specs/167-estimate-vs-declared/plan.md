# Plan: estimates and declared data (#167)

## Contract

- `pipeline/analysis.py`: `without_declared(sites, features, ci, a, national_mw, excluded, declared, site_ci, energy, idle) -> None`. For each site whose declared power or consumption is used, it repeats the estimate without that site's own data and writes `estimate_without_declared` in its properties: `{it_mw: {low, central, high}}` when the power is declared, `{mwh_y: {low, central, high}}` when the consumption is, always with its `confidence` (P2). Never read by the engine.
- `pipeline/run.py`: calls it for Italy only and writes `declared_comparison: {"performed": true}` in the summary. Data published before this change have no such field: the page then hides the section.
- `web/compare.js`: pure functions. `comparisons(p) -> [{what: "power" | "energy", declared, estimate, change, inside}]`; `compared(features) -> [{p, rows}]`, largest ratio first, so double and half count the same. `section(summary, features) -> null | {total, sites}`. `inside` uses the figures shown: declared MW as the source gives it, range with one decimal; whole MWh.
- `pipeline/publish.py` rejects a comparison without a valid range or reliability.

## Tasks

All by the lead, in order: they share `run.py`, `app.js` and the texts.

- [x] T1 (R1, R6, R7): calculation, run and publish check; `tests/test_estimate_vs_declared.py`; Italian run before and after.
- [x] T2 (R2, R3, R4, R5): `compare.js`, site card, panel section, texts; tests with Node; browser check.
- [x] T3 (R8): `dati/file.md`, `riferimenti/calcolo.md`, `riferimenti/interfaccia.md` in both languages; `.claude/rules/`.
- [ ] T4: full tests, ruff, strict docs build, independent review, `check-spec`, pull request.

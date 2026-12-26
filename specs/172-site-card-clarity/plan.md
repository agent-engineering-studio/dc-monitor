# Plan: site card (#172)

## Contract

- `web/steps.js`: `steps(p, summary)` returns `[{key, origin, unit, value: {low, central, high}, how}]`; `unused(p)`, `megawattScale(list, other)`, `airScale(umol, span, limit)`.
- `web/facts.js`: `seenBy(p)`, `missingOf(p, summary)`, `airCell([lon, lat])`.
- Gaps page on one site: `#IT/sito/<id>`, `parseHash` returns `site`; `siteEstimate(p)` repeats the card's figures.

## Tasks

All by the lead: the tasks share `web/app.js` and `web/i18n/`.

- [x] T1 (R1, R2, R3): steps and ranges on the card, `tests/test_site_steps.py`.
- [x] T2 (R4, R5, R6, R8, R9): satellite block, `tests/test_site_facts.py`, methodology pages.
- [x] T3 (R7): NO₂ cell on the map, same cell as the pipeline.
- [x] T4 (R10, R11): count on the card, gaps page on one site, `tests/test_gaps_page.py`.
- [x] T5 (R12, R13): both languages, documentation, browser check, no change to `pipeline/` or data files.

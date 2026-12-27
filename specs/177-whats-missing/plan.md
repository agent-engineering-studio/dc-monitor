# Plan: "Cosa manca" (#177)

## Contract

- `web/charts.js`, pure functions: `datumBars(feats, summary)`, `regionGrid(feats, summary)`, `calcBoxes(feats, summary)`, `pair(feats)`, `knownCount(p, summary)`, `knownClass(p, summary)`, `regionTotals(feats, summary)`, `spanAt(range, max)`; `spanBar(range, max)` draws. Nothing here estimates: sums come from `web/sums.js`.
- `web/countries/XX.json`: `recipients.<id>` keeps `title` (used by the Excel and CSV files) and gains `holder` (it/en). `request`, `lang`, `ask`, `basis`, `by`, `everywhere`, `how`, `party`, `skipped` go.

## Tasks

- [x] T1 (R2–R6, R10–R12, R14): `web/charts.js` with `tests/test_charts.py`. Lead.
- [x] T2 (R1–R7, R9): `web/cosa-manca.html` and `.js`, redirect from `lacune.html`, `tests/test_gaps_page.py`. Lead.
- [x] T3 (R8, R14): letters and Word template removed from `web/gaps.js`, `web/facts.js`, country packs, `scripts/`, tests. Lead.
- [x] T4 (R10–R13): map panel and colours in `web/index.html`, `web/app.js`. Lead.
- [x] T5 (R15): texts, styles for both themes and sizes, checked in headless Chrome. Lead.
- [x] T6 (R1, R8, R15): README, wiki, screenshots and `.claude/rules/web.md`. Lead.

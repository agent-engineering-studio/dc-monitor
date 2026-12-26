---
paths:
  - "web/**"
---

# Map and pages

- MapLibre GL JS map with no build step, on a self-hosted PMTiles background. Libraries in `web/vendor/`, texts in `web/i18n/`.
- The site card separates by provenance what is estimated, measured by the satellite (land and air, never CO₂) and declared by a source. `web/facts.js` chooses the sentences (issue #113) and `web/steps.js` the steps of the estimate and the scales of the charts (issue #172), as pure functions. Missing data are only counted on the card; the gaps page opened on the site lists them. `pipeline/workbook.py` repeats its rules on missing data and a test compares them: change them together.
- `web/territory.js`: the chosen territory (region, province, municipality) and its total, as pure functions (issue #115).
- `web/sums.js`: the range of a subset of sites, identical to `analysis.subset_powers` in the pipeline: change them together.
- `web/compare.js`: declared value next to what the model would give without it (issue #167), as pure functions. Declared is never called measured, no average error, and inside or outside follows the figures shown.
- The NO2 layer is always on, with the line saying that it does not show data centre emissions.
- `web/lacune.html`, `web/gaps.js` and `web/countries/`: gaps page (issues #113 and #127): data already available, missing data with the state of the search (`datumState` in `web/facts.js`), one request per recipient. Laws, recipients and texts live in the country pack. A register is public only with its official page; otherwise it is "not verified", never "absent".
- `web/manifesto.html` and `web/manifesto-en.html` (issue #128): the manifesto, one short text. Only "A che punto siamo" (where we stand) is counted from the data (`declaredCounts` in `web/gaps.js`). `dati-aperti.html`, `open-data.html` and `MANIFESTO.md` are redirects. The OpenStreetMap guide is in `docs/contribuire.md`; how to fill the signals is in `docs/algoritmi/criticita.md`.
- `web/report.html`: country report; numbers come from the calculation, and it is a draft until a person approves it.

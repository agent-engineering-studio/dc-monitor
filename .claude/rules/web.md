---
paths:
  - "web/**"
---

# Map and pages

- MapLibre GL JS map with no build step, on a self-hosted PMTiles background. Libraries in `web/vendor/`, texts in `web/i18n/`.
- The site card separates by provenance what is estimated, measured by the satellite (land and air, never CO₂) and declared by a source. `web/facts.js` chooses the sentences (issue #113) and `web/steps.js` the steps of the estimate and the scales of the charts (issue #172), as pure functions. Missing data are only counted on the card; the "What's missing" page opened on the site lists them. `pipeline/workbook.py` repeats its rules on missing data and a test compares them: change them together.
- `web/views.js` (issue #185): whether the card shows the before and after images. A missing image is said to be missing, never read as "no building".
- `web/territory.js`: the chosen territory (region, province, municipality) and its total, as pure functions (issue #115).
- `web/sums.js`: the range of a subset of sites, identical to `analysis.subset_powers` in the pipeline: change them together.
- `web/compare.js`: declared value next to what the model would give without it (issue #167), as pure functions. Declared is never called measured, no average error, and inside or outside follows the figures shown.
- The colour of the circles is chosen (issue #177): "Quanto ne sappiamo" by default, or "Aria della zona". The NO2 layer is shown only with the latter, with the line saying that it does not show data centre emissions.
- `web/cosa-manca.html`, `web/gaps.js`, `web/charts.js` and `web/countries/`: "What's missing" page (issues #113, #127 and #177): what is known and what is not, in charts, with the state of the search (`datumState` in `web/facts.js`) and who holds each figure. `web/charts.js` prepares the charts of the page and of the map panel as pure functions. Laws and bodies live in the country pack. No letters or request templates. A register is public only with its official page; otherwise it is "not verified", never "absent". `lacune.html` is a redirect.
- `web/manifesto.html` and `web/manifesto-en.html` (issues #128, #178 and #182): the manifesto, a general text anyone can sign. Legal duties (`#law`, with links to official texts), examples to follow (`#examples`) and requests (`#who`) stay in separate parts. Fixed text, no scripts and no counts; the share buttons are plain links with one text, repeated in `og:description`. The declared counts (`declaredCounts` in `web/gaps.js`) are in "What's missing" and in the map panel. `dati-aperti.html`, `open-data.html` and `MANIFESTO.md` are redirects. The OpenStreetMap guide is in `docs/contribuire.md`; how to fill the signals is in `docs/algoritmi/criticita.md`.
- `web/report.html`: country report; numbers come from the calculation, and it is a draft until published with the data.

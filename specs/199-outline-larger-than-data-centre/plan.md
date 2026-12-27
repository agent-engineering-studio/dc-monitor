# Plan: outlines larger than the data centre (#199)

## Contract

- `data_reference/site_areas.csv`: `osm_id,area_m2,source_url,source_title,published_date,quote,read_at,checked_at,note,note_en`. An empty `checked_at` means no effect.
- `pipeline/areas.py`, pure: `parse(text) -> list[dict]`, `why_unused(row, site) -> str` (empty if usable), `attach(sites, rows) -> (per_site, unmatched)`, `apply(sites, per_site)` sets `Site.area_m2`, `write(features, per_site)`, `sources(per_site)`.
- `Site.area_m2: float | None`: the documented area. `estimate.raw_power_mw` uses it in place of `footprint_m2`; every calculation goes through that function. On a campus it is the area of the lot, so the 30% share still applies.
- Published field `documented_area`: null, or `area_m2`, `status` (`used`/`excluded`), `reason`, source, quote, dates and notes. `footprint_m2` stays the mapped area.
- `verify.building_check(series, rules, kind="building")`: a vegetated campus is "non_verificabile"; its English reason starts with "the outline is a plot of land", which the page reads to name the cause.
- Page: step key `areaDoc`, sentence `say.how.areaDoc`, block `area.*`, cause `lot`.

## Tasks

All by the lead, in order.

- [x] T1 (R1, R2, R7): `verify.py`, tests on known series, the recorded OVH series and a bundle.
- [x] T2 (R3, R5, R6): `areas.py`, `osm.py`, `estimate.py`, `run.py`, `config.py`, reference file, tests.
- [x] T3 (R4): `facts.js`, `steps.js`, `gaps.js`, `app.js`, texts, workbook, tests.
- [x] T4: `docs/` in both languages and `.claude/rules/pipeline.md`.
- [x] T5 (all): new Italian calculation; differences shown to the maintainer before any data pull request.

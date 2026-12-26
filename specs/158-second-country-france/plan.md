# Plan: a second country, France (#158)

## Contract

- `data_reference/national_consumption.csv`, one row per country: `country,twh_low,twh_high,year,perimeter,perimeter_en,source_title,source_title_en,source_url,license,license_en,license_url,read_at,quote`. A row with a missing value, a non-https source or `low > high` is ignored.
- `pipeline/national.py`: `parse_consumption(text) -> dict[str, list]`, `consumption(country, table=None) -> list`.
- `summary_XX.json` gets `national_consumption` only when the country has one: `[{twh: {low, high}, year, perimeter, perimeter_en, source_title, source_title_en, source_url, license, license_en, license_url, read_at, quote}]`, one item per source. It never reaches `estimate()`.
- The figure is for the whole country: a box (`pipeline/zone.py`) drops it, and the page hides it when a territory is chosen.
- `config.MAINLAND` and `osm.mainland(sites, country) -> (inside, left_out)`; `outside_mainland` in the summary, only for countries in the table.
- `pipeline/boundaries/genera.py`: `extract()` strips codes and maps Natural Earth's codes to ISO 3166-2; output `regions_FR.geojson`, same shape as Italy's.
- `web/countries/FR.json`: same shape as `IT.json`, `lang: "fr"`, no `registers` entry without an official page.

## Tasks

- [x] T1 (R5): boundary codes and `regions_FR.geojson`; `pipeline/boundaries/`, `tests/test_boundaries.py`. Lead.
- [x] T2 (R1, R2, R4, R10): consumption file, reading, summary field, zone; `data_reference/`, `pipeline/national.py`, `pipeline/run.py`, `pipeline/zone.py`, `tests/test_national.py`. Lead.
- [x] T3 (R2, R3, R4, R6, R10): map page and interface texts; `web/index.html`, `web/app.js`, `web/i18n/`. After T2. Lead.
- [x] T4 (R7, R8): official pages read, then the French pack; `web/countries/FR.json`, `web/gaps.js`, `tests/test_gaps_page.py`. Research by an agent, texts by the lead, letters checked by a person who reads French. After the registers work of #113 is merged, because it edits the same test file.
- [x] T5 (R1, R2, R6, R9, R10): guide `docs/riferimenti/nuovo-paese.md`, `calcolo.md`, `docs/dati/file.md`, `docs/dati/potenza-nazionale.md`, English twins, `zensical.toml`. After T1–T4.
- [x] T6 (all): full tests, trial run for France, unchanged Italian summary, browser check in both languages, `check-spec`, `reviewer`. Lead.

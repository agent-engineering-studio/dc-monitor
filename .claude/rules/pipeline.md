---
paths:
  - "pipeline/**"
  - "data_reference/**"
  - "db/**"
  - "scripts/calibrate_rules.py"
  - "scripts/probe_cdse.py"
---

# Pipeline, reference data and archive

## Estimate

- `pipeline/config.py`: all assumptions of the estimate (density, load, PUE). They are declared choices.
- `pipeline/osm.py`: Overpass reading, geometry, removal of double counting.
- `pipeline/carbon.py`: carbon intensity by country (Ember via Our World in Data) and, for Italy, corrected by region with ISPRA factors (`data_reference/regional_ci_IT.csv`, issue #14).
- `pipeline/estimate.py`: deterministic engine for power, energy, emissions and calibration, with documented maximums and unattributed power (`allocate`).
- `pipeline/declared.py` and `data_reference/declared_power.csv`: power declared by operators and eligibility rules. A value limits the estimate only if it is a documented maximum checked by a person, never if it is a target or a minimum (issue #103).
- `analysis.without_declared` (issue #167): the estimate of a site without its own declared data, one site at a time, for comparison only. The engine never reads it.
- `pipeline/service.py` and `data_reference/service_status.csv` (issue #140): a site opened after the scenario date, or still under construction, counts as zero only with a quoted source and a person's approval (`checked_at`). Its power stays unattributed and the other sites do not change. The zero is not an estimate: every page and file says so.
- `pipeline/areas.py` and `data_reference/site_areas.csv` (issue #199): the area of a data centre from a source, where the outline on OpenStreetMap covers more than the data centre. It replaces `footprint_m2` in the estimate only if smaller and approved by a person (`checked_at`); `footprint_m2` stays the mapped area. Use `raw_power_mw`, never the footprint, to get a site's power.
- `pipeline/national.py`: national totals, with their source in `data_reference/national_it_mw.csv`, and official consumption figures (`national_consumption.csv`, issue #158), shown next to the estimate and never read by it. How to add a country: `docs/riferimenti/nuovo-paese.md`.
- `pipeline/analysis.py`: aggregates, sensitivity, scenarios on one site (`SCENARIOS`, assumptions separate from the estimate), value checks and comparison between runs, as pure functions. Region boundaries are in `pipeline/boundaries/`.
- `pipeline/zone.py`: the installation's zone (issue #115), a box read from `DC_MONITOR_BBOX`. The calculation stays national; the API filters what it shows. The range of a subset of sites is in `analysis.subset_powers` and, identical, in `web/sums.js`: change them together.
- `pipeline/places.py`: region, province and municipality of each site from OpenStreetMap administrative boundaries, in any country (issue #113); levels in `PLACES`. It does not touch the estimate.

## Cited facts and searches

- `pipeline/cited.py`: operator, opening date and cited power (issue #126) from `calibration_sites.csv` and `declared_power.csv`, next to the OSM data and never in its place. `python -m pipeline.cited --country IT` adds them to data already computed and stops if a declared power or consumption would change the estimate.
- `pipeline/searches.py` and `pipeline/air_stations.py`, with `declared_energy.csv` and `source_searches.csv` in `data_reference/` (issue #126): declared consumption, searches already made and the nearest ARPA Lombardia NO2 station. Only an eligible consumption, checked by a person, replaces the site's computed energy. "Not found" says where we looked, never that the data does not exist.
- `pipeline/propose_power.py`: protected reading of a source and checks on power proposals (issue #91), written to `proposals/` in the data folder and never read by the estimate.
- `pipeline/ai.py`: checks on what the MCP client's model proposes (issue #91): schema, verbatim quotes, provenance. The project calls no model.
- `pipeline/coverage.py` and `data_reference/known_sites.csv`: OSM coverage against data centres known from sources with a compatible licence. Candidates do not enter the estimate.
- `pipeline/osm_bot.py` (PR #186): the only code that writes to OpenStreetMap, `operator` only. Off unless `DC_MONITOR_OSM_TOKEN` and `DC_MONITOR_OSM_DISCUSSION` are set; only scheduled worker jobs and a person run it, never the MCP server or the weekly check.
- `pipeline/osm_gaps.py` (issue #183): what is missing on OpenStreetMap for each site, outlines already drawn around points, and the task file `osm_tasks_XX.geojson` that a person loads into MapRoulette. The estimate does not read them, no code writes to OpenStreetMap, and declared or cited values never enter the task file.

## Satellite

- `pipeline/s5p.py`, `pipeline/sentinel2.py`: requests to the Copernicus Data Space Statistical API, with token renewal, retry on 429 and 5xx, and a count of processing units.
- `pipeline/verify.py`: rules for the verification status (pure functions), monthly observation register, incremental collection and series for the site card charts (`site_chart`, issue #57).
- A campus is never refuted by vegetation (issue #199): its outline is a plot of land, mostly not built. `building_check` needs the site's kind.
- `pipeline/built.py` (issue #183): for sites whose building Sentinel-2 cannot check, two ready-made Copernicus maps (land cover 2020, building height 2021) read within 50 m. A separate clue: it changes neither the status nor the estimate. No valid height pixel means "not covered" unless buildings exist within 1 km; a failed read is `non_letto`, never "absent".
- `pipeline/views.py` (issue #185): Sentinel-2 images before and after the works, for sites with a month of vegetation removal and a footprint of at least 1500 m². One clear day each, never a mosaic, so the date is real. They change neither the status nor the estimate. A saved image is kept and a failed read leaves the previous one: never rewrite unchanged images every month.
- `pipeline/calibration.py`, `scripts/calibrate_rules.py` and `data_reference/calibration_sites.csv`: threshold tuning on sites with a known history and negative controls (issue #4). Documented opening dates enter the NO2 comparison. NDVI thresholds are tuned; NO2 thresholds remain an assumption, because no on-site combustion case is available to test them.
- `scripts/probe_cdse.py`: repeats the trial against the real Copernicus service. Observed costs and behaviour are in `docs/riferimenti/verifica.md`.
- `pipeline/no2_layer.py`: monthly Sentinel-5P NO2 images for the map layer (issue #7), written with `--no2-layer` and served by the API. The browser never talks to Copernicus.
- `pipeline/verification_bundle.py`: verification results for installations without Copernicus credentials (issue #56). It carries observations, never verdicts, and is always validated before loading.
- `pipeline/criticality.py`: site criticality on the map (issue #82): signals from pure functions, NO2 of the air around sites from the register or Sentinel-5P. They say where data is missing, never how much a site emits. `docs/algoritmi/criticita.md` explains how to fill each one.

## Personal mode

- `pipeline/zonal.py` and `data_reference/zones_IT.csv` (issue #73): hourly intensity by zone from ENTSO-E with the user's token. Hourly series stay in `data/personal/` and never enter public files. Only yearly and monthly averages by zone are published, from `data_reference/zonal_IT_<year>.json` (issue #81), and they do not enter the ODbL ZIP.

## Running, storing, publishing

- `pipeline/run.py`: run for one country; writes `data/sites_XX.geojson`, `data/summary_XX.json` and `data/analysis_XX.json`.
- `pipeline/run_all.py`: several countries with resume, and the world summary.
- `pipeline/paths.py`: data folder (issue #88): `DC_MONITOR_DATA`, then `$DATA_ROOT/dc-monitor`, then `data/`. If the disk is missing it stops and creates nothing.
- `pipeline/store.py` and `db/migrations/`: PostGIS archive with history (asyncpg, no ORM). The connection comes only from `DC_MONITOR_DATABASE_URL`.
- `pipeline/jobs.py` and `pipeline/worker.py`: job queue in PostGIS and execution, one worker only (issue #89). Every month one job per country with a draft report; every year Ember, a check of the reference files and, in personal mode, ENTSO-E averages as a proposal. It does not approve reports and does not write to `data_reference/`.
- `pipeline/scheduler.py`: monthly run without a database, and the single round that the worker reuses.
- `pipeline/mcp_server.py`: local MCP server (issue #90) on 127.0.0.1. It reads from the database, queues jobs, prepares the snapshot and records the client's proposals. It approves nothing and never reads `personal/`, because what it returns reaches the model provider.
- `pipeline/report.py` and `web/report.html`: country report with numbers from the calculation and a checked assisted comment; a draft in the data folder. `publish.py` puts it in the snapshot, and the person who merges the data pull request approves it (issue #203).
- `pipeline/export.py`: public data download.
- `pipeline/workbook.py` and `workbook_texts.json` (issue #129): Excel file of a region, composed from published data with no further calculation. Empty means "not known", never zero; no ENTSO-E averages. Its rules on missing data repeat `web/facts.js` and a test compares them: change them together.
- `pipeline/publish.py`: public snapshot in `pages/data/` (issue #85), the only passage to GitHub Pages: closed list of allowed files, checks, publication history and manifest. Never copy files into that folder by hand.
- `pipeline/opendata.py` (issue #113): open data register by region in `pages/data/opendata/`, composed by `publish.py` from the same data. The file to be completed contains only what identifies the site, never our cited data. One folder for every region with at least one site, in the countries of `COUNTRIES`.

# Plan: close the satellite blind spots and propose missing data to OpenStreetMap (#183)

## Contract

Site properties, all optional. Absent means "not read", never "nothing there".

- `built`: `{"land_cover": {"result", "year", "read_at"}, "height": {"result", "year", "read_at"}}`.
  `result` is `presente`, `assente`, `non_coperto` (height only) or `non_letto`.
- `osm_missing`: ordered list from `outline`, `name`, `operator`, `levels`. `levels` is not asked for a campus
  perimeter, where the tag does not belong, nor for a point whose containing outline already has it.
- `osm_candidates`: point sites only, `[{"osm_id", "contains", "distance_m", "area_m2", "levels"}]`, containing
  outlines first. An empty list means "looked and found none".

Summary: `built` and `osm_gaps`, national counts, dropped by `zone.summary`.

- `pipeline/built.py`: `request(layer, lon, lat, radius_m)`, `classify_land(payload)`,
  `classify_height(near, wide)`, `attach(features, token, previous, read, today, log)`.
  Both layers are fixed editions: a reading from the previous run is kept while site position and edition match.
  Height with no valid pixel near the site is `assente` only if the product has buildings within 1 km,
  otherwise `non_coperto`. After three failures in a row on one map its remaining sites are `non_letto`.
- `pipeline/osm_gaps.py`: `query(points)`, `parse(payload, points)`, `missing(props, tagged)`, `attach(features, live, tagged)`,
  `tasks(country, features, generated_at)`.
- File `osm_tasks_XX.geojson`: FeatureCollection, one point per site with something missing.
- `web/gaps.js`: `blindCauses(feats)`, `builtCounts(feats)`, `osmGaps(feats)`, `osmEdit(id)`, pure.

## Tasks

- [x] T1 (R2, R3): `pipeline/built.py`, `config.BUILT`, sources, `tests/test_built.py`. Lead.
- [x] T2 (R4, R5, R7, R8): `pipeline/osm_gaps.py`, `config.OSM_GAPS`, `tests/test_osm_gaps.py`. Lead.
- [x] T3 (R2-R8): `run.py`, `publish.py`, `zone.py`. Lead.
- [x] T4 (R1, R3, R5, R6, R8, R9): `web/gaps.js`, `web/cosa-manca.*`, `web/i18n/*`, `tests/test_gaps_page.py`. Lead.
- [x] T5 (all): `docs/riferimenti/`, `docs/contribuire.md`, English twins, `.claude/rules/`. Lead.
- [x] T6: live reading on the published sites, `check-spec`, `reviewer`, pull request. Lead.

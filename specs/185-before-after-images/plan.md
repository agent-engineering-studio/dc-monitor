# Plan: before and after satellite images in the site card (#185)

## Contract

- `pipeline/config.py`: `VIEWS` (half side, pixels, gain, season, minimum footprint, clear share, failures, maximum bytes).
- `pipeline/views.py`: pure `eligible(props)`, `seasons(built_since, today)`, `best_day(payload)`, `outline(rings, bbox)`,
  `clear_request(bbox, year)`, `image_request(bbox, day)`; `attach(features, rings, token, previous, out_dir, today, ask, draw, log)`.
- Site property `views`, only for eligible sites: `{bbox, settings, outline: [[[x, y], …], …], before, after}`. `before` and
  `after` are `{day, read_at}` or null. `outline` is in thousandths of the image, from its top left corner.
- Files `views/XX_<site id>_<YYYY-MM-DD>.png`, 100 × 100 pixels. Summary block `views`: `{performed, sites, read, kept, failed}`.
- API: `GET /api/countries/{country}/sites/{osm_id}/views/{day}.png`, saved by `scripts/build_pages.py`.
- `web/views.js`: pure `pair(props)` → `null` (no section), `{missing: true}` or `{before, after, outline, years}`.

## Tasks

- [x] T1 (R1, R3, R4, R5, R8): `config.py`, `views.py`, `run.py`, `tests/test_views.py`, recorded fixture. Lead.
- [x] T2 (R7, weight): `publish.py`, `api/main.py`, `build_pages.py`, their tests. Lead.
- [x] T3 (R2, R5, R6, R9): `web/views.js`, `web/app.js`, `web/style.css`, `web/i18n/*.json`, page test. Lead.
- [x] T4 (R6, sources): documentation in both languages and `.claude/rules/`. Lead.
- [x] T5: trial on the real service, screenshots, full suite. Lead.

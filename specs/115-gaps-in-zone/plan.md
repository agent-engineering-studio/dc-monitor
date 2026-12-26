# Plan: gaps by territory inside the box (#115)

Implements [spec.md](spec.md). Branch `gaps-zone-115`. Done by the lead: the pieces are small and share one contract. An independent review closes the work.

## Contract

- `summary.zone.areas`, only with a box: `{area: {"sites": N, "municipalities": {town: N}}}`, with the sites mapped in the whole country for each area that has a site in the box. Keys are `code`, or `name` where there is no code; the first level is the region, or the province where regions are missing, as in `web/gaps.js`.
- `zone.areas(inside, features) -> dict` in `pipeline/zone.py`, pure.
- `summary.zone.unplaced_outside`: sites outside the box without a region or a municipality. They may belong to a territory shown, so page and Excel file say that its total may be higher.
- `coverage(summary, feats, region, town) -> {n, of} | null` in `web/gaps.js`: null without a box, without the count, or when the territory is whole.
- `letters({..., area: {region, municipality}})`: adds `request.part` of the pack after the list of sites when the list is partial. Every recipient follows the chosen territory, the one named in the opening of the letter.
- `readme_rows(name, n, summary, lang, total=None)` in `pipeline/workbook.py`.

## Tasks

- [x] T1 (R2, R7): `pipeline/zone.py`, `tests/test_zone.py`. Lead.
- [x] T2 (R2, R4, R7): `web/gaps.js`, `web/countries/*.json`, `tests/test_gaps_page.py`. Lead.
- [x] T3 (R1, R2, R3, R6, R8): `web/lacune.html`, `web/lacune.js`, `web/i18n/`. Lead, checked in the browser.
- [x] T4 (R5, R7, R8): `pipeline/workbook.py`, `pipeline/workbook_texts.json`, `tests/test_workbook.py`. Lead.
- [x] T5 (R8): `docs/riferimenti/installazione.md`, `docs/riferimenti/interfaccia.md` and their twins. Lead.
- [x] T6 (all): full tests, `check-spec`, independent review, pull request.

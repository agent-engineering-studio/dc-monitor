# Plan: close the satellite blind spots (#183)

## Contract

`pipeline/osm_missing.py` (missing, query, pick, attach, tasks), `pipeline/osm_bot.py` (plan, settings, apply, run),
`web/gaps.js` (osmMissing, osmEditUrl, blindCauses). Site property `osm_candidates`: list, or null when not read.

## Tasks

- [x] T1 (R1, R9): satellite section split by cause. Lead.
- [x] T2 (R4, R5, R8): missing items and candidate buildings. Lead.
- [x] T3 (R6, R7): site view, edit link, task file. Lead.
- [x] T4 (R10, R11): OpenStreetMap writer, off by default, run by the worker. Lead.
- [x] T5 (R12): wiki page and community post. Lead.
- [ ] T6 (R2, R3): CLMS built-up reading. Waits for access to the service to be tried; separate pull request.

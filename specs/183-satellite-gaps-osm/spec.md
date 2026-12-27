# Close the satellite blind spots and propose missing data to OpenStreetMap

Date: 2026-12-27. Base commit: b971010. Issue: #183. Status: draft.

## Why

The "What's missing" page lists two satellite limits and stops there. In the published snapshot (72 Italian
sites):

- building not checkable: 38 sites (24 mapped as a point, 14 with a footprint under 1000 m²);
- air not comparable before and after opening: 69 sites (65 under 20 MW estimated; 4 missing an opening date
  or enough months).

A reader needs to know what would close each limit, and a mapper needs to know what is missing on each site.

## Requirements

- R1. In the satellite section of "What's missing", each limit is split by cause, with its count, and says
  what can close it, or that no open data does.
- R2. For each site whose building is not checkable, the pipeline reads the Copernicus Land Monitoring
  Service layer "Impervious Built-up 2021" (10 m) and records whether built surface is present: within 50 m
  of a point (assumption), or inside a small footprint. Three values: present, absent, not read.
- R3. The result of R2 is shown as a separate fact with its reference year. It changes neither the
  verification status nor the estimate, and never says that the built surface is the data centre.
- R4. For each point site, the pipeline looks in OpenStreetMap for building outlines that contain the point
  or lie within 50 m (assumption) and records them as candidates. The estimate does not read them.
- R5. For each site, the pipeline records what is missing on OpenStreetMap: outline, name, operator,
  `building:levels`. Generators are not listed as missing: their absence may be true.
- R6. The site view lists those items, the candidate outlines of R4, and a link that opens the object in the
  OpenStreetMap editor, with the existing rules for mappers (no protected maps, nothing invented).
- R7. The monthly run writes a GeoJSON task file, one task per site with something missing, that can be
  loaded by hand into MapRoulette. No code writes to OpenStreetMap.
- R8. When a mapper completes an item, the next monthly run removes it from the page and from the task file
  with no other action.
- R9. The air limit says plainly that sites under the power threshold cannot be checked with open
  Copernicus data, and points to what can be known instead: the nearest official ground station, declared
  data, and generator registers.

## Acceptance

- R1, R9: test on the pure function with the published sites: causes add up to 38 and 69 in both languages.
- R2, R3: tests with recorded responses for present, absent and failed reading; a test shows status and
  estimate are identical with and without the reading.
- R4, R5: tests on a recorded Overpass response: point inside a building, building nearby, none.
- R6, R7: page test for the edit link; schema test for the task file; no HTTP write method towards
  openstreetmap.org in the code.
- R8: two runs on two recorded responses.
- On first real run, report how many of the 24 points have a candidate outline and how many of the 38 sites
  have built surface. Neither number is known today.

## Must not happen

- A built-surface reading presented as confirmation of a data centre or of its emissions (P1).
- A failed or missing reading shown as "no building" or "nothing missing" (P6).
- A declared or cited value copied into the task file as a value to paste into OpenStreetMap: the mapper
  checks the source and its licence.

## Decisions

- OpenStreetMap updates are assisted, not automatic (proposed by Claude, to be approved). The OSM Automated
  Edits code of conduct treats scripted or unreviewed changes as automated edits, which need a wiki page and
  community discussion first. Discarded: a bot account.
- CLMS built-up rather than Sentinel-2 NDVI around the point: it maps built surface, NDVI only the absence
  of vegetation. Discarded: Sentinel-1 (same 10 m, no gain on small footprints); GHSL (kept as the option
  for countries outside CLMS coverage).
- No new source for air. Sentinel-5P pixels are about 3.5 by 5.5 km; Sentinel-4 is hourly but under 8 km by
  design and its level 2 NO2 was not in the EUMETSAT Data Store on 2026-10-29; CAMS is a model at coarser
  scale. None separates a grid-fed data centre from its surroundings.

## Sources

- CLMS Impervious Built-up 2021, 10 m: https://land.copernicus.eu/en/products/high-resolution-layer-imperviousness/impervious-built-up-2021
  Licence: full, free and open with attribution and disclosure of changes
  (https://land.copernicus.eu/en/data-policy). Read 2026-12-27. Access method (WMS, download API) to be
  tried first: not tested.
- OSM Automated Edits code of conduct: https://wiki.openstreetmap.org/wiki/Automated_Edits_code_of_conduct,
  read 2026-12-27.
- Sentinel-4 resolution: https://space.oscar.wmo.int/instruments/view/sentinel_4, read 2026-12-27.
- Sentinel-4 release state (third-party report): https://github.com/jacobbieker/planetary-datasets/pull/212

## Out of scope

- Writing to OpenStreetMap, MapRoulette account or API integration.
- Changing verification statuses, thresholds or the estimate.
- Ground stations outside Lombardy (separate issue if wanted).

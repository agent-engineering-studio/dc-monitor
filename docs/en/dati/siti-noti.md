# Known sites

These are two small lists of data centres about which something is known from other sources. The first helps to see how many are missing from the map. The second, with the history of some sites, serves to test the satellite rules. Neither adds power to the estimate.

## In brief

- **Published by**: Wikidata, a free database linked to Wikipedia, for the first list. Press releases, news and industry directories for the second.
- **Address**: https://www.wikidata.org/ and https://github.com/agent-engineering-studio/dc-monitor/blob/main/data_reference/calibration_sites.csv
- **Registration**: not needed.
- **Key**: none.
- **Cost**: no payment.
- **Licence**: Wikidata is CC0 1.0, free without conditions. The calibration dates are cited each with its source.
- **How often it changes**: when someone runs the Wikidata command again or adds rows by hand.
- **Read on**: Wikidata 16 December 2026; calibration dates 23 December 2026, operators 25 December 2026.

## What it is for here

**Coverage.** [known_sites.csv](https://github.com/agent-engineering-studio/dc-monitor/blob/main/data_reference/known_sites.csv) is compared with [OpenStreetMap](openstreetmap.md). In the snapshot there are {{s:coverage.known|0}} known sites: {{s:coverage.presente|0}} present, {{s:coverage.generico|0}} generic (there is a building without the data centre tag) and {{s:coverage.assente|0}} absent.

**Calibration.** [calibration_sites.csv](https://github.com/agent-engineering-studio/dc-monitor/blob/main/data_reference/calibration_sites.csv) holds 59 facts on 24 sites: operator, start of works, entry into service, power, previous land use. It serves to check the [Copernicus](copernicus.md) thresholds. Where the source gives the month of entry into service, that date also enters the NO₂ comparison.

**Operator and opening.** From the same file a site's card takes the operator and the opening date, with the link to the source. They stand next to what OpenStreetMap says, never in its place. If the link between the source and the building is our inference, the card writes "perhaps" and the operator stays among the missing data.

The calculation is in [how it works](../come-funziona.md).

**Why not PeeringDB.** It is a much larger list, but its terms of use, read on 16 December 2026, forbid reproducing the data or passing it to third parties without written permission.

## How to get it

1. Update the Wikidata entries, with no key (today the command knows Italy only):

        python -m pipeline.coverage --refresh-wikidata IT

2. Other rows are added by hand, with an https source, licence and date read.
3. Run the pipeline:

        python -m pipeline.run --country IT --national-mw {{s:national_it_mw_reference|cmd}}

   To add only cited operators, openings and power to data already calculated, without redoing the estimate:

        python -m pipeline.cited --country IT

   The command updates the files, that is what goes on the site. A local map reading from the database shows them from the next calculation.

4. The comparison goes into `candidates_IT.json` and into the `coverage` field of the summary.
5. To repeat the calibration, without network:

        python -m scripts.calibrate_rules

## How the project uses it

The modules are [coverage.py](https://github.com/agent-engineering-studio/dc-monitor/blob/main/pipeline/coverage.py) and [calibration.py](https://github.com/agent-engineering-studio/dc-monitor/blob/main/pipeline/calibration.py).

A known site is:

- **present** if there is an OpenStreetMap data centre within {{c:COVERAGE.match_near_m|0}} m, or within {{c:COVERAGE.match_far_m|0}} m with at least {{c:COVERAGE.name_min_similarity|%}} of the words of name or operator in common;
- **generic** if there is only a building or an area without that tag within {{c:COVERAGE.generic_m|0}} m;
- **absent** otherwise. If there is a data centre nearby with another name, it is marked to be checked.

Generic objects are searched only when the pipeline reads OpenStreetMap live.

The second file has for each fact the sentence copied word for word. The collection of 23 December 2026 was done by a language model that read the sources; only some quotations are marked as checked again on the page. The calibration also uses 12 negative controls: fields, car parks and warehouses that are not data centres.

## If it is missing

- Without `known_sites.csv`, or without rows for a country, there is no coverage block and no candidates file. The estimate does not change.
- Without `calibration_sites.csv`, the NO₂ comparison takes as opening the month in which Sentinel-2 sees the vegetation disappear, which marks the start of works.
- If the generic objects cannot be read, a warning appears and the comparison goes on without them.

## Limits

- Two known sites say nothing about real coverage.
- Candidates are not copied into OpenStreetMap automatically: a person who has checked the site corrects it.
- Some calibration sources are directory entries, weaker than a press release.
- Many powers in that file are targets or are not stated as IT power: they do not enter the estimate.
- For the figures the estimate really uses, see [declared power](potenze-dichiarate.md).

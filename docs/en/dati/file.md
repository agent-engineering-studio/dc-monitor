# The data files

All the numbers on the map can be downloaded and reused, under the ODbL 1.0 licence and with the attributions in the [data licence](../licenza-dati.md). This page says what each file holds and what every field means. The terms are explained in the [glossary](../glossario.md).

## Where to start

For a spreadsheet or a map, the [ZIP package for Italy](https://agentengineering.it/dc-monitor/mappa/api/countries/IT/download.zip) is enough. It contains:

- `siti_IT.csv`: one row per site, to open in a spreadsheet. The columns are in Italian;
- `siti_IT.geojson`: the same sites with every field, for mapping programs;
- `riepilogo_IT.json`: totals, assumptions and sources;
- `LICENZA.txt`: licence and attributions to reproduce.

The package leaves out the averages by bidding zone, which cannot be distributed under the ODbL licence.

Those who write programs can read the single files, always at the same address:

- sites: [countries/IT/sites.json](https://agentengineering.it/dc-monitor/mappa/api/countries/IT/sites.json)
- summary: [countries/IT/summary.json](https://agentengineering.it/dc-monitor/mappa/api/countries/IT/summary.json)
- analysis: [countries/IT/analysis.json](https://agentengineering.it/dc-monitor/mappa/api/countries/IT/analysis.json)
- history: [countries/IT/history.json](https://agentengineering.it/dc-monitor/mappa/api/countries/IT/history.json)
- NO₂ images: [countries/IT/no2.json](https://agentengineering.it/dc-monitor/mappa/api/countries/IT/no2.json)

The same data, with the file names used below, are [in the repository](https://github.com/agent-engineering-studio/dc-monitor/tree/main/pages/data). Every past version can be consulted there.

## Common rules

- `low`, `central`, `high`: low, central and high value of the range. Quoting the central one without the other two removes essential information.
- `_en`: at the end of a field name, the English text. Without it the text is in Italian, and so are the codes: `coerente` (consistent), `molto bassa` (very low).
- `null`: the figure is not there. It does not mean zero.
- `performed`: whether that step was run. With `false` the other fields of the block are missing.
- `generated_at`: date and time of the calculation, in UTC. Months are written YYYY-MM.

## The sites: `sites_IT.geojson`

One element per site, with the position of its central point or of its mark on the map. `license` and `sources` are at the top of the file. Every site has these fields.

**What and where it is**

- `id`: the OpenStreetMap identifier: `n` for a point, `w` for an outline, `r` for a relation, then the number;
- `name`, `operator`: name and operator, as written on OpenStreetMap;
- `osm_url`: the page of the object on OpenStreetMap;
- `kind`: what is drawn: `building`, `campus` for the land, `point`;
- `footprint_m2`: area of the outline, zero for a point;
- `levels`: number of floors, if written on the map;
- `place`: where it is according to OpenStreetMap boundaries: `region`, `province` and `municipality`, each with name and code.

**The estimate**

- `it_mw`: IT power, in MW;
- `mwh_y`: electricity used in one year, in MWh;
- `tco2_y`: emissions of one year, in tonnes of CO₂;
- `ci_g_kwh`: grid intensity used for this site;
- `ci_zone`: average of the bidding zone, for comparison only: it does not enter the estimate. `zone` is the zone, `mean_g_kwh` the average, `year` the year;
- `confidence`: reliability: `alta` (high), `media` (medium), `bassa` (low), `molto bassa` (very low);
- `calibration`: the steps of the calculation: `geometry_mw` is the power derived from the area, `factor` the multiplier, `calibrated_mw` the result before limits. `capped_at_mw` is the documented maximum that reduced the central value, `cap_value_type` its kind, `range_limit_mw` the maximum that stopped the range;
- `sensitivity`: only if there is a scenario for the site: the assumed power, the reason and the values that would follow, in `scenario_it_mw` and `scenario_tco2_y`. It is not the estimate.

**What the operator declared: `declared`**

It is `null` for almost all sites. Where present, it contains:

- `it_mw`, `power_kind`, `pue`: the power in MW, whether it is that of the computers (`it`) or the total electrical one (`elettrica`), and the declared PUE;
- `value_type`: `installata` (installed), `a_regime` (at full build-out), `autorizzata` (authorised) or `obiettivo` (target);
- `perimeter`: whether it covers the building, a phase or the whole campus;
- `bound_kind`: whether the number is a minimum (`inferiore`), a maximum (`superiore`), an exact value (`puntuale`) or unknown (`non_noto`);
- `source_url`, `source_title`, `quote`: the source and the sentence copied word for word;
- `reference_date`, `published_date`, `read_at`: what date the figure refers to, when it came out, when it was read;
- `status`, `reason`: `used` if it replaces the estimate, `excluded` if not, and why;
- `cap`, `cap_reason`: whether it acts as a maximum for the estimate, and if not why;
- `scope_check`, `scope_note`, `scope_source_url`: `verificato` if a person checked that the figure is about this very site, with explanation and source;
- `others`: other values declared for the same site.

**The satellite checks: `verification`**

- `status`: `coerente` (consistent), `sottostimato` (underestimated), `smentito` (refuted) or `non verificabile` (not checkable). None confirms the estimated emissions;
- `building`: the check of the ground. `result` is `compatibile` (compatible), `non_costruito` (not built) or `non_verificabile` (not checkable), with the cause in `reason`. `ndvi_recent` is the recent average NDVI, `built_since` the month in which the ground stopped being vegetated;
- `no2`: the comparison of the air before and after opening. `result` is `anomalia` (anomaly), `nessuna_anomalia` (no anomaly) or `non_verificabile` (not checkable). `change` is the ratio of after to before: 1 means no change. `months_before` and `months_after` are the months used, `opened` the opening and `opened_source` where the date comes from: `dichiarata`, from a document, or `sentinel2`, seen by the satellite;
- `note`: a warning, if needed.

**Signals and nearby plants**

- `criticality`: the [signals](../algoritmi/criticita.md) of the site. `signals` lists them, `main` is the first by priority, `air_umol_m2` is the average NO₂ of the air of the area, not of the site;
- `onsite_generation`: the generators drawn on the map around the site: `count` how many, `by_class` of which kind, `sources` the energy sources, `declared_output` the power written on the map, `combustion` whether at least one burns something, `nearby_grid_plants` the grid power plants next to it.

## The summary: `summary_IT.json`

The country totals and everything needed to redo the calculation.

**The totals**

- `country`, `sites`, `sites_by_kind`: the country, how many sites and how many of each kind;
- `total_it_mw`: total IT power, in MW;
- `total_twh_y`: electricity of one year, in TWh;
- `total_mtco2_y`: emissions of one year, in millions of tonnes of CO₂;
- `method_note`: in two lines, what is included and what is not.

**The calibration**

- `raw_it_mw_from_geometry`: the sum of the sites from the area alone;
- `national_it_mw_reference`: the known national total, from a cited source;
- `calibration_factor_k`: the factor k that leads from one to the other;
- `sites_capped`, `max_site_factor`: the sites stopped by a documented maximum and the limit on the multiplier, if set;
- `unattributed_it_mw`, `unattributed_by_reason`: the power not attributed to any site, and why;
- `declared_power`: how many declared values were read (`rows`), used (`sites_used`) and excluded (`excluded`), how much power they cover (`it_mw`) and how much is left (`residual_it_mw`).

**The electricity**

- `carbon_intensity_g_kwh`, `carbon_intensity_year`: national average intensity and the year it refers to;
- `carbon_intensity_regional`: the correction by region: `ratios` says the multiplier for each, `reference_year` the year of the factors, `outside_regions` the sites outside every boundary;
- `carbon_intensity_zones`: the averages by bidding zone, yearly and monthly, for comparison only.

**How the sites were read**

- `osm_input`, `osm_timestamp`, `osm_elements`: where OpenStreetMap was read from, at what date and how many objects;
- `dropped_duplicates`: the duplicates removed, by kind;
- `onsite_generators`: the generators found and linked to sites;
- `places`: for how many sites region, province and municipality were read;
- `coverage`: how many data centers known from other sources are also on OpenStreetMap;
- `changes`: sites new, gone and with a changed status since the previous calculation;
- `run_id`: the number of the run in the archive.

**Checks, assumptions and sources**

- `verification`: observed period (`from`, `to`, `last_month`), thresholds used (`rules`), number of sites per status (`by_status`), origin of the data (`mode`, `bundle`), opening dates used (`openings_used`, `openings_read_at`), use of the service (`cdse_usage`) and checksum of the published observations (`published_sha256`);
- `criticality`: how many sites have each signal (`by_signal`), how many none (`none`) and the thresholds (`thresholds`);
- `no2_layer`: months available for the NO₂ images;
- `assumptions`: the [assumptions of the estimate](../riferimenti/calcolo.md): density, floors, built share of campuses, power of a point, load, PUE;
- `sources`: every source with licence, attribution, address and read date;
- `license`: the licence of the data produced.

## The analysis: `analysis_IT.json`

The same numbers, grouped. How to read them is explained in [Analysing the results](../algoritmi/analisi.md).

- `calibrated`: whether the values are calibrated on the national total;
- `total`, `mapped`, `unattributed_it_mw`, `unattributed_by_reason`: the country total, the part assigned to sites and the part left out;
- `by_operator`, `by_kind`, `by_confidence`, `by_region`: the groups, by operator, kind, reliability and region. Each has `label`, `sites`, power, emissions and `share`, from 0 to 1;
- `concentration`: the share of emissions of the largest sites: `top` says how many are counted;
- `sensitivity`: how the results change when moving one assumption at a time (`param`), with and without calibration;
- `scenarios`: the "what if?" tests on a site, with the values of the estimate (`baseline`) and those of the assumption (`scenario`);
- `checks`: the values to recheck by hand: `check` says which rule was triggered, `value` the value, `limit` the threshold;
- `compared_with_previous`: the sites new, gone or changed beyond the threshold `min_change`;
- `limits`: the thresholds used in this file;
- `country`, `sources`, `license`: as in the summary.

## The other files

- `observations_IT.json`: the Copernicus observations around the sites, month by month. `ndvi` is the ground series, `no2_ratio` the ratio of NO₂ over the site to that of the surroundings, `ok` says whether the month is used. They are not measurements of emissions;
- `no2_IT.json`: the index of the monthly NO₂ images: box (`bbox`), months (`months`), colour scale (`stops`) and unit. The PNG images are in the `no2/` folder;
- `history_IT.json`: one entry for every publication: the totals in `runs` and the estimate of every site in `sites`;
- `candidates_IT.json`: the data centers known from other sources, compared with OpenStreetMap. Those missing from the map do not enter the estimate;
- `manifest_IT.json`: size and checksum (`sha256`) of the files, and version of the program that produced them.

## Before reusing them

- Write that they are **estimates** and give the range.
- For a single site the value is very uncertain: the national total is sounder.
- Do not compare two sites to say who pollutes more: the difference may come from how they are drawn on the map.
- Cite dc-monitor, the date of the calculation and the attributions in the [data licence](../licenza-dati.md).

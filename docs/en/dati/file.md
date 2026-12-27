# The data files

The numbers on the map can be downloaded and reused under the ODbL 1.0 licence, with the attributions in the [data licence](../licenza-dati.md), except the averages by bidding zone. This page says what each file holds and what every field means. The terms are explained in the [glossary](../glossario.md).

## Where to start

For a single region there is an Excel file. Choose the region on the [map](https://agentengineering.it/dc-monitor/?lang=en) or on the [What's missing](https://agentengineering.it/dc-monitor/mappa/cosa-manca.html?lang=en) page and press "Download … as Excel", with the name of the region. Inside you find:

- **Read me**: date, licence and how to read the numbers;
- **Sites**: one row per site with all known data. Every estimate has its low, central and high values, and its reliability;
- **Sources by figure**: the exact sentence each cited value comes from, with its address;
- **Missing data**: what each site lacks, where the search stands and whom to ask;
- **Fields**: what each column means, in English and in Italian;
- **Licences**: how to cite each source.

An empty cell means "not known", never zero. The file exists only for regions with at least one site on the map.

To put the data in a public body's portal there is the [open data register](registro.md), with CSV files and a template to complete.

For the whole country, the [ZIP package for Italy](https://agentengineering.it/dc-monitor/mappa/api/countries/IT/download.zip) is enough. It contains:

- `siti_IT.csv`: one row per site, to open in a spreadsheet. The columns are in Italian;
- `siti_IT.geojson`: the same sites with every field, for mapping programs;
- `riepilogo_IT.json`: totals, assumptions and sources;
- `LICENZA.txt`: licence and attributions to reproduce.

In the CSV `tipo` (kind) is `building`, `campus` or `point`. `potenza_dichiarata_limite` says whether the operator's value is a minimum or a maximum, `potenza_dichiarata_uso` whether in the estimate it replaces (`sostituisce`), limits (`limita`) or does not count (`nessuno`). `consumo_dichiarato_uso` says the same of the yearly consumption. `stato_verifica` (check status) can also be `non eseguita` (not run).

The package and the Excel files leave out the averages by bidding zone, which cannot be distributed under the ODbL licence. They are in the single files below, in the fields `ci_zone` and `carbon_intensity_zones`: remove them before redistributing.

Those who write programs can read the single files, always at the same address:

- sites: [countries/IT/sites.json](https://agentengineering.it/dc-monitor/mappa/api/countries/IT/sites.json)
- summary: [countries/IT/summary.json](https://agentengineering.it/dc-monitor/mappa/api/countries/IT/summary.json)
- analysis: [countries/IT/analysis.json](https://agentengineering.it/dc-monitor/mappa/api/countries/IT/analysis.json)
- history: [countries/IT/history.json](https://agentengineering.it/dc-monitor/mappa/api/countries/IT/history.json)
- NO₂ images: [countries/IT/no2.json](https://agentengineering.it/dc-monitor/mappa/api/countries/IT/no2.json)

The history address gives only the country totals. The whole files, with the names used below and every past version, are [in the repository](https://github.com/agent-engineering-studio/dc-monitor/tree/main/pages/data).

## Common rules

- `low`, `central`, `high`: low, central and high value of the range. Quoting the central one without the other two removes essential information.
- `_en`: at the end of a field name, the English text. Without it the text is in Italian, and so are many codes: `coerente` (consistent), `molto bassa` (very low).
- `null`: no value. Usually the figure is missing; in some fields it means the case does not apply, for example no limit in `capped_at_mw`, or ground already built when observations began in `built_since`. It does not mean zero. A missing name or operator is an empty text instead.
- `performed`: whether that step was run. With `false` the other fields of the block are missing.
- `method`, `note`, `attribution`: at the top of a block: how it was calculated, a warning and the citation the source requires.
- `generated_at`: date and time of the calculation, in UTC. Months are written YYYY-MM.

## The sites: `sites_IT.geojson`

One element per site, with the position of its central point or of its mark on the map. `license` and `sources` are at the top of the file. Every site has these fields.

**What and where it is**

- `id`: the OpenStreetMap identifier: `n` for a point, `w` for an outline, `r` for a relation, then the number;
- `name`, `operator`: name and operator, as written on OpenStreetMap. If the operator is missing, the owner is used;
- `osm_url`: the page of the object on OpenStreetMap;
- `kind`: what is drawn: `building`, `campus` for the land, `point`;
- `change`: only if the site changed since the previous calculation: `kind` is `nuovo` (new) or `stato_cambiato` (status changed), `status_before` is the earlier status;
- `footprint_m2`: area of the outline, zero for a point;
- `documented_area`: `null`, or the area of the data centre according to a source, when the outline on the map is larger. `area_m2` is the value, `status` says whether the estimate uses it in place of `footprint_m2` (`used`) or not (`excluded`), `reason` why it does not. Then the source (`source_url`, `source_title`), the date it came out (`published_date`), the exact sentence (`quote`), the reading date (`read_at`), the day a person approved it (`checked_at`) and the notes;
- `levels`: number of floors, if written on the map;
- `place`: where it is according to OpenStreetMap boundaries: `region`, `province` and `municipality`, each with name and code.
- `cited`: operator (`operator`) and opening (`in_service`) from cited sources, with quote, address and reading date. `site_link` says whether the link with the building is certain (`certo`) or probable (`probabile`); `others` lists further operators of the same building. Empty if there is nothing.

**The estimate**

- `it_mw`: IT power, in MW;
- `mwh_y`: electricity used in one year, in MWh;
- `tco2_y`: emissions of one year, in tonnes of CO₂;
- `ci_g_kwh`: grid intensity used for this site;
- `ci_zone`: average of the bidding zone, for comparison only: it does not enter the estimate. `zone` is the zone, `mean_g_kwh` the average, `year` the year;
- `confidence`: reliability: `alta` (high), `media` (medium), `bassa` (low), `molto bassa` (very low);
- `calibration`: the steps of the calculation: `geometry_mw` is the power before calibration, from the area or, for a point, from a value equal for all, `factor` the multiplier, `calibrated_mw` the result before limits. `capped_at_mw` is the documented maximum that reduced the central value, `cap_value_type` its kind, `range_limit_mw` the maximum that is the high value of the range, `range_scale` how much it reduced the three values;
- `sensitivity`: only if there is a scenario for the site: the assumed power (`it_mw`), the name (`name`), the reason (`reason`), the source (`source_url`) and the values that would follow, in `scenario_it_mw` and `scenario_tco2_y`. `moved_mw` is the power taken away from the site, `id` and `version` identify the scenario. It is not the estimate.
- `estimate_without_declared`: only if the site has a declared value used in the estimate: what the model would give without that value, with its range. `it_mw` is there when the power is declared, `mwh_y` when the consumption is, `confidence` is the reliability of that estimate. It is for comparison and is not part of the calculation.

**What the operator declared: `declared`**

It is `null` for almost all sites. Where present, it contains:

- `it_mw`, `power_kind`, `pue`: the power in MW, whether it is that of the computers (`it`), the total electrical one (`elettrica`) or not stated by the source (`non_indicata`), and the declared PUE;
- `value_type`: `installata` (installed), `a_regime` (at full build-out), `autorizzata` (authorised), `obiettivo` (target) or `non_indicato` (not stated);
- `perimeter`: whether it covers the building, a phase or the whole campus;
- `bound_kind`: whether the number is a minimum (`inferiore`), a maximum (`superiore`), an exact value (`puntuale`) or unknown (`non_noto`);
- `source_url`, `source_title`, `quote`: the source and the sentence copied word for word;
- `reference_date`, `published_date`, `read_at`: what date the figure refers to, when it came out, when it was read;
- `status`, `reason`: `used` if it replaces the estimate, `excluded` if not, and why;
- `cap`, `cap_reason`: whether it acts as a maximum for the estimate, and if not why;
- `scope_check`, `scope_note`, `scope_source_url`: `verificato` if a person checked that the figure is about this very site, with explanation and source;
- `others`: other values declared for the same site.

**The cited public data**

These fields are there only where the figure was found. Only a consumption with `status` equal to `used` enters the estimate.

- `declared_energy`: the yearly consumption declared by the operator: `energy_mwh` in MWh, `pue`, `year`, `perimeter` what it covers, `status` (`used` if it takes the place of the calculated energy, `excluded` if not) with the reason in `reason`. Then the source (`source_url`, `source_title`), the verbatim sentence (`quote`), the read date (`read_at`), the check by a person (`scope_check`) and its reason in the two languages (`scope_note`, `scope_note_en`);
- `service`: `null` for the sites in the estimate. For a site not yet in service at the date of the estimate (`scenario_date`) it says why: `state` (`aperto_dopo`, opened later, or `in_costruzione`, under construction), `opened` the opening month, `state_date` the date of the source that says it is under construction, `partial` whether a part was already active, `site_link` how certain the link with the building is, `removed_mw` the power moved to the unattributed share. Then the source (`source_url`, `source_title`), the date it came out (`published_date`), the exact sentence (`quote`), the reading date (`read_at`), the day a person approved it (`checked_at`) and the notes. Its zero values are **not** an estimate of zero emissions;
- `air_station`: the nearest air quality station: `name` and `municipality` say which one, `distance_km` how far, `no2_ug_m3` the NO₂ mean of the year `year` in µg/m³, `hours` the valid hours, `url` the source. It is the air at that point, not the emission of the site. Without enough valid hours the mean is `null`.

**The satellite checks: `verification`**

- `status`: `coerente` (consistent), `sottostimato` (underestimated), `smentito` (refuted) or `non verificabile` (not checkable). None confirms the estimated emissions. A site marked `smentito` has its estimate set to zero;
- `building`: the check of the ground. `result` is `compatibile` (compatible), `non_costruito` (not built) or `non_verificabile` (not checkable), with the cause in `reason`. `ndvi_recent` is the recent average NDVI, `built_since` the month in which the ground stopped being vegetated;
- `no2`: the comparison of the air before and after opening. `result` is `anomalia` (anomaly), `nessuna_anomalia` (no anomaly) or `non_verificabile` (not checkable), with the cause in `reason`. `change` compares, after and before, the ratio of NO₂ over the site to that of the surroundings: 1 means the site did not change relative to its surroundings. `months_before` and `months_after` say how many months were used. `opened` is the month taken as the opening and `opened_source` where it comes from: `dichiarata`, from a document, or `sentinel2`, the month in which the satellite sees the vegetation disappear, that is the start of works;
- `note`: a warning, if needed.

**Signals and nearby plants**

- `criticality`: the [signals](../algoritmi/criticita.md) of the site. `signals` lists them, `main` is the first by priority, `air_umol_m2` is the average NO₂ of the air of the area, not of the site;
- `onsite_generation`: the generators drawn on the map around the site: `count` how many, `by_class` of which kind, `sources` the energy sources, `declared_output` the power written on the map, `combustion` whether at least one burns something, `nearby_grid_plants` the grid power plants next to it.
- `built`: only for sites whose building cannot be checked, what two Copernicus maps say within 50 m. `land_cover` is the land cover, `height` the building height. `result` is `presente` (present), `assente` (absent), `non_coperto` (the map does not reach there) or `non_letto` (not read); `year` is the year of the map, `read_at` the reading date. It is a clue: it does not say that the building is the data center;
- `views`: only for sites where the vegetation appears removed and whose footprint is at least 1500 m², the two Sentinel-2 images before and after the works. `before` and `after` have the day of the image (`day`) and the reading date (`read_at`), or `null` if the image is not available. `bbox` is the box in metres (EPSG:3857), `outline` the site outline in thousandths of the image from its top left corner, `settings` the rendering: half side in metres, pixels per side, brightening;
- `osm_missing`: what is missing on OpenStreetMap: `outline`, `name`, `operator`, `levels` (floors);
- `osm_candidates`: for sites mapped as a point, the buildings already drawn that contain it (`contains`) or lie within 50 m (`distance_m`), with the area `area_m2` and whether they already have the floors (`levels`). An empty list means there are none; if the field is absent, they were not read. The estimate does not use them;

## The summary: `summary_IT.json`

The country totals and everything needed to redo the calculation.

**The totals**

- `country`, `sites`, `sites_by_kind`: the country, how many sites and how many of each kind;
- `total_it_mw`: total IT power, in MW. With calibration the three values are equal: the national total is taken as given, which does not mean it is certain;
- `total_twh_y`: electricity of one year, in TWh;
- `total_mtco2_y`: emissions of one year, in millions of tonnes of CO₂;
- `method_note`: in two lines, what is included and what is not.

**The calibration**

- `raw_it_mw_from_geometry`: the sum of the sites' powers before calibration;
- `national_it_mw_reference`: the known national total, from a cited source;
- `national_consumption`: only for countries that have them, the list of data centre consumption figures estimated by official sources, each with range, year, perimeter, source, licence and quote. They are shown next to the estimate and are not part of the calculation;
- `outside_mainland`: only for countries with territories on another power grid, how many overseas sites are left out of the estimate;
- `calibration_factor_k`: the factor k that leads from one to the other;
- `sites_capped`, `max_site_factor`: the sites whose estimate a documented maximum reduced and the limit on the multiplier, if set;
- `unattributed_it_mw`, `unattributed_by_reason`: the power not attributed to any site, and why;
- `service`: the sites out of the estimate because they were not yet in service (`not_in_service`) at the date `reference_date`, the rows with no effect and why (`unused`), and the date of the last reading (`read_at`);
- `not_in_service_it_mw`: for each of these sites, by its code, the power in MW it would have had in the estimate;
- `declared_power`: how many declared values were read (`rows`), used (`sites_used`) and excluded (`excluded`), how much power they cover (`it_mw`), how much is left (`residual_it_mw`) and whether they exceed the national total (`exceeds_national_total`). `unmatched` lists those without a site on the map, `reference_date` is the date at which they are assessed, `schema` the version of the fields.
- `cited`: how many sites have data from cited sources (`sites`), how many an operator (`operator`), how many an opening date (`in_service`), and the date of the last reading (`read_at`).
- `declared_comparison`: only for Italy, `performed` says that the comparison between estimates and declared data was calculated;

**The electricity**

- `carbon_intensity_g_kwh`, `carbon_intensity_year`: national average intensity and the year it refers to;
- `carbon_intensity_regional`: the correction by region: `ratios` says the multiplier for each, `reference_year` the year of the factors, `sites` the sites corrected, `outside_regions` those outside every boundary;
- `carbon_intensity_zones`: the averages by bidding zone, yearly and monthly (`zones`) for the year `year`, for comparison only. `published` says whether they may be published.

**How the sites were read**

- `osm_input`, `osm_timestamp`, `osm_elements`: where OpenStreetMap was read from, at what date and how many objects;
- `dropped_duplicates`: the duplicates removed, by kind;
- `unusable_geometry`: how many OpenStreetMap data centres are left out because their outline cannot be read;
- `onsite_generators`: the generators found and linked to sites;
- `places`: for how many sites region, province and municipality were read (`read`), for how many the earlier ones were kept (`kept`), how many readings failed (`failed`) and how many sites have none (`missing`);
- `air_stations`: whether the stations were read (`performed`), for which year (`year`) and for how many sites (`sites`);
- `built`: the readings of the two Copernicus maps around the sites whose building cannot be checked. `performed` says whether there is at least one, `read` how many succeeded, `kept` how many were kept from an earlier run, `failed` how many did not succeed, `radius_m` the radius in metres;
- `osm_gaps`: the search for buildings around the sites mapped as a point, and the items missing on OpenStreetMap. `performed` says whether it succeeded for at least one point, `read` for how many points it succeeded, `failed` for how many it did not, `nearby_m` the maximum distance in metres, `missing` how many sites lack each item;
- `views`: the images before and after the works. `sites` says how many sites are suitable, `read` how many images were read in this run, `kept` how many were kept from an earlier run, `failed` how many were not read, because the service did not answer or there was no clear day;
- `declared_energy`: how many sites have a declared consumption (`sites`), how many use it in the estimate (`used`) and the consumptions left without a site (`unmatched`);
- `source_searches`: the searches for data already made: `scope` is the site, the code of a region, or `*` for the whole country, `datum` the figure looked for, `status` the outcome, `url` where, `checked_at` when, `note_en` what was found;
- `coverage`: how many data centers known from other sources are also on OpenStreetMap. Of the known sites (`known`) it says how many are `presente` (present), how many only a `generico` (generic) building and how many `assente` (absent); `share_mapped` is the share of those present, `generic_checked` whether generic buildings were searched for, `limits` the distances used, `sources` the sources;
- `changes`: sites new (`new`), gone (`gone`) and with a changed status (`status_changed`) since the previous calculation, of `previous_generated_at`;
- `run_id`: the number of the run in the archive.

**Checks, assumptions and sources**

- `verification`: observed period (`from`, `to`, `last_month`), thresholds used (`rules`), number of sites per status (`by_status`), origin of the data (`mode`, `bundle`), sites for which a documented opening date was used (`openings_used`) and the day those dates were read (`openings_read_at`), use of the service (`cdse_usage`) and checksum of the verification package, which is not among the published files (`published_sha256`);
- `criticality`: how many sites have each signal (`by_signal`), how many none (`none`) and the thresholds (`thresholds`);
- `no2_layer`: how many months of NO₂ images there are (`months`), the last one (`last_month`), those that failed (`failed`) and the use of the service (`cdse_usage`);
- `assumptions`: the [assumptions of the estimate](../riferimenti/calcolo.md): density, floors, built share of campuses, power of a point, load, PUE;
- `sources`: every source with licence, attribution, address and read date;
- `license`: the licence of the data produced.

## The analysis: `analysis_IT.json`

The same numbers, grouped. How to read them is explained in [Analysing the results](../algoritmi/analisi.md).

- `calibrated`: whether the values are calibrated on the national total;
- `total`, `mapped`, `unattributed_it_mw`, `unattributed_by_reason`: the country total, the part assigned to sites and the part left out;
- `by_operator`, `by_kind`, `by_confidence`, `by_region`: the groups, by operator, kind, reliability and region. Each has `label`, `sites`, power, emissions and `share`, the share of the IT power of the mapped sites, from 0 to 1;
- `concentration`: the share of emissions of the largest sites (`share`): `top` says how many are counted;
- `sensitivity`: how the results change when moving one assumption at a time (`param`), with and without calibration;
- `scenarios`: the "what if?" tests on a site, with the values of the estimate (`baseline`) and those of the assumption (`scenario`);
- `checks`: the values to recheck by hand: `check` says which rule was triggered, `value` the value, `limit` the threshold;
- `compared_with_previous`: the sites new, gone or changed beyond the threshold `min_change`;
- `limits`: the thresholds used in this file;
- `country`, `sources`, `license`: as in the summary.

## The other files

- `observations_IT.json`: the Copernicus observations around the sites, month by month. `ndvi` is the ground series, `no2_ratio` the ratio of NO₂ over the site to that of the surroundings, `ok` says whether the month has enough valid observations. They are not measurements of emissions;
- `views/`: the Sentinel-2 images before and after the works, 100 × 100 pixels of 10 m. The name has the country, the site and the day. They show the surface, not the emissions;
- `no2_IT.json`: the index of the monthly NO₂ images: box (`bbox`), months (`months`), colour scale (`stops`) and unit, mol/m². In the sites `air_umol_m2` is in millionths instead, µmol/m². The PNG images are in the `no2/` folder;
- `history_IT.json`: one entry for every publication: the totals in `runs` and the estimate of every site in `sites`. There `it_mw` is the central value alone, without a range;
- `candidates_IT.json`: the data centers known from other sources, compared with OpenStreetMap. Those missing from the map do not enter the estimate;
- `osm_tasks_IT.geojson`: one task for each site with something missing on OpenStreetMap, to be loaded by hand into MapRoulette;
- `manifest_IT.json`: size and checksum (`sha256`) of the files, and version of the program used to prepare the publication (`code_version`).

## Before reusing them

- Write that they are **estimates** and give the range.
- For a single site the value is very uncertain: the national total is sounder.
- Do not compare two sites to say who pollutes more: the difference may come from how they are drawn on the map.
- Cite dc-monitor, the date of the calculation and the attributions in the [data licence](../licenza-dati.md).

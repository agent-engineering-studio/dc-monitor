# dc-monitor

[Italiano](README.md) · **English**

Prototype of a site that maps data centers from OpenStreetMap and estimates their emissions, with Copernicus data as a verification layer. Pilot country: Italy. The structure is per country, so it extends to the world by repeating the same run.

The Italian README is the reference version; this translation follows it. If the two disagree, the Italian text prevails until the translation is updated.

## Project goal

Make the estimates of electricity use and of the related emissions of data centers verifiable, starting from Italy. Every number must be traceable to a source, a scope and declared assumptions. The [dc-monitor manifesto](MANIFESTO.en.md) sets out the project's commitments and the first milestone of the pilot.

## What it calculates, and what it does not

The headline number is an **estimate**, not a measurement. A data center pollutes mainly through the electricity it uses, and those emissions come out of the power plants that feed the grid, not out of the building. No satellite sees them above the site. For this reason the model has two layers kept apart.

**Layer 1, estimated.** For each site:

    emissions (t CO2/year) = IT power (MW) × load factor × PUE × 8760 h × grid intensity (g CO2/kWh) / 1000

It is a *location-based* estimate of emissions from electricity use (Scope 2). It does not include on-site generators, renewable energy purchase agreements, water, or the emissions embodied in construction and hardware.

**Layer 2, checked.** Copernicus does not confirm the estimated tonnes: it checks two ingredients of the calculation and can refute them. Each site receives a check status, described below. The satellite can set an estimate to zero or flag it as incomplete, never certify its value.

## Where the data come from

The list of sites comes from OpenStreetMap through Overpass, with the tags `telecom=data_center`, `building=data_center` and `industrial=data_centre` in both spellings. Licence ODbL 1.0, attribution "© OpenStreetMap contributors". Read date: the date of the OSM database reported by Overpass, 13 December 2026 for Italy. As an alternative to Overpass the pipeline reads a per-country OSM extract filtered with osmium (see "Input from an OSM extract with osmium"): same licence and same attribution, and the read date is the date of the extract, given with `--osm-date`.

Grid carbon intensity is Ember's yearly figure per country (CC BY 4.0), read from the Our World in Data energy dataset on GitHub. For Italy the 2025 value is 284.78 g CO2/kWh. Read date: the date the file was downloaded, recorded at every run.

For Italy the intensity is adjusted by region (issue #14), with ISPRA's emission factors for electricity consumption. The source is the report "Settore elettrico: emissioni di CO2 e altri impatti", 2026 edition (Rapporti 430/2026), table 2.3, year 2024. It is the column with foreign imports split between the two macro-areas, which ISPRA calls the more realistic one. Licence: "Riproduzione autorizzata citando la fonte" (reproduction authorised with the source cited). The values are in `data_reference/regional_ci_IT.csv`, read on 23 December 2026. The method used is called A: a site gets the latest Ember national intensity multiplied by the ratio between its region's ISPRA factor and the Italian one. In Lombardy, for example, 284.78 × 186.1 / 192.6 = 275.2 g CO2/kWh. This keeps the level of the latest year and takes from the regions only the relative difference. A site falling outside every region stays at the national average.

The regional factor accounts for the region's production, its exchanges with other regions and imports. It does so with the model ISPRA itself calls a "simplified conceptual" one, and the values change a lot from year to year: Lazio went from 330.9 g/kWh in 2023 to 174.2 in 2024. In regions rich in hydropower the factor is very low (Trentino-Alto Adige 29.7, Valle d'Aosta 6.4), because local production covers most consumption. The value stays annual. An intensity per bidding zone and per hour would require Terna's and ENTSO-E's generation-by-source data, which today cannot be republished without permission (see the "Open data" page).

The national IT power total is used for calibration and must be supplied by hand. For Italy the Data Center Observatory of the Politecnico di Milano reports 609 MW of IT capacity installed in 2025, a value read on 12 December 2026.

Satellite observations come from the Sentinel Hub Statistical API on the Copernicus Data Space Ecosystem: NDVI from Sentinel-2 (`sentinel-2-l2a`, 10 m pixels) and tropospheric NO2 from Sentinel-5P (`sentinel-5p-l2`, pixels of about 3.5 × 5.5 km). Free OAuth credentials are required.

Region boundaries, used for the regional intensity and for the aggregates of the analysis, come from Natural Earth, Admin 1 – States, Provinces at 1:10 million scale, version 5.1.2, public domain, read on 16 December 2026. For Italy the units are Natural Earth's 110 provinces, each with the ISO code of its region; the region name comes from `pycountry`. The extracted file is `pipeline/boundaries/regions_IT.geojson` and is regenerated with `python -m pipeline.boundaries.genera <Natural Earth file> IT`. At 1:10 million scale coast and borders are approximated by a few hundred metres: a site on the coast or right at a border can fall outside every region or in the neighbouring one.

## How the power of a site is estimated

The power of individual data centers is not public and almost never appears in OSM. The model derives it from geometry, with three cases of decreasing reliability.

A mapped **building** counts as its footprint, multiplied by the number of floors (`building:levels`, one if missing), times an IT power density. A **campus** of which only the land is mapped counts as 30% of its area at the same density. A site mapped as a plain **point** receives a default power.

Double counting is removed before the estimate: a point inside a polygon is the same site mapped twice, and a campus containing mapped buildings is replaced by its buildings.

If the national total is known, the estimates are rescaled so that their sum matches that total. In that case OSM only decides how power is shared among sites, and the correction factor `k` in the summary says how far the assumed densities were from the real figure.

### Declared power

Where an operator has publicly declared the IT power of a site, the figure can replace the geometric estimate (issue #5). The data are in `data_reference/declared_power.csv`, one row per figure, filled in by hand from public sources that can be cited (press releases, permits, sustainability reports). Columns: OSM identifier; power in MW; kind of power (`it` or `elettrica`, electrical); type of value (`installata` installed, `a_regime` at full build-out, `autorizzata` permitted, `obiettivo` project target); perimeter (`edificio` building, `fase` phase, `campus`); declared PUE if any; reference date of the figure, distinct from the publication date; URL, title and a verbatim sentence of the source; read date; note. The last columns say how to read the value (issue #103): whether it is a minimum, a maximum or a point (`bound_kind`), whether a person has verified that it holds for the site and its configuration (`scope_check`), why and with which source.

A figure replaces the estimate only if it is eligible:

- it is IT power, not electrical;
- it is installed, not a project target, a permitted power or a full build-out power;
- it covers the same perimeter as the mapped site: a figure for one phase or one building does not hold for the whole campus;
- its reference date is not after the scenario date, 31 December 2025 like the national total, and not more than a year older;
- it has an https source.

A site with an eligible figure has **high** reliability: it uses the declared value as central with a ±10% range, and the declared PUE instead of the assumed one. Calibration spreads only the residual, the national total minus the declared figures, across the other sites; declared figures are never rescaled. If the declared figures exceed the national total, the other sites stay at the geometric estimate and the summary flags it (`declared_power.exceeds_national_total`). The thresholds are in `DECLARED` in `pipeline/config.py`.

An ineligible figure replaces nothing: the site stays an exploratory estimate, never a zero, and the card shows the source with the reason for the exclusion. The summary lists the excluded figures with their reason and the rows that match no site.

Today the file holds two figures, neither of which is an installed power.

- **Noviglio** (way 945724439). Compass's press release of 8 August 2022, read again on 24 December 2026, says the site "aims to support 48MW+ of IT load with construction to begin in 2023". It is a target for the whole campus, and the "+" makes it a minimum: it neither replaces nor limits the estimate. The power installed at the end of 2025 is not documented, and the data center has only been in service since September 2026, after the scenario date: the MW that calibration assigns to it come from the area drawn in OSM and may be too many. The EIA documents for the extension (procedure 13383, 10 of 161 read) give the thermal power of the emergency generators, about 113 MW for the first building and 226 MW with the second: they are not IT power.
- **Eni Green Data Center** in Ferrera Erbognone. The press release of 29 October 2013, read again on 24 December 2026, describes it with "5.200 mq utili, fino a 30MW di potenza IT" (5,200 m² of usable floor, up to 30 MW of IT power). It is a design maximum, not the installed power, and it limits the estimate. OSM polygon w1361440709, an unnamed building, lies inside OSM relation 18908415 "Eni Data Center": the maximum of the whole centre also holds for a part of it. The configuration has changed, though: in January 2024 Eni announced an upgrade with HPC6, in a dedicated area of the centre with new liquid cooling and a maximum draw of 10.17 MVA. The press release gives no new maximum for the centre, and no source read reports one above 30 MW. This is an absence of contrary evidence, not a confirmation by the operator: anyone who finds it insufficient removes `verificato` from the row, and the building goes back to the calibrated estimate, about 52 MW.

No installed power of the largest Italian sites is documented yet with perimeter and date; sources can be read with the help of a model (below), and each row goes in only after a person has checked it.

### Documented maxima and unattributed power

Calibration has a known flaw: data centers missing from OSM push their power onto the mapped sites. A site can receive more than it could host. The corrections are in the same pure functions as the estimate (`allocate` in `pipeline/estimate.py`).

- **Documented maximum.** A figure limits the estimate only if the source gives it as a maximum of IT power ("up to"), it is a full-build-out or permitted power, it covers the site or a perimeter that contains it, and a person has verified that it holds for the configuration at the scenario date. Targets, announced minimums, figures without this check and maxima that conflict with each other limit nothing: the card shows the source and the reason.
- **Effect on the range.** The maximum holds for all three values: low, central and high stop there. The range is a sensitivity to assumptions, not a statistical interval.
- **Unattributed power.** The part removed from the central value does not go to other sites, because no data say where it is. It stays in the summary as `unattributed_it_mw`, split by reason in `unattributed_by_reason`, and in the national total, with the general load and PUE assumptions. It is not power we know to be missing: it is the part of the split that cannot be assigned. The sums by region, operator and type in the analysis cover the mapped sites (`mapped`); the `total` field includes it.

On the same input, the 71 OSM sites of 13 December 2026 with 609 MW nationally, the previous rule also used Noviglio's 48 MW as a limit. What changes:

- Noviglio goes from 48 MW (range 18–90) to 116.2 MW (43.6–217.9): 34.7 MW from geometry (144,630 m² × 30% × 0.8 kW/m²) times the national factor ×3.35. Reliability stays low;
- the Eni building stays at 30 MW, with the range going from 11.3–56.3 to 19.5–30 MW;
- the unattributed share drops from 90.1 to 21.9 MW, and the total stays 609 MW;
- Noviglio's MW now use Lombardy's intensity, and the estimated total goes from 1.36 to 1.35 Mt CO2/year (range from 0.73–2.18 to 0.72–2.17);
- Lombardy's share of the mapped sites' power goes from 65% to 69%.

**Sensitivity scenario.** What would change if Noviglio were worth exactly 48 MW? It is a dc-monitor assumption, not an operator maximum: it is in `SCENARIOS` in `pipeline/config.py`, with an identifier and a version, and the main estimate never reads it. The analysis repeats the calculation with the same data and assumptions and writes the comparison in `scenarios`: 68.2 MW would move to the unattributed share, which would rise to 90.1. The site card shows the scenario in a separate box.

A second limit stays off: the maximum calibration factor per site (`CALIBRATION["max_site_factor"]` in `pipeline/config.py`). With k = 3.35, a limit of 1.5 would leave about half of the national power unattributed to mapped sites. There is no data yet to justify a value, because the factor k mixes two causes that today's data cannot separate: assumed densities that are too low and sites missing from OSM. The value must be chosen and documented before switching it on.

### Proposals read by a model

Finding and reading sources is the slow part of the declared power table. An assistant such as Claude can read a document and propose the row (issues #20 and #91). It does so in a conversation, through the MCP server, under the rules of "Where AI comes in, and where it does not". Example requests are in the [guide](https://agentengineering.it/dc-monitor/en/guida/).

- A person always chooses the source: an https address, or a text file placed in `sources/`, inside the data folder, with the https address of the public source. A PDF must first be saved as text. Documents are read within the terms of the site that publishes them.
- `read_source` reads the document and passes it to the model with the instructions. `propose_power` receives the values: number and unit, whether it is IT, electrical, total campus power or not stated, the type of value, the perimeter, the date and any PUE, with the sentence copied verbatim.
- The server redoes the checks on the document it holds itself, not on a text passed by the model. It discards the proposal if the quote does not appear in the document or the number does not appear in the quote. If the quoted sentence does not say it is IT power, does not give the unit next to the number, or the power is in MVA, the proposal is "ambigua" (ambiguous): it is written without an MW value and not converted. If the text comes from a file, the row says so: the source address is the one declared by whoever asked. A date written only as a year stays empty.
- Proposals go to `proposals/proposed_power.csv`, inside the data folder, with URL, read date, quote, model and prompt version. Identical rows are not repeated. The estimate does not read that file: a person opens the source and copies the correct rows into `data_reference/declared_power.csv`, with a pull request, where the eligibility rules apply as for any other figure.

## On-site generation mapped in OSM

The same query also reads generators (`power=generator`) and plants (`power=plant`) within 300 m of data centers, with their source and declared output. Each object is attached to the site that contains it, or to the site whose perimeter is closest within that distance. Combustion sources (gas, diesel, oil, biogas, biomass, coal, waste) hint at direct emissions that the grid-based estimate does not include; renewables do not.

A plant with a declared output above 100 MW is a power station feeding the grid, not generation serving the data center, and is noted as "grid power plant nearby". The case that led to this rule is the Enipower gas plant at Ferrera Erbognone, 1030 MW, which borders a data center.

There are still four check statuses. If a site has mapped combustion and the NO2 check saw no increase, the site gets a note: a "consistent" status must not be read as "no direct emissions". Mapped combustion is not a measurement and does not say how many hours it runs: OSM usually does not distinguish emergency generator sets, which run a few hours a year, from continuous generation.

**The absence of generators in OSM does not prove the absence of on-site generation.** It reflects incomplete coverage.

On 13 December 2026, around the 71 Italian sites, OSM mapped 8 photovoltaic generators (all attached, to 7 sites) and the Ferrera Erbognone plant, and no combustion set serving a data center. Six of the eight photovoltaic generators carry `generator:output:electricity=yes` instead of a power figure: the value is ignored. Overpass returned the plant, a large relation, with its bounding box only and no members: in that case distance is measured from the box.

The thresholds (`ONSITE_MAX_DISTANCE_M`, `GRID_PLANT_MIN_MW`) and the lists of sources are in `pipeline/config.py`.

## The satellite check status

It is switched on with `--verify` and gives one of four outcomes per site.

**Consistent.** The footprint is built and, where the signal is measurable, NO2 has not increased after opening.

**Underestimated.** NO2 around the site increased after opening. It hints at on-site combustion, turbines or generators, which the grid-based estimate does not include.

**Refuted.** The footprint is still vegetated land. The site's estimate is set to zero and its power does not enter the allocation.

**Not checkable.** The site is mapped as a point, has a footprint below 1000 m², or there are no useful observations.

The two checks work as follows.

The **building** check reads the monthly Sentinel-2 NDVI series inside the footprint. A month counts only if at least half of the polygon's pixels are free of clouds, shadows or snow (`s2_min_valid_fraction` = 0.5): in Noviglio January 2026 had 10 valid pixels out of 1797 and must not move the construction date. A mean NDVI over the last year above 0.40 means vegetation, so the site is refuted. Below 0.25 means a built surface or bare soil, so it is compatible. The last vegetated month of the series dates the removal of vegetation, used as the opening date.

The **NO2** check compares the ratio between the value on the site and the regional background in the 24 months before opening with the same ratio afterwards, skipping the first 6 months. An increase of at least 20% is an anomaly. Comparing the same place removes the effect of a nearby city, which would make the absolute value misleading. It runs only on sites above 20 estimated MW and only if the opening date falls within the observed period. After the start-up, 24 months are considered (`no2_after_months`), and only that window is requested from Sentinel-5P, because each year of daily data takes about 75 seconds of processing. The monthly mean is computed from the daily values and counts only with at least 5 observed days (`no2_min_days`). The opening date is the documented entry into service, when there is one; otherwise vegetation removal.

Three limits must be stated clearly. NDVI does not tell a finished building from a construction site or a yard: the check can refute, not certify that the data center is running. Without a documented entry-into-service date, the opening date is really the start of construction. The NDVI thresholds are calibrated on real cases; the NO2 ones are not, because there is no on-site combustion case to test them against (see below).

### Threshold calibration (issue #4)

On 23 December 2026 the thresholds were compared with two sets of real cases, using the series read from Copernicus and recorded in `tests/fixtures/`. `python -m scripts.calibrate_rules` repeats the comparison without network.

- **Sites with a known history.** `data_reference/calibration_sites.csv` collects 47 figures on 21 Italian sites: start of works, entry into service, power, previous land use. Each figure has its source and a verbatim quote. The most important quotes were rechecked on the page, including ECMWF's statement on the start of works in Bologna in December 2018 and the inauguration of Noviglio on 22 September 2026.
- **Negative controls.** Twelve OSM polygons that are not data centers, south of Milan, chosen with a fixed rule (the first four by identifier in each class): four fields, four car parks, four warehouses.

Outcome of the **building** check, on 14 known sites with an observable footprint: 13 classified as expected.

- Where the date can be derived, vegetation removal always precedes entry into service, by 11–39 months. Noviglio: works since November 2023, in service since September 2026.
- Sites built before the series (Eni Ferrera, Stack Siziano) show as already built. Those on already sealed areas or in existing buildings (ECMWF Bologna, Data4 Cornaredo) show as built but not dated, as expected.
- The only case that does not fit is Avalon 3 in Milan. Works started in October 2021, but the plot had NDVI 0.07 already in 2018: the check cannot date construction on an area already without vegetation.
- Among the negative controls no field shows as built. Three show as vegetated, one with NDVI 0.39 stays "not checkable". Six car parks and warehouses out of eight show as built, the other two "not checkable". This is the known limit: the check sees the surface, not what is inside, and the site's identity comes from OpenStreetMap.
- The thresholds stay at 0.40 and 0.25. On the known sites they give the same outcomes across the whole range 0.35–0.40 by 0.25–0.30. The 34 Italian sites observed have recent NDVI up to 0.22. Lowering the vegetated threshold to 0.35 would also classify the fourth field, but four fields are few and a false "refuted" zeroes a real site's estimate.

Outcome of the **NO2** check, on 9 sites with a documented entry into service: the site/background ratio after start-up changes between −8% and +3%, and no site exceeds the 20% threshold. This is what to expect from grid-powered data centers. The range from −8% to +3% is the signal's noise, and the threshold is more than twice that. No reference site, however, has documented on-site generation after 2018: whether the check can see real combustion remains unproven, and the threshold remains an assumption.

One correction came from the calibration. The NO2 comparison used vegetation removal, that is the start of works, as the opening date. It now uses the entry-into-service date documented in `calibration_sites.csv`, when there is one. In Noviglio the previous comparison set before against during construction. Now the site shows as "not checkable" until, after start-up, there are enough months to compare.

A secondary point remains to be checked: OSM polygon w1115952168 in Bologna loses its vegetation in December 2018, the same month ECMWF works began, but no source says it is part of that site.

### Personal mode: intensity by zone and by hour (issue #73)

Electricity generation by source and by bidding zone, published by Terna on the ENTSO-E Transparency Platform, cannot be republished without Terna's consent (see the "Open data" page and issue #14). ENTSO-E's terms of use, however, allow using it "for any purpose whatsoever" with the source cited. For those who use the application on their own computer, with no commercial purpose and without publishing the results, there is therefore a personal mode (`pipeline/zonal.py`).

- It is switched on with `DC_MONITOR_PERSONAL_DATA=1` and a personal token in `ENTSOE_API_TOKEN`. The token is obtained by registering on https://transparency.entsoe.eu and writing to transparency@entsoe.eu with "RESTful API access" as subject; according to the help centre it arrives within three working days.
- For each of the seven Italian zones the pipeline reads actual generation per type for the last full year (document A75), one request per zone. It computes the intensity hour by hour with ISPRA's per-source factors (Rapporti 430/2026, table 1.8, year 2024): coal 862.4, natural gas 370.6, petroleum products 497.2, biomass 188.8 g CO2/kWh. The ENTSO-E type "coal-derived gas" (B03) uses the petroleum products factor: in Italy it is almost entirely the syngas from the Sarroch gasification plant, which ISPRA counts among petroleum products (table 1.1), not among steelworks gases (1326.8). Waste uses the non-renewable waste factor, 1592.5, which overestimates. Hydro, solar, wind, geothermal and storage count zero direct emissions.
- It is the intensity of what the zone produces, not of what it consumes: exchanges between zones and imports are not considered. For a data center with constant load the simple mean of the year's hours is used.
- Regions and zones come from GME's document on the electricity market zones (18 October 2023), in `data_reference/zones_IT.csv`; for Sicily, Sardinia and Calabria the match is inferred from the zone name. EIC codes come from the ENTSO-E list.
- The values go into `data/personal/zonal_IT.json`, separate from the public files. They never enter the summary, the sites GeoJSON, the ODbL ZIP or the results package: a test checks this. The site card shows a "Zone intensity (personal use)" row with the warning not to publish it. The estimate remains the regional one.
- A public instance, including the GitHub Pages site, must not include `data/personal/`, and must set `DC_MONITOR_PUBLIC_INSTANCE=1`: with that variable the API does not serve personal data even if the file exists. With the same variable, or inside GitHub Actions, personal mode does not start, even if the token is there.

Acceptance test of 23 December 2026, with the maintainer's token. The tests use the structure of a real response with synthetic quantities, in `tests/fixtures/entsoe_a75_sintetico.xml`: generation data are not republished. The service gives values every 15 minutes, sometimes in several blocks for the same source, and once answered 527, a gateway interruption, succeeding on retry. One year of one zone weighs 16 to 41 MB; the seven zones take about five minutes.

The service uses the A03 curve: a point holds until the next one, and values equal to the previous one are missing from the response. The reader restores them.

2025 intensity per zone, weighted by generation: NORD 233.4, CNOR 133.9, CSUD 188.3, SUD 173.5, CALA 273.5, SICI 162.8, SARD 392.2 g CO2/kWh. For comparison, ISPRA's factors for 2024 electricity production in some regions: Lombardy 235, Tuscany 167, Lazio 219, Apulia 228, Calabria 239, Sicily 237, Sardinia 429. The order of magnitude matches, with different years and methods. Before the B03 factor was corrected Sardinia came out at 686, and the comparison with ISPRA revealed the error. Until 24 December 2026 the repeated values of the A03 curve were not restored: some hours appeared to have no fossil sources and the means were wrong, above all in CNOR (162.7 instead of 135.7) and Sicily (174.4 instead of 182.2). With the fix, on the same data, no hour is left without fossil sources.

Published means (issue #81). The site is public and non-commercial: on 23 December 2026 the maintainer decided to publish only a few aggregate figures computed by us, that is the yearly mean and the monthly means of each zone. Hourly series and generation data stay in `data/personal/`. The means are in `data_reference/zonal_IT_2025.json`, generated locally with `python -m pipeline.zonal --year 2025` (the token is needed) and read by the pipeline even without a token, for example in the workflow that builds the GitHub Pages site. Each site gets the `ci_zone` property with zone and yearly mean, and the card shows it next to the estimate, which stays the regional one. The summary has the `carbon_intensity_zones` block and the ENTSO-E source in the list of sources. The ODbL ZIP contains neither: a test checks this. 2025 yearly means at constant load: NORD 232, CNOR 136, CSUD 195, SUD 185, CALA 238, SICI 182, SARD 412 g CO2/kWh. The risk must be stated: Terna's legal notes authorise reproduction only for personal, non-commercial use. The site is non-commercial but public, so only aggregates are published, and they will be removed if Terna asks.

## Critical issues on the map (issue #82)

The map's «Critical issues» view shows where the estimate or the environment needs attention. The signals are computed in `pipeline/criticality.py` with pure functions, after the verification, and they do not change the estimate. None measures a site's emissions: each points to a missing piece of data, and the «Open data» page explains for each who holds it, what the law says and what to ask of institutions.

- **Underestimated**: the verification status of the same name, i.e. NO2 rising after opening.
- **Refuted**: the verification status of the same name, i.e. a footprint still vegetated.
- **Combustion without a check**: combustion generators mapped in OSM, or estimated power above the NO2 threshold (20 MW), and no successful NO2 comparison.
- **Air already loaded**: the mean of the last twelve months of Sentinel-5P tropospheric NO2 in the 0.1° cell containing the site (about 11 × 8 km), above 100 µmol/m². It is environmental context: it says how loaded the local air is, not how much NO2 the data centre produces.
- **Blind spot**: a site Sentinel-2 cannot check. A point always is, because its size is unknown and it gets the same assumed power as every other point; a footprint below 1000 m², when the estimated power reaches 5 MW. A large site without an outcome, because of clouds, mixed surface or an unavailable service, is not a blind spot: the card gives the reason.

The first signal in the order above colours the site; the site card lists them all, each linking to its paragraph on the «Open data» page. Air NO2 is read only with CDSE credentials, with one request per cell (sites in the same cell share it, several cells in parallel) and the observation registry as for the verification; later runs ask only for new months. With only the results package, the «air already loaded» signal is missing.

The 100 µmol/m² threshold is an assumption to be calibrated. In the first run over Italy (23 December 2026, 67 sites) the means range from 18 to 116 µmol/m², median 77: with 70 half the sites lit up, with 100 the most loaded third remains, the core of the Milan area. In that run: 4 sites with combustion without a check (between 22 and 48 MW, Noviglio included), none underestimated or refuted. Reading the air cost about twenty requests and less than one processing unit, out of 10,000 free per month, because some cells were already in the registry.

## The assumptions, all in one file

They are in `pipeline/config.py` and are declared choices, not measured data. They should be replaced with real values where operators publish them.

- IT power density: 0.3 / 0.8 / 1.5 kW per m² of gross floor area (low / central / high).
- Load factor, that is average load over nameplate power: 0.4 / 0.6 / 0.8.
- PUE: 1.2 / 1.5 / 1.8.
- Power of a site mapped as a point: 0.1 / 0.5 / 2 MW.
- Built coverage of a campus: 30%.
- Maximum distance to attach a generator to a site: 300 m from the perimeter.
- Personal mode: ISPRA 2024 factors per source (coal 862.4, gas 370.6, petroleum and syngas 497.2, biomass 188.8, waste 1592.5 g CO2/kWh; other sources zero), simple mean of the hours, exchanges between zones excluded.
- Public snapshot: beyond a 10% change in the number of sites or 15% in total emissions, compared with the published data, a person has to read it.
- NO2 layer on the map: scale from 0 to 200 µmol/m², 0.05° pixels (about 5 km), minimum quality 75, at least 3 valid orbits in the month to colour a pixel, transparent up to 30 µmol/m² and fully opaque from 120 µmol/m², twelve months per run.
- Declared value types that can limit a site's estimate, if the source gives them as a maximum and a person has verified that they apply: full build-out, permitted. Sensitivity scenario: Noviglio at 48 MW, outside the main estimate. Maximum calibration factor per site: none, until a value is chosen.
- Recent months to re-read at every update of the check, if read in an earlier month: 3, the current one included. Maximum size of a downloaded results package: 50 MB. Start of the observed period in scheduled runs: July 2018.
- Output above which a plant is a grid power station and not on-site generation: 100 MW.
- Maximum age of OpenStreetMap data read from an Overpass server (`OVERPASS_MAX_AGE_DAYS`): 2 days.
- Critical issues (issue #82): air already loaded above 100 µmol/m² of tropospheric NO2, 12-month mean with at least 6 valid months, 0.1° cell containing the site; blind spot: every point, and footprints below 1000 m² from 5 MW of estimated power.
- Worker (`WORKER`, issue #89): queue checked every 30 seconds when idle, at most 5 attempts per job, waiting 1, 6, 24 and 48 hours; yearly jobs from 1 October.
- MCP server (`MCP`, issue #90): a list of sites has 50 rows unless more are asked for, at most 200; at most 50 jobs, 60 runs in the history and 15 operators in the summary; the comparison between two runs reports changed sites with the same threshold as the analysis (25%).
- Reading a source (`ASSISTED`, issue #91): documents up to 5 MB, 60,000 characters per answer (the rest with a new request), at most 3 redirects, 60 seconds in all, 8 documents kept in memory. The same place lists the expressions that mean "IT power" (`it_phrases`), for example "carico IT" or "IT load": if the quoted sentence contains none, the proposal is "ambigua".
- Year of the regional ISPRA factors (`REGIONAL_CI`): 2024, to be updated together with `data_reference/regional_ci_IT.csv`.

## First result: the Italian total

With 609 MW of IT capacity, the central assumptions and the 2025 intensity of the Italian grid:

    609 MW × 0.6 × 1.5 × 8760 h = 4.80 TWh/year
    4.80 TWh × 284.78 g/kWh    = 1.37 Mt CO2/year   (range 0.73 – 2.19)

This number, with the national average alone, does not depend on OSM. With the regional intensity the total depends on where the sites are: with the 71 OSM sites of 13 December 2026 it is 1.35 Mt CO2/year (range 0.72 – 2.17), with the unattributed share at the national average. About two thirds of the mapped sites' power is in Lombardy, where the factor is slightly below the average.

## Region, province and municipality of each site

To say whom to ask for a figure one must know which authority each site falls under (issue #113). `pipeline/places.py` asks OpenStreetMap, through the administrative areas that contain the point: it works in every country and needs no boundary files. The place is in the site's `place` field, with name and official code (ISO 3166-2, ISTAT, INSEE and similar), and does not enter the estimate.

- The `admin_level` values are in `PLACES` in `pipeline/config.py`: 4 for the region, 6 for the province, 8 for the municipality. A country with different levels is added there. A city that is also a region, such as Berlin, counts as a municipality.
- Tried on 25 December 2026: all 72 Italian sites in 2.6 seconds, 80 French sites in 4.5, and one point each in Germany, Spain, the United Kingdom, Ireland and the Netherlands. In Ireland OpenStreetMap has no regional level: the "Gaps" page uses the county instead. In other countries the levels must be checked before use.
- If OpenStreetMap does not answer, the places of the previous run stay, for the sites that have not moved, and the calculation goes on. With `--overpass-json` and `--osm-geojson`, which work offline, the place is not read.
- `python -m pipeline.places --country IT --data FOLDER` adds the places to data already calculated, without redoing the estimate or the verification. If the reading fails it writes nothing.

## OpenStreetMap coverage

OSM coverage is uneven: many data centers are not mapped, or are mapped as generic buildings. With calibration the national total stays right, but the power of the missing sites ends up on the ones present. To know how many are missing, the pipeline compares OSM with a list of data centers known from public sources (issue #21). Functions in `pipeline/coverage.py`.

The reference list is `data_reference/known_sites.csv`, with source, licence and read date for each row. Only sources whose licence allows the comparison to be published go in:

- Wikidata (CC0 1.0): data centers with coordinates, read on 16 December 2026 with `python -m pipeline.coverage --refresh-wikidata IT`. For Italy there are only two, the Bologna Tecnopolo and the Sicily Hub in Palermo.
- PeeringDB, which lists many more facilities with coordinates, is **not** used: its terms of use, read on 16 December 2026, forbid reproducing or passing on the data without written permission. That permission is needed before using it.
- Other rows can be added by hand, each with its source. Positions must not be bulk-geocoded on public services.

The comparison is deterministic and splits the known sites into three groups:

- presente (present): an OSM data center within 150 m, or within 600 m with at least half of the words of the name or operator in common;
- generico (generic): no OSM data center, but a building or area without data center tags within 80 m. These objects are read from Overpass with a query around the known sites, only when the pipeline reads OSM live; without network a saved response is passed with `--coverage-generic-json`;
- assente (missing): nothing else. If there is an OSM data center within 600 m with a different name, the site is marked "to check".

The thresholds are in `COVERAGE` in `pipeline/config.py`. The pipeline calls no model. For the sites "to check" you can ask Claude, through the MCP server, whether two different names refer to the same site: `get_match_candidates` passes it the two records and `propose_match` records the answer, with the quote, in `proposals/proposed_matches.csv`. It is a proposal and does not change the groups. Reading the address from an operator's page, foreseen by the issue, is not done: it would require downloading operators' pages, and finding sources stays manual.

The pipeline writes `data/candidates_XX.json` with the groups, and the nearby OSM objects whose name says "data center" without the tags. The summary reports coverage in the `coverage` field with sources and dates, and the page shows it among the facts as a declared limit of the estimate. Candidates do not enter the estimate. The fix is made in OpenStreetMap, by hand, by a person who has checked the site.

Result of 16 December 2026, with the real Overpass response saved in `tests/fixtures/overpass_generici_IT_2026-12-16.json`:

- the Bologna Tecnopolo is present, 12 m from a building with `telecom=data_center`;
- the Sicily Hub has only `building=yes` buildings at the given point: a site present with a generic tag;
- next to the Tecnopolo there is a building named "Data Centre CINECA" without data center tags: a mislabelled candidate to check in OSM.

Two known sites say nothing about the real coverage: the figure becomes meaningful only with a broader reference list.

## Analysis of the results

Every run also writes `data/analysis_XX.json`, served at `/api/countries/{country}/analysis`. The functions are in `pipeline/analysis.py` and are all calculation: no model. The central values of the aggregates add up to the total of the mapped sites; the low and high ones do not, because the groups cannot all be at their minimum or maximum together. A site without an operator or outside every region ends up under "non attribuito" (unattributed) instead of disappearing.

The sum of part of the sites uses one more rule (issue #115). The national total is known, so a part can be worth more only if the rest is worth less: its power lies between the greater of "sum of the low values" and "total minus the high values of the rest", and the lesser of "sum of the high values" and "total minus the low values of the rest". For one site among many it is the site's own range; for all sites together the power is the national figure and only load and PUE count.

The file contains:

- aggregates by operator, by mapping type, by reliability class and by region, each with number of sites, IT power, emissions with range and share of the total. Operator names are compared ignoring case, accents, punctuation and legal form, so "Aruba S.p.A." and "aruba spa" are the same operator; the name shown is the most frequent spelling;
- concentration: the share of estimated emissions due to the top ten sites;
- sensitivity: for density, load factor, PUE, campus coverage and point power, the total and the breakdown with that assumption at its low and high value and all the others at the central one, with and without calibration;
- checks on the values, to be looked at by hand: they do not change the estimate and do not remove sites;
- comparison with the previous run, if the folder already holds a sites file: new sites, sites gone, and sites whose emissions changed beyond the threshold.

The thresholds are in `ANALYSIS` in `pipeline/config.py`:

- `top_n` = 10: sites counted in the concentration share;
- `raw_mw_max` = 60 MW: IT power from geometry alone, before calibration, above which the value should be checked;
- `footprint_m2_max` = 50,000 m²: footprint above which it is worth checking that the polygon is the building and not a larger area;
- `near_sites_m` = 25 m: two sites closer than this may be the same data center mapped twice. In the real data, distinct buildings of the same campus are 45-100 m apart between centroids;
- `change_min` = 25%: change in a site's central emissions above which the comparison reports it;
- `campus_coverage_bounds` = 15% and 50%: range of campus coverage used only in the sensitivity, because the estimate uses a single value, 30%.

On the Overpass data of 13 December 2026, calibrated on 609 MW:

- Lombardy holds 32 of the 71 sites and 69% of the estimated emissions, followed by Emilia-Romagna (11%) and Piedmont (6%); no site falls outside the regions;
- the top ten sites make up 61% of the total;
- the 31 sites without an operator in OSM carry 46% of the power: the aggregate by operator says little until that information is there;
- with calibration, density, campus coverage and point power do not change the total but the breakdown: the share of the top ten ranges from 56% to 63% with density and from 52% to 64% with point power. Load factor and PUE move the total from 0.90 to 1.81 Mt and from 1.08 to 1.63 Mt;
- without calibration density is the assumption that weighs most: the total ranges from 0.17 to 0.74 Mt;
- the checks flag a 14.5-hectare footprint, the already known Noviglio campus, and two groups of buildings 3-23 m from each other, to be verified in OSM.

## More countries and world view

The pipeline runs over several countries in series (issue #9):

    python -m pipeline.run_all --countries IT,FR,DE,ES,NL
    python -m pipeline.run_all --countries IT,FR,DE --osm-dir extracts/     # reads extracts/dc_XX.geojson and dc_XX.date
    python -m pipeline.run_all --countries IT,FR --restart                   # starts again from scratch

- At world scale public Overpass cannot be used: the way is a per-country extract filtered with osmium (see "Input from an OSM extract with osmium"). With live Overpass there is a 60-second pause between countries.
- The state is in `data/run_all_state.json`: a new run skips the countries already done and retries the failed ones. A country that fails is reported in the summary and does not stop the others.
- Countries with several grid zones (United States, Canada, Australia, Brazil, China, India, Russia) are skipped with a message, because a national average would be an invented value, until issue #14 brings intensity per zone. A country without carbon intensity in the Ember dataset is skipped too. The list and the pause are in `RUN_ALL` in `pipeline/config.py`.
- National totals for calibration are in `data_reference/national_it_mw.csv`, with the kind of value (installed, contracted, estimated from consumption), the year and the source. A value without an https source does not calibrate. Today only Italy is there (609 MW, Politecnico di Milano); the other countries use the estimate from OSM geometry alone, which usually underestimates because many sites are not mapped.

At the end the pipeline writes `data/summary_WORLD.json` and `data/sites_WORLD.geojson`, served at `/api/world/summary` and `/api/world/sites`. The world summary reports:

- the total of the processed countries, with the range as the sum of the countries' ranges;
- how many countries are calibrated and how many are not;
- the share of the world reference consumption covered, with its range;
- the ranking of the countries;
- the failed and skipped countries with the reason, and the notice that countries not listed have not been processed.

The world reference is the IEA estimate, Energy and AI (April 2025, CC BY 4.0), read on 16 December 2026: "Data centres accounted for around 1.5% of the world's electricity consumption in 2024, or 415 terawatt-hours (TWh)". The issue cites 485 TWh for 2025, but that value does not appear in the pages read: the 2024 figure is used and the summary states the difference in year.

If the world summary exists, the map starts from the "World (processed countries)" view. At low zoom MapLibre groups nearby circles; a click on a group zooms in, a click on a site opens its country and its card. The box shows the total, "More figures, sources and data" the share of the reference, and the "Countries" button the ranking: a row opens the country. Checked on 16 December 2026 in Chromium with 20,001 synthetic sites over six countries: world view ready in 2.8 seconds, 60 frames per second while panning and zooming. The sites of all countries come in a single file with reduced fields, about 7 MB for 20,000 sites; with many more sites, loading by visible area will be needed.

## Monthly update of the check and results package

The application can be installed anywhere, but Copernicus credentials are personal and are not distributed. The free quota is 10,000 processing units a month per account. For this reason the check works in two ways (issue #56).

- **With credentials** (`CDSE_CLIENT_ID` and `CDSE_CLIENT_SECRET`) the pipeline asks the service only for the months missing from the register. At every run it also writes `data/verification_XX.json`, the results package, which the API serves at `/api/countries/XX/verification`.
- **Without credentials**, with `DC_MONITOR_VERIFICATION_URL` (for example `https://checking-site/api/countries/{country}/verification`), the pipeline downloads the package, checks it, loads it into the register and asks the service for nothing. A file can also be given by hand, with `--verification-bundle`.
- **With neither**, the check is skipped and the scheduled run's log says so.

The package carries observations, not verdicts: the monthly NDVI and NO2 series with the read date of every month. The classification (consistent, refuted, ...) is always redone locally with the rules in `verify.Rules`. A package therefore cannot impose an outcome different from the one the installed code derives from the data.

The register keeps, for every site and sensor, the months already requested with the read date, including those left without valid observations. A new run asks for the months never requested and, among the last three, the current one included (`VERIFY_UPDATE["refresh_months"]` in `pipeline/config.py`), those read in an earlier month. The month just closed can still receive observations, because Sentinel-5P OFFL arrives a few days late: the next month's run reads it again. Two runs in the same month make no requests. The scheduled run observes from July 2018 to the first day of the current month, excluded. The register is in the PostGIS archive, in the `observation_month` table, or on disk in `data/cache/cdse/`.

The comparison between estimate and satellite is read over months and years, not days. Sentinel-2 gives one useful value a month because of clouds. Sentinel-5P NO2 is daily, but with pixels of about 5 km. The estimate is annual by construction. No Copernicus data measure a site's emissions. The page shows the latest month with observations and, when the observations come from a package, its date and fingerprint.

Every package is checked before it enters the register.

- It is downloaded only from an `https://` address and up to 50 MB (`VERIFY_UPDATE["bundle_max_bytes"]`).
- Format and version must be recognised, and the SHA-256 fingerprint must match the content.
- Every identifier, month and value must fall within limits: NDVI between −1 and 1, NO2 between −0.01 and 0.01 mol/m², days between 0 and 31. A value out of bounds makes the whole package rejected.

The fingerprint detects a damaged or truncated file, not a forgery, because whoever alters the file can recompute it. Authenticity will need a signature, not yet provided: until then, `DC_MONITOR_VERIFICATION_URL` should point only to a site you trust.

Commands:

    python -m pipeline.verification_bundle export --country IT      # writes data/verification_IT.json from the register
    python -m pipeline.verification_bundle import https://.../IT     # checks and loads a package
    python -m pipeline.verification_bundle compare a.json b.json      # two readings of the same period

Test on real data on 23 December 2026, Italy from July 2018 to November 2026. The first run with an empty register made 68 requests, used 134 processing units and took 18 and a half minutes. The second, right after, made no requests and took 47 seconds, almost all spent reading OpenStreetMap, with the same outcomes. The package for Italy weighs 434 kB and holds 37 series. A run without credentials that loaded it gave the same outcome for all 72 sites, without calling the service.

The comparison lists the months in common and those that differ by more than 5%. Two independent readings of the same month should match: a difference means the service reprocessed the data or the package should not be used.

Decision of 23 December 2026: the project is for personal use, so no instance publishes the package and no signature is planned. Each installation with its own Copernicus credentials writes it and uses it locally. The mechanism stays ready: a public instance could serve it from its own API. At that point a signature should be added, so that whoever downloads it can check who produced it. The Copernicus terms, read on 23 December 2026, allow redistributing derived data with the attribution "Contains modified Copernicus Sentinel data [Year]", which the package carries (see "NO2 layer on the map").

## PostGIS archive and history

With a PostGIS database the pipeline keeps every run instead of overwriting the files (issue #10). The connection string comes only from the environment, in the `DC_MONITOR_DATABASE_URL` variable; without it, everything works on files as before.

    DC_MONITOR_DB_PASSWORD=... docker compose up -d db
    export DC_MONITOR_DATABASE_URL=postgresql://postgres:...@127.0.0.1:5432/dcmonitor
    python -m pipeline.run --country IT --national-mw 609                  # writes to the database
    python -m pipeline.run --country IT --national-mw 609 --export-files   # and also sites_IT.geojson and summary_IT.json

The schema is in `db/migrations/`, SQL files applied in order and recorded in `schema_migrations`: a migration already applied is not run again. The tables:

- `run`: one run per country, with assumptions, check rules, sources with their dates and the full summary. Every stored estimate can be reproduced;
- `site`: the OSM site with footprint, centroid, kind, name, operator, first and last run in which it appears. Spatial indexes on footprint and centroid;
- `estimate`: power, energy and emissions with range and reliability, per site and run;
- `verification`: status and outcome of the two satellite checks, per site and run;
- `observation` and `observation_month`: the monthly NDVI and NO2 series read from Copernicus and the months already requested from the service, with the read date. A new run asks only for the missing months (see "Monthly update of the check"). Migration `002_observation_month` replaced `observation_period`, carrying its periods over as months;
- `run_log`: the log of scheduled runs.

The access layer is `pipeline/store.py`, with `asyncpg`, no ORM and always parameterised queries. With the database the API reads sites and summaries from the latest run and adds:

- `/api/countries/{country}/history`: the country total at every run;
- `/api/sites/{id}/history`: a site's estimate with range, reliability and check status at every run;
- `/api/sites?bbox=west,south,east,north`: the sites of each country's latest run inside a box, for the world map. It works without a database too, reading the files.

The map shows the change since the previous run, taken from the database or from the previous sites file: a row in "More figures, sources and data" counts new sites, check status changes and sites gone from OSM; changed sites have a blue ring; a list filter isolates them and the card says what changed. On the first run no site is "new".

The archive tests run against a PostGIS started in a container, never against a remote service: they start only with `DC_MONITOR_TEST_DATABASE_URL`, create a database with a random name and drop it at the end. In continuous integration PostGIS is a service of the test job. Locally, on a Mac with an ARM processor, the official `postgis/postgis` image must be started with `--platform linux/amd64`.

The issue asked to wait for the model to stabilise on real data, including the Copernicus acceptance test of issue #3, which is not done yet: the schema may need to change with a new migration.

## Worker and job queue (issue #89)

With the database, rounds are scheduled and run by `pipeline/worker.py`: in Docker Compose it is the `worker` service, which replaces `scheduler`. Jobs are kept in a queue in PostGIS (table `job`, migration `004_job`) and one runs at a time: a PostgreSQL advisory lock stops a second worker from working on the same database.

The kinds of job (names as in the code):

- `paese`, every month from day 1 at 3 UTC, one for each country in `SCHEDULE_COUNTRIES`: OpenStreetMap, Copernicus check (by credentials or package, as above), NO2 images (only with credentials), analysis and report draft. The outcome also goes into the `run_log` table and into `run_log.jsonl`, in the data folder;
- `ember`, every year from 1 October: downloads the carbon intensity dataset again; if the new file lacks the expected data, the previous one stays;
- `riferimenti`, every year from 1 October: checks whether `data_reference/regional_ci_IT.csv` (ISPRA factors) and the ENTSO-E means by zone cover the last full year, and says what to update. It changes nothing;
- `entsoe`, every year from 1 October and only in personal mode: computes the means of the last full year and writes them as a proposal in `<data>/proposals/zonal_IT_<year>.json`. If a zone cannot be read, it proposes nothing.

The worker never approves a report and never writes to `data_reference/`: a person checks the proposed means and takes them there, and the ISPRA factors are updated by hand, together with `REGIONAL_CI` in `pipeline/config.py`. Every `paese` job that gets as far as writing the draft replaces the report on the previous data, which must be read and approved again. If it had been approved, the worker first keeps a copy in `<data>/reports_approved/`; the `python -m pipeline.report` command run by hand does not.

If the machine is off on the planned day, the job starts when it is switched on again, as long as the period lasts: the month for `paese`, the year for the yearly jobs. Periods already closed are not recovered. The same period is not scheduled twice, whatever the outcome was.

The states, as the code writes them, are `in coda` (queued), `in corso` (running), `ok`, `parziale` (partial), `errore` (error) and `annullato` (cancelled), with a message and the result. `parziale` means for example a skipped country, or updated data without the report draft. Only an `errore` is retried: up to 5 attempts, waiting 1, 6, 24 and 48 hours. On an orderly stop the running job goes back to the queue and the attempt does not count; only an abrupt interruption counts.

Only one pipeline at a time runs on a country: the site's first load, `make pipeline` and the worker wait for each other.

With Compose running, the queue is used like this:

    make jobs                              # the latest jobs
    make job KIND=paese COUNTRY=IT         # queues a job (KIND: paese, ember, riferimenti, entsoe)

With `DC_MONITOR_DATABASE_URL` set, the module is used directly:

    python -m pipeline.jobs add --kind paese --country IT
    python -m pipeline.jobs list
    python -m pipeline.jobs show 12        # detail, with message and result
    python -m pipeline.jobs cancel 12      # only while still queued

The queue and the pipeline work without any language model: the report draft written by the worker uses only the fixed texts.

Without a database there is still `python -m pipeline.scheduler --countries IT,FR`: one round a month, on the first day at 3 UTC (`SCHEDULE` in `pipeline/config.py`), with the outcome in `data/run_log.jsonl`. With `--once` it does a single round, for example from cron.

## Local MCP server (issue #90)

The `mcp` service in Docker Compose (`pipeline/mcp_server.py`) lets an assistant such as Claude use the project data, through the MCP protocol. It starts with `make run` and answers on `http://127.0.0.1:8765/mcp` (port `MCP_PORT`). Installation, connecting Claude and example questions are in the [guide](https://agentengineering.it/dc-monitor/en/guida/).

- It reads the PostGIS database; from the data folder the files `analysis_XX.json`, `observations_XX.json`, the reports and the documents in `sources/`; the list `data_reference/known_sites.csv`. It never reads `personal/`: what a tool returns reaches the model provider, and only public data may go to the provider.
- The read tools give countries, summaries, sites, critical issues, history, comparison between runs and job states. Every answer about the data says that estimates are not measurements.
- Three read tools serve the proposals: `read_source` (a source chosen by the user), `get_match_candidates` (the known sites to check) and `get_report` (sections and comments of a report).
- Five tools write: `start_job` queues a job for the worker; `prepare_snapshot` prepares the snapshot in `pages/data/` with `pipeline/publish.py`, never accepting differences above threshold; `propose_power` and `propose_match` add rows in `proposals/`; `comment_report` puts the comments into the report draft.
- The data folder is mounted writable. The server writes there only the files `proposals/*.csv` and, for the comments, `report_XX*`.
- `read_source` opens a connection to the given address, within limits: https on port 443 only, no credentials in the address, public IP addresses only, at most 3 redirects, HTML pages and text only.
- No tool approves reports or proposals, accepts differences, changes assumptions or cancels jobs.
- There is no authentication. The port stays bound to 127.0.0.1 and the proxy does not route to it. On a server, use an SSH tunnel.

## Country report

The report is a per-country document to read, print and cite (issue #23):

    python -m pipeline.report --country IT                      # writes data/report_IT.json, .md and .en.md
    python -m pipeline.report --country IT --approve "Name" --read CODE_IT CODE_EN      # after a person has read it

The structure is fixed: summary, key figures with range, breakdown, sensitivity to the assumptions, satellite check, limits, sources with licence and read date. Prose and lists, no tables. Every number comes from the fixed texts, built from `summary_XX.json` and `analysis_XX.json`.

The pipeline and the worker write the draft with the fixed texts only. You can ask Claude for the commentary, through the MCP server: `get_report` passes it the sections and `comment_report` receives a paragraph for summary, breakdown, sensitivity and limits. The server applies three checks to each paragraph, pure functions in `pipeline/report.py`, and refuses formatting, addresses and sentences that imitate an approval:

- every number in the paragraph must appear in the data provided;
- no sentence attributes to the satellite a confirmation or a measurement of emissions: the forbidden expressions are in `REPORT` in `pipeline/config.py`;
- every emission value has its range in the same sentence.

A paragraph that fails comes back with the reason, and the report keeps the previous text. The model's paragraphs are marked with the model name, declared by the client and not verified, and with the date. `comment_report` refuses an already approved report, or data different from those read. Without comments the report is complete with the fixed texts only, and the numbers are the same. A new `paese` job rewrites the draft, without the comments.

The report starts as a draft. The page `report.html?paese=IT` shows it with the "DRAFT" notice and the API serves it with `X-Robots-Tag: noindex`. It becomes publishable only with `--approve` and the two codes written in the drafts, Italian and English: if the text has changed since it was read, the codes are no longer valid and the approval is refused. The command records who read it and when. The approval holds for that content: a regenerated report goes back to draft. The map links to it in the footer only once approved. The PDF comes from the browser's print, with no new dependencies, and the page loads nothing from other domains. Before publishing a report that names operators, the precautions of issue #8 apply.

## Licences, methodology and corrections

The code is released under the MIT licence (`LICENSE`). The data produced derive from OpenStreetMap and are released under ODbL 1.0: the details, with the attributions required by each source, are in `LICENZA_DATI.md` ([English](LICENZA_DATI.en.md)). Those assessments are not legal advice.

Every run writes the sources used, with licence and read date, into the summary and into the sites file, and the page shows them in its footer. The pages `metodologia.html` (Italian) and `methodology.html` (English) explain to a non-technical reader what is estimated, with which assumptions, what the satellite does and what the limits are. The package `/api/countries/{country}/download` contains CSV, GeoJSON, summary and `LICENZA.txt`; in the CSV, cells that would start with `=`, `+`, `-` or `@` are prefixed with an apostrophe, so that a spreadsheet does not run them as formulas.

Anyone who finds an error reports it with the form `.github/ISSUE_TEMPLATE/segnalazione-dato.yml`, reachable from the methodology page. As long as the repository stays private, the form is open to collaborators only: to collect reports from the public the repository must be made public or another channel must be given.

## Where AI comes in, and where it does not

The rule is that the model proposes and a person approves. A language model can produce a plausible and wrong number, so it decides nothing: the estimation engine in `pipeline/estimate.py` stays deterministic and no value produced by a model enters it without a cited source and a person's approval.

The project calls no model. It has no key and no provider of its own. The model is the one in the MCP client, for example Claude, chosen by whoever uses the application. The pipeline and the worker produce their files without it, and the estimate does not use it.

A proposal goes like this (issue #91):

- a tool passes the client the document, the instructions and the schema of the answer;
- the client sends the proposal back with another tool;
- the server redoes all the checks on the document it holds itself, never on a text passed by the client;
- a person reads the source and approves. No proposal enters the estimate.

The checks are in `pipeline/ai.py` and in the modules that use it:

- every answer must match a schema and quote the document verbatim; outside the schema, or with a quote that is not there, it is discarded;
- for power figures the number must appear in the quote (see "Proposals read by a model");
- for the report the three checks on numbers, claims and ranges apply (see "Country report").

Every proposal carries its provenance. The model name is the one declared by the client: the server cannot verify it, and the provenance says so. The checks cover what the model sends back, not what it does with other tools: using only the given source is an instruction, not a block.

What reaches the model provider: what the tools return, including the text of the documents read, plus what the user writes. It must be public data only: put only public documents in `sources/`. The text of a document is written by third parties: it is data, not instructions.

Tests use no network. On 24 December 2026 reading and proposing were tried on a real source, the Compass Datacenters page already cited in `declared_power.csv`, first with a script in place of the model, then with Claude Code connected to the server: proposal recorded and report comments accepted in both languages, left as drafts.

## How to run it

The simplest way is with containers. Docker is required; the full procedure for a server is in "Deployment".

    cp .env.example .env    # choose at least DC_MONITOR_DB_PASSWORD
    make run        # application, PostGIS, HTTPS proxy, worker and MCP server; the site answers on https://localhost and on http://127.0.0.1:8000
    make test       # tests in a container without network, without .env or database
    make pipeline COUNTRY=IT NATIONAL_MW=609     # regenerates the data of a country
    make down       # stops everything; data stay in the volumes

On first start there are no data: the API runs the pipeline for Italy by itself, reading OpenStreetMap from Overpass, and the page shows a waiting message until the data are ready. It takes about a minute. The country loaded at start is chosen with the variable `DC_MONITOR_COUNTRY`; with `DC_MONITOR_AUTOLOAD` set and empty nothing is loaded; the national total used for calibration is in `data_reference/national_it_mw.csv`. Loading starts only at start-up and only if the data are missing: no request to the page can restart it.

Without containers:

    python -m venv .venv && source .venv/bin/activate
    pip install -r requirements-dev.txt     # requirements.txt for running only

    # estimate for Italy, calibrated on the national total
    python -m pipeline.run --country IT --national-mw 609

    # map on http://127.0.0.1:8000
    uvicorn api.main:app

    # with the satellite check (Sentinel-2 on all polygons, Sentinel-5P on the 25 largest sites)
    export CDSE_CLIENT_ID=...  CDSE_CLIENT_SECRET=...
    python -m pipeline.run --country IT --national-mw 609 --verify --verify-from 2018-07-01 --verify-to 2026-12-01

    # tests
    python -m pytest -q

The run writes `data/sites_IT.geojson`, `data/summary_IT.json` and `data/analysis_IT.json`. The API exposes `/api/countries`, `/api/countries/{country}/sites`, `/api/countries/{country}/summary` and `/api/countries/{country}/analysis`.

### Keys to put in `.env`

All keys go in the `.env` file, created from `.env.example` with `cp .env.example .env`. That file must never go into the repository: `.gitignore` excludes it, and a GitHub check looks for secrets at every push. No key is required to see the map: each one switches on an extra feature.

**Copernicus, for the satellite check and the NO2 layer:** `CDSE_CLIENT_ID` and `CDSE_CLIENT_SECRET`.

1. Register for free on https://dataspace.copernicus.eu ("Login", then "Register"), or directly on https://identity.dataspace.copernicus.eu/auth/realms/CDSE/account/.
2. Open the dashboard https://shapps.dataspace.copernicus.eu/dashboard/, "User Settings" tab, "OAuth clients" section, "Create" button. Give the client a name and choose its expiry.
3. Copy the "Client ID" into `CDSE_CLIENT_ID` and the "Client secret" into `CDSE_CLIENT_SECRET` right away: the secret is shown only once.
4. Official guide: https://documentation.dataspace.copernicus.eu/APIs/SentinelHub/Overview/Authentication.html. The free quota is 10,000 processing units a month.

**ENTSO-E, for personal mode (intensity by zone and by hour):** `ENTSOE_API_TOKEN` and `DC_MONITOR_PERSONAL_DATA=1`.

1. Register on https://transparency.entsoe.eu ("Login", then "Register") and confirm your address from the message you receive.
2. Request API access: write to transparency@entsoe.eu with "RESTful API access" as subject and, in the body, the email address you registered with. **Without this step the token cannot be generated**: the button does not appear.
3. Wait for the confirmation; according to the help centre it arrives within three working days.
4. Log in again on https://transparency.entsoe.eu, open "My Account Settings" from the account menu and press "Generate a new token" in the Web API token section. Copy the token into `ENTSOE_API_TOKEN` and set `DC_MONITOR_PERSONAL_DATA=1`.
5. Official guide: https://transparencyplatform.zendesk.com/hc/en-us/articles/12845911031188-How-to-get-security-token. Values computed from these data are for personal use: they must not be published (see "Personal mode").

**Language models:** no key. The project calls no model: you use your own assistant through the MCP server. If you have `ANTHROPIC_API_KEY` in `.env`, you can remove it.

**Database and server:**

- `DC_MONITOR_DB_PASSWORD`: a long random password for PostGIS, for example the output of `openssl rand -hex 32`: digits and letters only, because a character such as `/` breaks the connection address. No registration needed.
- `DC_MONITOR_DOMAIN`: the server's public name; `localhost` on your own computer.
- `WEB_PORT`, `WEB_BIND`, `HTTP_PORT`, `HTTPS_PORT`: the ports. The values in `.env.example` are fine on your own computer.
- `MCP_PORT`: the port of the local MCP server, 8765 if unset, always on 127.0.0.1.

**Optional:**

- `DC_MONITOR_VERIFICATION_URL`: address of a results package of the check, for those without Copernicus credentials (see "Monthly update of the check").
- `DC_MONITOR_PUBLIC_INSTANCE=1`: to be set only on a public instance; it stops the API from serving personal-mode data.
- `DC_MONITOR_PERSONAL_DATA=1` and `ENTSOE_API_TOKEN` also reach the containers. The proxy answers on ports 80 and 443 of every interface: anyone who can reach the computer over the network also sees the personal data as long as the file in `personal/` exists, even with the mode off. To close them, set `DC_MONITOR_PUBLIC_INSTANCE=1` or delete the file.
- `DATA_ROOT`: root for large data, for example on an external disk (see the deployment section).
- `DC_MONITOR_COUNTRY`, `DC_MONITOR_BBOX`, `DC_MONITOR_ZONE_NAME`: area shown by the installation (see "One area instead of the whole country").
- `DC_MONITOR_AUTOLOAD`, `SCHEDULE_COUNTRIES`, `DC_MONITOR_BASEMAP`, `DC_MONITOR_API_DOCS`, `DC_MONITOR_RATE_LIMIT`: application behaviour, explained in the comments of `.env.example`.

After editing `.env`, `make run` restarts the containers with the new values. Without containers, the variables are loaded into the shell with `set -a; . ./.env; set +a`.

### One area instead of the whole country

An installation can show only part of the territory (issue #115). The area is set in `.env`; visitors of the map cannot change it.

    DC_MONITOR_COUNTRY=IT
    DC_MONITOR_BBOX=8.498,44.679,11.421,46.627
    DC_MONITOR_ZONE_NAME=Lombardia

- `DC_MONITOR_COUNTRY` is only for the calculation: it selects the national power total and the electricity grid. Another country must also be added to `SCHEDULE_COUNTRIES`.
- `DC_MONITOR_BBOX` decides what is shown: west, south, east, north in degrees, separated by commas. Empty, the whole country is shown.
- `DC_MONITOR_ZONE_NAME` is the name in the title, optional.

The calculation stays national, because the estimate shares out the country's IT power among all sites. The API filters results already calculated: changing the area only needs a restart. Map, list, total, analysis and download contain the sites in the box. Report, history of the total, sensitivity to the assumptions, results package of the check and world view concern national figures and are not available for an area. The MCP server, which works only locally, still sees the whole country.

A rectangle does not follow borders. On the data of 24 December 2026 the one for Lombardy contains 39 sites, 32 of them in Lombardy; the one for Piedmont 30, 7 of them in Piedmont. So the page says how many sites belong to each region and how much they weigh in the national estimate.

Coordinates that are incomplete, swapped or far from the country stop the start with a message saying what to fix. A box without sites says "no site mapped in OpenStreetMap": it does not mean that there are no data centers.

### Input from an OSM extract with osmium

When Overpass refuses requests, or to work on many countries, start from the Geofabrik per-country extract and reduce it with osmium-tool to data centers only. The extract of Italy weighs a few GB: it does not go in the repository and the tests do not download it. The steps:

1. Download the extract, for example `https://download.geofabrik.de/europe/italy-latest.osm.pbf`.
2. Read the date of the extract with `osmium fileinfo -g header.option.osmosis_replication_timestamp italy-latest.osm.pbf`. If the header does not carry it, `osmium fileinfo italy-latest.osm.pbf` shows the options present.
3. Keep only the objects with the data center tags. The filter brings along the nodes and ways needed to rebuild the geometries:

        osmium tags-filter italy-latest.osm.pbf \
            nwr/telecom=data_center,data_centre \
            nwr/building=data_center,data_centre \
            nwr/industrial=data_center,data_centre \
            -o dc_IT.osm.pbf

4. Export points and areas to GeoJSON, with the original OSM type and id:

        osmium export dc_IT.osm.pbf --geometry-types=point,polygon -a type,id -o dc_IT.geojson

5. Run the pipeline on the file:

        python -m pipeline.run --country IT --national-mw 609 --osm-geojson dc_IT.geojson --osm-date 2026-12-15

The options of step 4 matter. Test of 16 December 2026 with osmium 1.19.1 on a synthetic extract with the same cases as the tests:

- without `--geometry-types=point,polygon` osmium writes every closed way twice, as a line and as an area; the pipeline ignores the lines, but the file doubles;
- all areas come out as `MultiPolygon`, from a way as well as from a relation, and the holes of multipolygons are kept;
- with `-a type,id` every element carries its original `@type` and `@id`, needed for the link to openstreetmap.org;
- with `--add-unique-id=type_id` instead the areas have ids `a<n>`, where n is twice the id of the way, plus one for relations: the pipeline converts them back;
- with neither option the elements have no OSM id, and the site appears without a link.

The reader applies the same rules as the Overpass reader, with the same code: area with the holes subtracted, kind of site (building, campus, point), centroid, floors, name, operator and removal of double counting. The filter of step 3 contains no generators or plants: to keep them `nwr/power=generator,plant` would have to be added, which over a whole country brings hundreds of thousands of solar panels, because osmium cannot restrict the filter to the surroundings of data centers as the Overpass query does. Without that filter the summary reports zero generators read. If the file contains them, the pipeline uses them as with Overpass.

Not yet tried on a real Geofabrik extract: the commands are checked on the synthetic file recorded in `tests/fixtures/` and on the online help of `osmium export`.

## Deployment

The package for a server is in `compose.yaml` (issue #13): application, PostGIS, Caddy proxy with automatic certificate and compression, a worker that runs the scheduled jobs, a local MCP server. All configuration comes from environment variables; `.env.example` lists the names without real values, and `.env` must never go into the repository or the images.

- The application image starts from `python:3.13-slim`, contains only the runtime dependencies (`requirements.txt`; the test ones are in `requirements-dev.txt` and in the `test` target), runs as user `app` and has a health check on `/api/health`.
- No container runs as administrator: the application, the worker and the MCP server as `app`, PostGIS as `postgres`, Caddy as an unprivileged user on 8080 and 8443, published on the host's 80 and 443.
- Every container has a fixed, unique name: `dc-monitor-web`, `dc-monitor-db`, `dc-monitor-proxy`, `dc-monitor-worker`, `dc-monitor-mcp`, plus `dc-monitor-test` and `dc-monitor-pipeline` for the tools. These are the names to use with `docker logs` or `docker exec`. Two copies of the project on the same machine must therefore be started one at a time. Runs with `docker compose run` (for example `make pipeline`) get a name of their own each time.
- The map and the API also answer directly, without proxy or HTTPS, on `http://127.0.0.1:8000`. The port is changed with `WEB_PORT`. It stays bound to 127.0.0.1 (`WEB_BIND`): the API trusts the `X-Forwarded-For` header for the rate limit, and a port open to the network would let anyone get around it. From outside, traffic goes through the proxy.
- The database has no published ports: only the services of Compose's internal network reach it. The official `postgis/postgis` image exists only for amd64; on ARM processors it runs under emulation, except on Macs with Colima (see below).
- `/api/health` reports the date of the latest run and the number of countries; it answers 503 if the database cannot be reached.
- Cache headers: libraries in `vendor/` for a week, tiles for a day, API data for five minutes, pages and scripts always revalidated. The proxy compresses responses with zstd or gzip, except tiles, and adds HSTS.
- The API's interactive documentation (`/api/docs`) is off; it turns on only with `DC_MONITOR_API_DOCS=1`, not to be used in production.
- Rate limit: 300 requests a minute per address on the APIs (`DC_MONITOR_RATE_LIMIT`, 0 for no limit), answering 429 with `Retry-After`. The limit lives in the memory of the API process: enough for a single process; with several replicas a limit in the proxy would be needed.

First start:

    git clone https://github.com/agent-engineering-studio/dc-monitor.git && cd dc-monitor
    cp .env.example .env     # a long random DC_MONITOR_DB_PASSWORD, DC_MONITOR_DOMAIN with the public name
    docker compose up -d     # or make run
    make smoke               # page and /api/health through the proxy and on the direct port

With a public name pointing at the server, Caddy obtains the certificate from Let's Encrypt on first access; with `localhost` it uses a local certificate.

Update:

    git pull
    docker compose up -d --build --remove-orphans     # or make run

Coming from a version with the `scheduler` service, `--remove-orphans` (included in `make run`) is needed: without it the old container stays on. On the first start of the worker, the current month's jobs and the yearly ones already due start at once.

Schema migrations apply by themselves when the API starts.

Database backup and restore:

    make backup                                        # backup/dcmonitor-YYYYMMDD-HHMM.dump (pg_dump, custom format)
    make restore FILE=backup/dcmonitor-YYYYMMDD-HHMM.dump

The restore stops the application, the worker and the MCP server, replaces the content with `pg_restore --clean` and restarts them. The `backup/` folder is excluded from the repository: copies must be taken off the server. The files in `data/` (analysis, candidates, reports) are saved by copying the folder.

**Data on an external disk (issue #88).** `DATA_ROOT` names a root shared between projects; this project's data are in `$DATA_ROOT/dc-monitor`: OSM extracts (`osm/`), caches and the Copernicus register (`cache/`), the background (`tiles/`), NO2 images (`no2/`), results and database copies (`backup/`). Without `DATA_ROOT` everything stays in `data/`, and copies in `backup/`. PostGIS stays in the `dbdata` Docker volume, which with Colima is also on the external disk. For first use, with the disk connected, write the absolute path in `.env` (`~` is not expanded) and then:

    make data-init     # creates dc-monitor under DATA_ROOT, which must already exist
    make data-move     # copies ./data, including the Copernicus register; overwrites and deletes nothing
    make run

- If the disk is not connected, `make` says so and stops, and Docker refuses to start the application containers instead of creating an empty folder. The database does not depend on the disk, except with Colima.
- With PostGIS the containers read the Copernicus register from the database, not from `cache/cdse`. A register collected in files is loaded from the results package, otherwise the months are requested again: `docker compose run --rm --entrypoint python pipeline -m pipeline.verification_bundle import data/verification_IT.json --country IT`.
- With `DATA_ROOT` a restore reads from there: `make restore FILE="$DATA_ROOT/dc-monitor/backup/dcmonitor-YYYYMMDD-HHMM.dump"`, with the variable exported in the shell.
- Python commands run by hand do not read `.env`: `DATA_ROOT` must be exported. `DC_MONITOR_DATA`, if set, names the folder directly and takes precedence.
- On Linux the folder must be writable by user 1000; with Docker Desktop the path must be among the shared ones.

**Updating the site data with Claude (issue #92).** The skill `.claude/skills/dc-monitor/` guides Claude Code: it checks whether an update is due, turns the environment on, waits for the calculations, reads the differences, opens a data-only pull request and turns everything off. The steps are commands that also work by hand, without a model:

    make site-due        # are the published data from an earlier month? No Docker needed
    make site-status     # running jobs and date of the data; WAIT=540 to wait
    make site-prepare    # prepares the snapshot and shows the differences from origin/main
    make site-pr         # opens the pull request; DRY=1 to try without sending
    make site-weekly     # the weekly check, which uses Claude only if there is something to update

- The comparison is always with `origin/main`. The preparation is in `site_update/`, inside the data folder, and the commit is made in a temporary copy: the branch and files of whoever is working do not change.
- A pull request opens only from a successful, unmodified preparation, if `origin/main` is still the same, and touches only `pages/data/`. Merging belongs to a person.
- `ACCEPT=1` accepts differences above threshold, after a person has read them.
- The weekly check gives Claude a closed list of commands, without `ACCEPT=1`, merges or approvals. It works only from an unmodified `main`, which it first aligns with `git pull --ff-only`.

**Mac with Colima (issue #101).** With `DC_MONITOR_COLIMA=1` and `DATA_ROOT` in `.env`, every `make` command uses a Colima virtual machine of its own, turned on only when needed. The steps are in the [guide](https://agentengineering.it/dc-monitor/en/guida/).

    make mac-start     # turns the machine on, creating it the first time, and starts the application
    make mac-stop      # stops everything; to be done before ejecting the disk
    make mac-status    # machine, containers and space
    eval "$(make -s mac-env)"     # to use docker by hand in the same window

- The machine and the database are in `$DATA_ROOT/dc-monitor-colima`, outside the data folder, which the containers see. The disk must be APFS and the path of the machine cannot exceed 52 characters.
- The machine sees only the data folder and the repository's `pages/data`. Docker Desktop, the active Docker context and the other Colima profiles do not change.
- Chosen sizes: 4 processors, 6 GB of memory and a virtual disk of up to 60 GB, which takes only what it uses. Change them by exporting `DC_MONITOR_MAC_CPU`, `DC_MONITOR_MAC_MEMORY_GB` and `DC_MONITOR_MAC_DISK_GB` before `make mac-start`. The virtual disk can only grow.
- Here PostGIS is the image `imresamu/postgis:17-3.5`, native for arm64. It is not the official one, which stays in use elsewhere. A database moves from one to the other with `make backup` and `make restore`.

Logs: `make logs` for all services, `docker compose logs -f web` for the API, `docker compose logs -f worker` for the worker. State and outcome of the jobs are read with `make jobs`; the outcome of each monthly run is also in the `run_log` table and in `data/run_log.jsonl`.

Tried on 16 December 2026 on a clean copy of the repository, with only `.env`:

- `docker compose up` started the four services; on first start the API read OpenStreetMap from Overpass and the Ember dataset live and wrote Italy to the database: 72 sites, 1.37 Mt CO₂, range 0.73–2.19;
- page and API answered through the proxy over HTTPS, with zstd compression, HSTS and the application's Content-Security-Policy; `/api/docs` answered 404;
- all processes ran as unprivileged users (1000 and 999) and the database had no published ports;
- the update with `git pull` and `docker compose up -d --build` worked;
- after deleting all runs, `make restore` brought back 1 run and 72 sites, served again by the API;
- the images contain no `.env` and their history does not contain the password.

## Site on GitHub Pages

The project site is https://agentengineering.it/dc-monitor/ (issue #69). It has two parts, built and published by `.github/workflows/pages.yml` on every push to `main`.

- **Documentation**, built with Zensical (`zensical.toml`, dependency in `requirements-docs.txt`). The wiki pages (issue #110) live in `docs/`, in Italian and English. Snapshot figures and assumptions appear in them as placeholders, for example `{{s:sites}}`: `scripts/wiki.py` fills them, a test catches a wrong placeholder, while a value missing from the snapshot becomes "(not available)". The examples about a single site come from `docs/esempio.json`, a fixed, dated extract. The README, manifesto and data licence are not rewritten: `python -m scripts.build_pages docs` copies them into `build/docs` and points links to other repository files at GitHub.
- **Read-only map**, on the home page and under `/dc-monitor/mappa/`. `python -m scripts.build_pages home` puts the map at the root of the site, after the other two steps, without copying its files. It is the `web/` pages plus the API responses saved as files. `python -m scripts.build_pages map` asks the real API, in memory, for every response on the snapshot data: the figures are the pipeline's, with no second piece of code copying them. The static page carries `<meta name="dc-monitor-static">` and reads the files instead of the API (`web/api.js`). The Content-Security-Policy, which Pages cannot send as a header, sits in a `<meta>`.

The map data is the snapshot in `pages/data/`: sites, summary, analysis, NO2 layer and the Copernicus series behind the site card charts for Italy, with read dates in the summary. The results package is not published (decision of 23 December 2026, above): the script skips it even if it is in the folder. To refresh it, run the pipeline with the check and the NO2 layer, then the command that prepares the snapshot:

    python -m pipeline.run --country IT --national-mw 609 --out /tmp/dc --verify --verify-from 2018-07-01 --verify-to YYYY-MM-01 --no2-layer
    python -m pipeline.publish --country IT --from /tmp/dc --to pages/data

**Exit check (issue #85).** `pipeline/publish.py` is the only passage between whoever computes the data and the site. It copies only from a closed list: sites, summary, analysis, chart series, candidates, the NO2 layer with the images its index cites, and the report approved in both languages. Everything else stays out, including `data/personal/` and the check results package. If a check fails it writes nothing:

- every site and every total has its ordered range, and every site its reliability label;
- summary, analysis and sites come from the same run, and are not older than the published data, including the date of the OpenStreetMap data;
- no file contains the value of a secret present in the environment;
- compared with the published snapshot, sites do not change by more than 10% or the total by more than 15%, and neither the check nor the NO2 layer disappears. Otherwise a person reads the differences and repeats the command with `--accept-changes`. The thresholds are in `PUBLISH` in `pipeline/config.py`.

The command also writes `manifest_IT.json`, with the data date, the code version and the SHA-256 digest of every file, and `history_IT.json`, the history of published snapshots: one entry per publication, not per local run. The API serves it when there is no PostGIS. `python -m pipeline.publish --country IT --check pages/data` checks a snapshot already written, and a test does so on every pull request.

The background is an extract of Italy up to zoom 10 (about 116 MB), cut from the `make tiles` file with `pmtiles extract --maxzoom=10` and published as an asset of the `basemap-20261212-z10` release. The 585 MB file does not fit on Pages. Beyond zoom 10 the map enlarges the same tiles, with less detail.

**No computation in the workflow (issue #86).** The workflow builds the site from the snapshot only: it calls neither Copernicus nor OpenStreetMap, has no secrets and no scheduled run. Before building it checks the snapshot with `--check` and stops if it is not in order: the previous site stays online. The data are updated when a person merges a pull request with a new snapshot. The results package is not published (#72): the site carries the outcomes, the chart series and the NO2 images, with the attribution "Contains modified Copernicus Sentinel data".

The static version has the history of publications, which the card draws from two entries on. The report appears only if a person has approved it, linked from the map footer. A box, in the static version only (issue #87), gives the data date and points to the instructions for installing the full version. The page treats whatever is missing as absent.

## State of the checks

Verified with automated tests on geometries and series of known value: area calculation, reassembly of multipolygons, removal of double counting, emissions arithmetic, calibration, check-status rules, zeroing of refuted sites, API and security headers. The page was checked in a browser on synthetic data, on desktop and mobile, including the fact that names taken from OSM cannot inject HTML.

**Verified against Overpass on 13 December 2026.** The query for Italy written with regular expressions on tag values timed out on `overpass-api.de` after 136 seconds, while the other two instances returned non-JSON pages. Rewritten with exact comparisons (`telecom`, `building` and `industrial` equal to `data_center` or `data_centre`), it answered in 42 seconds. The response is recorded in `tests/fixtures/overpass_IT_2026-12-13.json` and a test uses it.

The result on those data:

- 77 OSM elements: 48 ways, 26 nodes, 3 relations.
- 71 sites kept: 43 buildings, 5 campuses, 23 points. 3 points falling inside an already counted polygon were dropped; no campus with mapped buildings and no nested building.
- 20 sites without a name and 31 without an operator in OSM.
- Geometry alone gives 181.9 MW of IT power. The calibration factor `k` is 3.35: to reach the national 609 MW the powers must be more than tripled. The most likely cause is the incomplete coverage of OSM rather than the assumed densities, but the current data do not allow the two to be separated (see #5 and #21).
- The national total does not change: 1.37 Mt CO2 per year, range 0.73–2.19.

Known limits that emerged from checking the ten largest sites, noted and not corrected in the code because they are not reading errors:

- The largest site is a 14.5-hectare campus at Noviglio, mapped as land only: it is worth 116 estimated MW with the 30% built coverage. The value depends entirely on that assumption: the only public figure found, 48 MW+ of IT load, is a 2022 project target and does not replace the estimate (see "Declared power").
- Three of the ten largest buildings have neither name nor operator: they are tagged `building=data_center` but cannot be checked from OSM alone.
- After calibration a 1582 m² building on 5 floors receives 21 MW: the number of floors counts as much as the footprint.

**Verified against Copernicus on 22 December 2026 (issue #3).** First real run of `--verify` on Italy, from July 2018 to December 2026, with the responses recorded in `tests/fixtures/cdse_*.json` and used by the tests. `python -m scripts.probe_cdse` repeats the test on one site. The service behaved differently from what the documentation suggested, and the code was corrected:

- With a monthly interval Sentinel-5P uses a single acquisition per month: half of the months came out empty because of clouds. Daily intervals are now requested and the monthly mean is computed in the pipeline. In 2024 in Noviglio all 12 months have a value, with 12–28 valid days each.
- With the `timeliness: OFFL` filter the Sentinel-5P catalogue starts in July 2022: earlier years are under `RPRO`, the reprocessing. The filter was removed.
- A Sentinel-5P request over 4.5 years got a 504 response: requests are split into stretches of one calendar year. The service answers 429 when the limit is exceeded: the request is repeated.
- Months without data have `"mean": "NaN"` written as a string. The token lasts 30 minutes and the check longer: it now renews itself.
- Sentinel-2 also counts the pixels outside the polygon as "no data"; the polygon's pixels are in `geometryPixelCount`.

Observed values: tropospheric NO2 between 4·10⁻⁵ and 1.9·10⁻⁴ mol/m² around Noviglio, higher in winter, the expected order of magnitude.

Measured costs, in the `x-processingunits-spent` header: about 2.4 processing units for one year of daily Sentinel-5P data on a box, and about 1.6 for five years of Sentinel-2 on a 14-hectare polygon. The first complete check of Italy cost 78 units and 38 requests. The second, with the Sentinel-2 series already cached and Sentinel-5P extended to the years from 2018, cost 65 units, 34 requests and 19 minutes. The free Copernicus Data Space quota is 10,000 units and 10,000 requests a month, with 300 a minute (https://documentation.dataspace.copernicus.eu/Quotas.html, read on 22 December 2026). The summary reports the use of each run in `verification.cdse_usage`. The series read stay in the PostGIS archive or, without an archive, in `data/cache/cdse/`, and a new run asks only for the missing months (issue #56).

Outcome on 72 sites: 34 consistent, 38 not checkable, none refuted or underestimated.

- Sentinel-2: 24 sites are points without a footprint and 14 have a footprint below 1000 m². Of the remaining 34, 21 were already built in July 2018 and 13 show vegetation removal between December 2018 and May 2025.
- Noviglio: farmland until October 2023, NDVI between 0.1 and 0.2 since November 2023. This is consistent with the start of works announced for 2023, but does not tell a construction site from a finished building.
- Sentinel-5P: the check was possible on 3 sites, above 20 MW and opened within the period. Change in the site/background ratio: +1% in Noviglio, −1% and +1% for two Stack Infrastructure buildings. No anomaly, as expected for grid-powered sites: at the scale of a TROPOMI pixel the data center cannot be told from the background. The other 4 sites above 20 MW were already built at the start of the series.

No dynamic security scan has been run.

A first real reading attempt on 12 December 2026, made from a browser, had failed on all three public instances: `overpass-api.de` replied with a message permanently blocking requests, the other two with an internal server error. All three answered HTTP 200, which is why the pipeline now checks the content of the response rather than the status code alone. If the block happens again from your terminal, the reliable route is the Geofabrik extract of Italy filtered with osmium and read with `--osm-geojson` (see "Input from an OSM extract with osmium").

## Interface

Colours, spacing, radii and type scale are CSS properties defined once in `:root`, in `web/style.css`. The page writes no colours in JavaScript: `app.js` also reads the colour of each status from the stylesheet, so there is a single source. Fonts are the system ones, so there is no font file to serve or license.

The dark theme follows the system setting (`prefers-color-scheme`). The dark tokens apply, the map background switches to Protomaps' dark greyscale variant, and MapLibre's controls and attribution follow the theme. If the setting changes with the page open, the map is redrawn. Contrast is calculated with the WCAG formula for both themes: at least 4.5:1 for text and at least 3:1 for status symbols and control borders. Divider lines are decorative and stay lighter.

Each class can be recognised without colour too, from the shape of the circle, on the map and in the legend:

- high reliability, declared power: filled circle with an outer ring;
- "building seen" (status `coerente` in the data) and medium reliability: filled circle;
- "NO₂ rising" (`sottostimato`): filled circle with an outer ring;
- "building not seen" (`smentito`) and very low reliability: empty circle with a thick stroke;
- "not checkable" (`non verificabile`) and low reliability: circle with a faint fill.

The page says what the satellite saw with facts, not with the word "consistent", which read as a confirmation of the estimate (issue #113). For the same reason "building seen" is ink-coloured, not green. In the data, the API and the address the statuses keep their names.

The map fills almost the whole screen. The top bar leads to "Sites", "Gaps" (what is missing in an area, described below), "How it works" and the language switch; with more than one country it also has the country choice. A small box shows the estimated total with its range, the line "No site has measured emissions", the colour choice with the legend, and the NO2 scale. Everything else (power, consumption, method, calibration, sources, download) opens from "More figures, sources and data". The legend lists only the classes present. Loading, no data and errors appear in the box; on error there is a "Retry" button. On narrow screens the box sits at the bottom with the total and the NO2, and a button opens colours and legend. The attribution stays visible, except on narrow screens while a card or the list covers the map.

Checked on 25 December 2026 with headless Chrome on the published data, at 1440×900, 900×700 and 390×844, in both themes and both languages: no errors, no requests to external domains, no horizontal scrolling.

### Site card

Clicking a circle opens the site card: on the right on wide screens, in place of the box, with the NO2 scale moving to the left; as a bottom sheet on narrow ones. If needed the map moves the site into the free part, and marks it with a double light and dark ring, visible on any background. The card answers four questions in words:

- **Estimated**: the emissions with their range, and the reliability with its meaning;
- **Seen by the satellite**: whether the building is there and whether the air changed after opening, with the fixed sentence that the satellite does not confirm the estimate;
- **Not known**: the data missing for that site, chosen by `web/facts.js`;
- **Who can tell**: the operator and the legal obligation, with the link to how to ask for the data.

Below, on request, open:

- "Figures behind the estimate", with everything that follows up to the satellite;
- estimated emissions and IT power, each with its range drawn: the bar runs from the low to the high value and the tick marks the central one, so it shows on which side the range is wider;
- declared power, if any, with its source and the reason why it is used or not;
- estimated consumption, mapping type and floor area, on-site generation mapped in OSM and the related warnings;
- "How the estimate changed": the site's estimated emissions over successive runs, with the range as an area, from the PostGIS archive (`/api/sites/<id>/history`). Without an archive the card says the history is not available; with only one run, that it will appear from the next one;
- "What the satellite saw": outcome and reason of the two checks, and the fixed sentence that the satellite checks the surface and the air around the site and does not measure the data center's emissions;
- below, the charts of the monthly series (issue #57). The first shows the Sentinel-2 NDVI inside the footprint, with the two thresholds (vegetated 0.40, built or bare soil 0.25) and the month in which the vegetation appears removed. The second shows the Sentinel-5P site/background NO2 ratio with the before and after windows used by the comparison and the "same as surroundings" line. The months the rules do not use, because cloudy or with fewer than 5 observed days, stay visible as hollow points. Below the charts appears the latest month with satellite data. Every chart has a sentence summarising its content, read by screen readers too. The charts are SVG drawn by the page, without libraries, with the colours of the light and dark theme. The pipeline writes the series with `--verify` in `data/observations_XX.json`, and the page reads them from `/api/countries/XX/sites/<id>/observations`. Without a check the section says there are no observations;
- "Critical issues": the site's signals, with the link to how to fill each gap;
- the link to OpenStreetMap, shown only if it has the form `https://www.openstreetmap.org/node|way|relation/<number>`. Name and operator come from OpenStreetMap and enter the page only as text.

The chosen site is written into the address, for example `#paese=IT&sito=way/945724439`: the link can be shared and reopens the card on load, and the browser's Back button closes it. An identifier that does not exist in the data, or a different country, opens nothing and the address is cleaned.

With the keyboard: with focus on the map the arrow keys move it and Enter opens the card of the visible site nearest the centre. On opening, focus goes to the card title; Esc or the close button closes it and focus returns where it was, usually the map. The list of sites, described below, gives full keyboard and screen reader access.

Checked on 16 December 2026 with headless Chromium (Playwright), on desktop and mobile, in both themes and in greyscale, with a site whose name and operator contain HTML tags and scripts: they stay text and no element is created.

### "Gaps" page

`web/lacune.html` (issue #113) says, for every area with at least one site, which data are missing, how much they matter for the estimate, whom to ask and with which text. You choose a region and then a municipality, and the page address remembers the choice. The "How to ask for these data" button on a site's card opens it on that site's municipality. At the end it says what the data allow and do not allow us to claim, for those who alarm and for those who reassure alike.

- **Gaps are counted the same way in every country.** `web/gaps.js` counts them from the sites already published, with the same rules as the card (`web/facts.js`), so they follow the area of the installation. Region and municipality come from OpenStreetMap; if the data do not have them yet, the page shows the whole country and says so.
- **Laws, bodies and request texts live in a pack per country**, `web/countries/XX.json`. Today there is the Italian one (`IT.json`). The other States of the Union use `EU.json`, with the common rules only; the rest of the world uses `other.json`, a request with no legal references. In both cases the page warns that national laws are missing.
- **The register of medium combustion plants** is marked public only with the address of the official page. Without proof it is "not verified", never "absent". As of 25 December 2026 we found two public registers, both partial: the Province of Ancona, and Basilicata for installations with an integrated environmental authorisation.

To add a country, copy `EU.json` under the country code, replace laws, bodies and requests after reading the official texts, write the reading date in `checked_at` and add the code to `PACKS` in `web/gaps.js`. The tests check that every law points to an official text: for a new country, add the site of its laws in `tests/test_gaps_page.py`. The Italian and European laws in the packs were read on 25 December 2026.

### "Open data" page

`web/dati-aperti.html` and `web/open-data.html` (issue #66) are the project's civic hacking page, linked from the criticality signals on the map, from the "Gaps" page and from the methodology. It says which sources are used and under which licence, which data are missing and whom to ask for them, how they should be published, how to make a civic access request and how to add a data center on OpenStreetMap with the tags the pipeline reads.

The central point concerns Article 12 of Directive (EU) 2023/1791 and Article 16 of Decree-Law 131/2024. They require operators of data centers with at least 500 kW of IT power to make public every year, by 15 May, installed power, energy consumption and other information. According to the guidance of the Ministry of Environment and Energy Security, they publish them on their own website. In the European database the same data are public only in aggregate form (Delegated Regulation (EU) 2024/1364). An installed power figure found on those pages, with source, perimeter and date, goes into `data_reference/declared_power.csv` and replaces the site's estimate. Laws and sources on the page were read on 23 December 2026 in the official texts.

### List of sites

"Sites", in the top bar, opens the list of sites, which makes every site reachable even when its circle is covered by a larger one, with the keyboard and with a screen reader. Each row shows name, operator, estimated emissions with their range and the reliability label; name and operator enter only as text. Clicking a row or pressing Enter on it centres the map on the site and opens the card; on closing, focus returns to the row or, in windows under 1100 pixels, where list and card open one at a time, to the "Sites" button.

- Search by name and operator, ignoring case and accents.
- Filters by satellite result (only if the check was run), reliability of the estimate and mapping type. The filters apply to the map and to the legend counts too, and with the list closed the button says how many sites are shown, for example "Sites (12 of 72)".
- Sorting by estimated emissions, estimated IT power or name; sites without a name go last.
- Above the list: how many sites are shown out of the total and their sum, with the range calculated by `web/sums.js` with the same rule as `pipeline/analysis.py` (see "Analysis of the results"); a test compares the two calculations. The page reads the assumptions from the summary, so the rule is not copied with other numbers. Without filters the sum is the total of the mapped sites: the national one also includes the unattributed power.
- The list shows 50 rows at a time, with a "Show more" button.
- Search, filters and sorting are kept in the address next to country and site, for example `#paese=IT&stato=coerente&tipo=building&ordine=nome`. Unexpected values are ignored and the search is cut at 80 characters.

Checked on 16 December 2026 with headless Chromium (Playwright) on the 71 Italian sites and on a synthetic file of 3000 sites: with 3000 sites a search, a change of filter or sorting and one more page take about 33 ms, redrawing included.

### Languages

The page is available in Italian and English. The switch is in the top bar. The language is chosen in this order: the `?lang=it` or `?lang=en` parameter in the address, the choice saved in the browser, the browser language (Italian if preferred, English otherwise). Changing language does not reload the page: it updates `<html lang>`, the number and date formats, country names and the map labels.

The interface texts are in `web/i18n/it.json` and `web/i18n/en.json`, with the same keys, and enter the page only through `textContent`. The pipeline writes the texts it produces in both languages: next to `method_note`, the summary has `method_note_en`; every source has `name_en` and, where needed, `license_en` and `attribution_en`; every satellite check reason has `reason_en`, and the on-site generation note has `note_en`. Italian stays the main field; with data produced before this change the English page shows the Italian text where the English one is missing. The methodology page exists as `metodologia.html` and `methodology.html`, linked to each other.

Tests check that the two dictionaries have the same keys and the same placeholders, that they contain no HTML, that every key used by the pages exists, and that no text in either language says that the satellite confirms or measures emissions.

### NO2 layer on the map

The map always shows, with no switch (issue #113), the monthly mean of the Sentinel-5P tropospheric NO2 column (issue #7). You choose the month. The box keeps in view the scale in µmol/m² and the fixed sentence: this is the air of the whole area, from traffic, heating and industry, not the data centers' emissions. Resolution and the full Copernicus attribution are in "More figures, sources and data". The layer sits below the site circles, which stay clickable.

The pipeline writes the images with `--no2-layer` (`pipeline/no2_layer.py`), which requires Copernicus credentials. The scheduled monthly run updates them when the credentials are there. The pipeline asks the Process API for one PNG per month over the country's box, already projected in Web Mercator like the map. The monthly mean is computed over all orbits with valid data, as in the check. The API serves the images from `/api/countries/XX/no2/YYYY-MM.png`, and the index from `/api/countries/XX/no2`.

- The browser never talks to Copernicus and receives no credentials or instance identifiers. The Content-Security-Policy does not change.
- The quota is used once per month and per country, not for every visitor. A month already written is not requested again. Only the last two months are re-read, if read in an earlier month.
- If the service does not answer, the images already written stay, even when the rendering has changed: new ones replace them only if they cover at least as many months. Without images the box says why the layer is missing, and the rest of the map works.

The scale is fixed, from 0 to 200 µmol/m², the same for every month, so two months can be compared by eye. The colours are reversed cividis, distinct from the circles. Up to 30 µmol/m² the image is transparent, then the opacity grows with the value: the map stays clean and the most loaded areas stand out. A transparent pixel can therefore be lightly loaded air or missing data. The transparency is written in the images: those generated before issue #113 also tint clean air, until they are generated again with `--no2-layer`.

The alternative considered was a WMS instance created in the Copernicus Data Space dashboard, with a relay in the API. It would have required a call to the service for every tile seen by every visitor, and an instance identifier to protect.

Costs measured on 23 December 2026: one month over Italy (250 × 326 pixels, about 5 km) costs 3.1 processing units and about 40 seconds. The twelve months written at every run therefore cost about 37 units at the first run, then about 6 a month.

**Terms of use, read on 23 December 2026.** Sentinel data are available "on a free, full and open basis" and are governed by the European Commission's legal notice (Copernicus Data Space terms, https://dataspace.copernicus.eu/terms-and-conditions, chapter 3; legal notice, https://sentinels.copernicus.eu/documents/247904/690755/Sentinel_Data_Legal_Notice). The legal notice allows reproduction, distribution, "communication to the public" and "adaptation, modification and combination with other data", within the law. Whoever publishes modified data must show the sentence "Contains modified Copernicus Sentinel data [Year]", which appears in the layer's legend, in the summary of sources and in the results package. The service FAQ says commercial services can also be built on the data (https://documentation.dataspace.copernicus.eu/FAQ.html). The terms forbid redistributing the web portal's material, such as the site's texts and images, not Sentinel data processed through the APIs. On the free quota they only forbid opening several accounts to get around it. The FAQ asks whoever uses the APIs in published work to cite the paper describing the service (Kovács et al., Scientific Data, 2026). For a written clarification there is the support form (https://helpcenter.dataspace.copernicus.eu/hc/en-gb/requests/new).

## Map background

The map uses MapLibre GL JS with vector tiles in PMTiles format: a single file, `data/tiles/basemap.pmtiles`, served by the same API and read by the page in pieces with HTTP Range requests. The style is Protomaps' grey one, plain, so that the coloured circles stay readable. Fonts and icons are in `web/vendor/basemaps/`. The page contacts no other domain.

The file is downloaded once with:

    make tiles

The command extracts Italy, up to zoom 12, from the public Protomaps build of 12 December 2026 (about 585 MB, not committed to the repository). Beyond zoom 12 MapLibre enlarges the same tiles, with less detail. Area, zoom and build are changed with `BBOX`, `MAXZOOM` and `PROTOMAPS_BUILD`. At zoom 13 the file weighs 1.2 GB, at zoom 14 2.3 GB.

The variable `DC_MONITOR_BASEMAP` chooses the background: `pmtiles` uses the file, `osm` the public tiles of tile.openstreetmap.org, `auto` (default) uses the file if it exists and otherwise the public tiles. Public tiles are for development only: the OpenStreetMap Foundation usage policy offers the service without guarantees, forbids bulk downloading and may block heavy users without notice. The Content-Security-Policy allows the tile.openstreetmap.org origin only in `osm` mode.

Known limit: the copied fonts cover the Latin alphabet only. Names in other alphabets, which appear outside Italy, are drawn with the system font and the browser console shows a warning for every missing range.

## Automated checks

On every push and pull request the workflow `.github/workflows/ci.yml` runs:

- the tests, without network, including those that block security regressions (`tests/test_security.py`): HTTP headers, country parameter restricted to two letters, country code validated in the Overpass query, no HTML written into the page, no script or style from external domains;
- static analysis with `ruff`, configured in `pyproject.toml`, including bandit's security rules;
- a search for known vulnerabilities in dependencies with `pip-audit`;
- a search for secrets across the whole repository history with `gitleaks`, which shows the file in the logs and never the secret.

Dependency versions are pinned in `requirements.txt` and Dependabot proposes updates to Python, GitHub actions and the Docker image every week.

**Not checked automatically:** the dynamic scan of the API. The HawkScan step is prepared in `ci.yml` with its configuration in `stackhawk.yml`, but it is off because the key is missing. To turn it on you need a StackHawk application, the repository secrets `HAWK_API_KEY` and `HAWK_APP_ID` and the repository variable `HAWKSCAN_ENABLED=true`. Real calls to Overpass and Copernicus are not checked automatically either, nor is the look of the page.

## Limits to know before publishing numbers

OSM coverage is uneven: many data centers are not mapped, or are mapped as generic industrial buildings. With calibration the national total stays correct, but the power of the missing sites is attributed to the ones present.

Power density varies by an order of magnitude between a colocation hall and an AI campus. The per-site value therefore has a very wide range and must always be shown with its reliability label.

The grid factor is a national annual average. It does not distinguish market zones, hours of the day, or who buys renewable energy.

Public Overpass instances are meant for light use. A reply with OpenStreetMap data more than 2 days old (`OVERPASS_MAX_AGE_DAYS`) is refused and the next server is tried; if the date is missing it is accepted with a warning: on 24 December 2026 a fallback server returned a copy frozen at 28 July. Recurring worldwide coverage needs its own instance or an extract processed with osmium and read with `--osm-geojson`.

The tile servers of openstreetmap.org are not suited to a site with traffic: in production the map uses self-hosted vector tiles (see "Map background").

## Next steps

1. Acceptance test on real data for Italy and comparison of the largest sites with the power declared by operators.
2. Table of declared powers replacing the geometric estimate where it exists, with the source of every value.
4. A reference site with documented on-site generation, to test the NO2 check; more known sites and more negative controls for the NDVI calibration.
5. Hourly intensity per zone with the historical datasets of Electricity Maps (ODbL).
6. Extension to other countries, PostGIS instead of files, scheduled updates.

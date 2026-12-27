# The calculation in detail

Sources, formulas, assumptions and limits of the estimate, with the names of the files that hold them. For a gentler explanation see [How it works](../come-funziona.md).

## What it calculates, and what it does not

The headline number is an **estimate**, not a measurement. A data center pollutes mainly through the electricity it uses, and those emissions come out of the power plants that feed the grid, not out of the building. No satellite sees them above the site. For this reason the model has two layers kept apart.

**Layer 1, estimated.** For each site, except where the operator has [declared the yearly consumption](#cited-public-data-and-ground-level-air):

    emissions (t CO2/year) = IT power (MW) × load factor × PUE × 8760 h × grid intensity (g CO2/kWh) / 1000

It is a *location-based* estimate of emissions from electricity use (Scope 2). It does not include on-site generators, renewable energy purchase agreements, water, or the emissions embodied in construction and hardware.

**Layer 2, checked.** Copernicus does not confirm the estimated tonnes: it checks two ingredients of the calculation and can refute them. Each site receives a [check status](verifica.md#the-satellite-check-status). The satellite can set an estimate to zero or flag it as incomplete, never certify its value.

## Where the data come from

The list of sites comes from OpenStreetMap through Overpass, with the tags `telecom=data_center`, `building=data_center` and `industrial=data_centre` in both spellings. Licence ODbL 1.0, attribution "© OpenStreetMap contributors". Read date: the date of the OSM database reported by Overpass, written in the summary at every run. The examples on this page use the reading of 13 December 2026, unless stated otherwise. As an alternative to Overpass the pipeline reads a per-country OSM extract filtered with osmium (see [Input from an OSM extract with osmium](installazione.md#input-from-an-osm-extract-with-osmium)): same licence and same attribution, and the read date is the date of the extract, given with `--osm-date`.

Grid carbon intensity is Ember's yearly figure per country (CC BY 4.0), read from the Our World in Data energy dataset on GitHub. For Italy the 2025 value is 284.78 g CO2/kWh. Read date: the date the file was downloaded, recorded at every run.

For Italy the intensity is adjusted by region (issue #14), with ISPRA's emission factors for electricity consumption. The source is the report "Settore elettrico: emissioni di CO2 e altri impatti", 2026 edition (Rapporti 430/2026), table 2.3, year 2024. It is the column with foreign imports split between the two macro-areas, which ISPRA calls the more realistic one. Licence: "Riproduzione autorizzata citando la fonte" (reproduction authorised with the source cited). The values are in `data_reference/regional_ci_IT.csv`, read on 23 December 2026. The method used is called A: a site gets the latest Ember national intensity multiplied by the ratio between its region's ISPRA factor and the Italian one. In Lombardy, for example, 284.78 × 186.1 / 192.6 = 275.2 g CO2/kWh. This keeps the level of the latest year and takes from the regions only the relative difference. A site falling outside every region stays at the national average.

The regional factor accounts for the region's production, its exchanges with other regions and imports. It does so with the model ISPRA itself calls a "simplified conceptual" one, and the values change a lot from year to year: Lazio went from 330.9 g/kWh in 2023 to 174.2 in 2024. In regions rich in hydropower the factor is very low (Trentino-Alto Adige 29.7, Valle d'Aosta 6.4), because local production covers most consumption. The value stays annual. Per bidding zone, only the yearly and monthly averages calculated by us are published: the hourly series stay on the computer of whoever holds the token (see [Personal mode](#personal-mode-intensity-by-zone-and-by-hour-issue-73)).

The national IT power total is used for calibration and must be supplied by hand. For Italy the Data Center Observatory of the Politecnico di Milano reports 609 MW of IT capacity installed in 2025, a value read on 12 December 2026.

For France we found no national power total, so the estimate is not calibrated. Next to the estimate the page shows two consumption figures estimated by official sources, which disagree: 4 to 6 TWh in 2023 for the statistical service of the ministry of the environment (SDES, open licence) and 8.16 TWh in 2024 for ADEME (all rights reserved, the figure is cited). Read on 26 December 2026, they are not part of the calculation. [National IT power](../dati/potenza-nazionale.md) gives addresses and perimeters.

The French estimate covers metropolitan France with Corsica (`MAINLAND` in `pipeline/config.py`, a box we chose). Overseas sites are left out, because they are on other grids and the national intensity is not theirs. The summary says how many: 4 in the trial of 26 December 2026.

Satellite observations come from the Sentinel Hub Statistical API on the Copernicus Data Space Ecosystem: NDVI from Sentinel-2 (`sentinel-2-l2a`, 10 m pixels) and tropospheric NO2 from Sentinel-5P (`sentinel-5p-l2`, pixels of about 3.5 × 5.5 km). Free OAuth credentials are required.

For the sites whose building Sentinel-2 cannot check, two ready-made 10 m maps of the Copernicus Land Monitoring Service are also read from the same Copernicus Data Space (issue #183): the [land cover 2020](https://land.copernicus.eu/en/products/global-dynamic-land-cover/land-cover-2020-raster-10-m-global-annual) and Urban Atlas [building height 2021](https://land.copernicus.eu/en/products/urban-atlas/building-height-2021). Full, open and free access, with attribution. Pages read on 27 December 2026; the reading date of the values is in the summary.

Region boundaries, used for the regional intensity and for the aggregates of the analysis, come from Natural Earth, Admin 1 – States, Provinces at 1:10 million scale, version 5.1.2, public domain, read on 16 December 2026. For Italy the units are Natural Earth's 110 provinces, each with the ISO code of its region; the region name comes from `pycountry`. The extracted file is `pipeline/boundaries/regions_IT.geojson` and is regenerated with `python -m pipeline.boundaries.genera <Natural Earth file> IT`. For France (`regions_FR.geojson`, file read on 26 December 2026) the units are 101 départements in 18 regions. At 1:10 million scale coast and borders are approximated by a few hundred metres: a site on the coast or right at a border can fall outside every region or in the neighbouring one.

## How the power of a site is estimated

The power of individual data centers is not public and almost never appears in OSM. The model derives it from geometry, with three cases of decreasing reliability.

A mapped **building** counts as its footprint, multiplied by the number of floors (`building:levels`, one if missing), times an IT power density. A **campus** of which only the land is mapped counts as 30% of its area at the same density. A site mapped as a plain **point** receives a default power.

**Outline larger than the data centre** (issue #199). If the outline covers a whole complex, the power derived from the area is too high. `data_reference/site_areas.csv` lists the area of the data centre according to a source, with the sentence copied verbatim. The rule is in `pipeline/areas.py`: the value replaces the outline in every calculation if a person has approved the row (`checked_at`) and if it is smaller. Two rows with different values for the same site cancel each other out. For a campus the area is that of the land, and the 30% built share still applies. `footprint_m2` stays the area of the outline. Today it applies only to TIM Acilia (`r7129758`): 7,900 m² according to ChannelCity (7 April 2022, read on 27 December 2026), against about 30,200 m² on the map. The source does not say whether they are ground area or the sum of the floors.

Double counting is removed before the estimate: a point inside a polygon is the same site mapped twice, and a campus containing mapped buildings is replaced by its buildings.

If the national total is known, the estimates are rescaled so that their sum matches that total. In that case OSM only decides how power is shared among sites, and the correction factor `k` in the summary says how far the assumed densities were from the real figure.

### Declared power

Where an operator has publicly declared the IT power of a site, the figure can replace the geometric estimate (issue #5). The data are in `data_reference/declared_power.csv`, one row per figure, filled in by hand from public sources that can be cited (press releases, permits, sustainability reports). Columns: OSM identifier; power in MW; kind of power (`it`, `elettrica`, or `non_indicata` if the source does not say); type of value (`installata` installed, `a_regime` at full build-out, `autorizzata` permitted, `obiettivo` project target, `non_indicato` not stated); perimeter (`edificio` building, `fase` phase, `campus`); declared PUE if any; reference date of the figure, distinct from the publication date; URL, title and a verbatim sentence of the source; read date; note. The last columns say how to read the value (issue #103): whether it is a minimum, a maximum or a point (`bound_kind`), whether a person has verified that it holds for the site and its configuration (`scope_check`), why and with which source.

A figure replaces the estimate only if it is eligible:

- it is IT power, not electrical;
- it is installed, not a project target, a permitted power or a full build-out power;
- it covers the same perimeter as the mapped site: a figure for one phase or one building does not hold for the whole campus;
- its reference date is not after the scenario date, 31 December 2025 like the national total, and not more than a year older;
- it has an https source.

A site with an eligible figure has **high** reliability: it uses the declared value as central with a ±10% range, and the declared PUE instead of the assumed one. Calibration spreads only the residual, the national total minus the declared figures, across the other sites; declared figures are never rescaled. If the declared figures exceed the national total, the other sites stay at the geometric estimate and the summary flags it (`declared_power.exceeds_national_total`). The thresholds are in `DECLARED` in `pipeline/config.py`.

An ineligible figure replaces nothing: the site stays an exploratory estimate, never a zero, and the card shows the source with the reason for the exclusion. The summary lists the excluded figures with their reason and the rows that match no site.

Today the file holds fourteen figures. Four are installed IT powers with perimeter and date, and they replace the estimate:

- **CINECA** in Casalecchio di Reno (node 10648561696): 1,850 kW of IT power installed in 2025, with a PUE of 1.3502, from its report under the European energy efficiency directive. The source gives the year, not the day: 31 December 2025 is used. For 2024 the source left room F out; for 2025 it does not say whether it is included. On OpenStreetMap the point is named "Leonardo": on 25 December 2026 the maintainer decided that it marks this centre. The power counts for the calibration of the other sites; energy and emissions come from the [declared consumption](#cited-public-data-and-ground-level-air) in the same source.
- **Aruba**: 2,000 kW in the IT1 centre and 1,200 in IT2, both in Arezzo (ways 182828550 and 45840658), 3,000 in Data Center A in Rome (way 1269297686). They come from the 2025 indicators published under article 16 of Decree-Law 131/2024, read on 26 December 2026. Aruba calls the figure "potenza installata" (installed power) and computes it "come la massima potenza IT erogabile dai moduli" (as the maximum IT power its modules can deliver). The document gives neither consumption nor PUE: energy and emissions are still computed with the general load and PUE assumptions. The ±10% range covers rounding and differences in definition: its high value can slightly exceed that maximum. The three centres in Ponte San Pietro (12,000, 8,000 and 3,000 kW) have no site among those read from OpenStreetMap.
- **Which building in Rome.** The documents of the EIA screening (procedure 13164, [opinion no. 922 of 2026](https://va.mite.gov.it/File/Documento/1410650)) say that Data Center A is the building "maggiormente distante da Via di Salone" (farthest from Via di Salone): on OpenStreetMap it is the north-east one, about 360 m from the street against 300 for the other. [Aruba's construction site plan](https://va.mite.gov.it/File/Documento/1278522) of 5 May 2025, read on 26 December 2026, confirms it: it writes "Data Center A realizzato in fase 1" (built in phase 1) on the north-east building and puts the one next to it, to the south-west, inside the works area in the drawing "Planimetria fase 2A - Datacenter B". The other (way 1269297685) is therefore Data Center B: in the opinion it is "in fase di costruzione" (under construction), and Aruba does not list it for 2025. Its estimate, computed from the floor area, may therefore be too high.

Nine do not touch the estimate and are only shown: Noviglio (below), STACK MIL01A (19 MW, announced in 2015) and MIL02 (10 MW), Aruba Rome (30 MW at full build-out for the whole campus, on two buildings), Avalon 3 (3.2 MW), Quadrivium QGEN01 (12 MW, announced), Data Felix DF01 (1 MW) and TIM Acilia (10 MW total electrical, to be checked). Eni's limits it. The two most important:

- **Noviglio** (way 945724439). Compass's press release of 8 August 2022, read again on 24 December 2026, says the site "aims to support 48MW+ of IT load with construction to begin in 2023". It is a target for the whole campus, and the "+" makes it a minimum: it neither replaces nor limits the estimate. The power installed at the end of 2025 is not documented, and the data center has only been in service since September 2026, after the scenario date: the MW that calibration assigns to it come from the area drawn in OSM and may be too many. The EIA documents for the extension (procedure 13383, 10 of 161 read) give the thermal power of the emergency generators, about 113 MW for the first building and 226 MW with the second: they are not IT power.
- **Eni Green Data Center** in Ferrera Erbognone. The press release of 29 October 2013, read again on 24 December 2026, describes it with "5.200 mq utili, fino a 30MW di potenza IT" (5,200 m² of usable floor, up to 30 MW of IT power). It is a design maximum, not the installed power, and it limits the estimate. OSM polygon w1361440709, an unnamed building, lies inside OSM relation 18908415 "Eni Data Center": the maximum of the whole centre also holds for a part of it. The configuration has changed, though: in January 2024 Eni announced an upgrade with HPC6, in a dedicated area of the centre with new liquid cooling and a maximum draw of 10.17 MVA. The press release gives no new maximum for the centre, and no source read reports one above 30 MW. This is an absence of contrary evidence, not a confirmation by the operator: anyone who finds it insufficient removes `verificato` from the row, and the building goes back to the calibrated estimate, about 53 MW.

No installed power of the largest Italian sites is documented yet with perimeter and date; sources can be read with the help of a model (below), and each row goes in only after a person has checked it.

### How far the estimate is from declared data

A declared value that is used replaces the estimate. To keep the comparison, the pipeline repeats the calculation one site at a time, without the power, PUE and consumption declared by that site and with all the others unchanged (`without_declared` in `pipeline/analysis.py`, issue #167). The result is shown next to the declared value and is not part of the estimate.

Trial of 26 December 2026 on the 72 published sites, with 609 MW national total and load 0.35 / 0.5 / 0.7:

- **CINECA, Casalecchio di Reno:** declared consumption 15,725 MWh, estimated 11,188 (1,253 – 75,183); declared power 1.85 MW, estimated 1.7 (0.3 – 6.8).
- **Aruba IT2, Arezzo:** declared power 1.2 MW, estimated 2.4 (0.9 – 4.6).
- **Aruba IT1, Arezzo:** declared 2.0 MW, estimated 5.3 (2.0 – 10.0).
- **Aruba, Data Center A in Rome:** declared 3.0 MW, estimated 10.4 (3.9 – 19.5). The declared value is outside the range.

How to read it:

- the values are declared by operators, not measured by us. Aruba's are the maximum power its modules can deliver;
- four sites do not say how accurate the estimate is for Italy, so we do not calculate an average error;
- a value inside the range does not prove that the estimate is right: the range is wide;
- emissions are not compared, because we found no public measurements for any site.

### Documented maxima and unattributed power

Calibration has a known flaw: data centers missing from OSM push their power onto the mapped sites. A site can receive more than it could host. The corrections are in the same pure functions as the estimate (`allocate` in `pipeline/estimate.py`).

- **Documented maximum.** A figure limits the estimate only if the source gives it as a maximum of IT power ("up to"), it is a full-build-out or permitted power, it covers the site or a perimeter that contains it, and a person has verified that it holds for the configuration at the scenario date. Targets, announced minimums, figures without this check and maxima that conflict with each other limit nothing: the card shows the source and the reason.
- **Total electrical power.** IT power is part of it, so it cannot exceed it (issue #195). An electrical figure can therefore limit the estimate even when it is a single or installed value, with the same check by a person. It never replaces the estimate and is not converted into IT power with an assumed PUE: as a maximum it is loose, because it includes cooling and losses. A figure that does not say whether the power is installed does not limit: this is the case of TIM Acilia (relation 7129758), where the 2022 source speaks of "una potenza elettrica totale di 10 Mw" (a total electrical power of 10 MW) over 7,900 m², while the outline on OpenStreetMap measures about 30,200.
- **Effect on the range.** The maximum says only that the power is not higher: it is not the most likely value. If the high value of the estimate exceeds it, the maximum becomes the high value, and the low and central ones go down in the same proportion (issue #197). This is our assumption, not a figure from the operator. For a limited site the area no longer counts: a building is always worth about 20%, 53% and 100% of the maximum. Before 27 December 2026 all three values stopped at the maximum; the comparisons below date from that period. The range is a sensitivity to assumptions, not a statistical interval.
- **Unattributed power.** The part removed from the central value does not go to other sites, because no data say where it is. It stays in the summary as `unattributed_it_mw`, split by reason in `unattributed_by_reason`, and in the national total, with the general load and PUE assumptions. It is not power we know to be missing: it is the part of the split that cannot be assigned. The sums by region, operator and type in the analysis cover the mapped sites (`mapped`); the `total` field includes it.

On the same input, the 71 OSM sites of 13 December 2026 with 609 MW nationally, the previous rule also used Noviglio's 48 MW as a limit. The comparison predates the CINECA and Aruba data, which bring the factor to ×3.42. What changes:

- Noviglio goes from 48 MW (range 18–90) to 116.2 MW (43.6–217.9): 34.7 MW from geometry (144,630 m² × 30% × 0.8 kW/m²) times the national factor ×3.35. Reliability stays low;
- the Eni building stays at 30 MW, with the range going from 11.3–56.3 to 19.5–30 MW;
- the unattributed share drops from 90.1 to 21.9 MW, and the total stays 609 MW;
- Noviglio's MW now use Lombardy's intensity, and the estimated total goes from 1.36 to 1.35 Mt CO2/year (range from 0.73–2.18 to 0.72–2.17);
- Lombardy's share of the mapped sites' power goes from 65% to 69%.

**Sensitivity scenario.** What would change if Noviglio were worth exactly 48 MW? It is a dc-monitor assumption, not an operator maximum: it is in `SCENARIOS` in `pipeline/config.py`, with an identifier and a version, and the main estimate never reads it. The analysis repeats the calculation with the same data and assumptions and writes the comparison in `scenarios`: 70.5 MW would move to the unattributed share, which would rise to 93.4. The site card shows the scenario in a separate box.

**Sites not yet in service** (issue #140). `data_reference/service_status.csv` lists the sites that were not in service at the scenario date, 31 December 2025. The rule is in `pipeline/service.py`:

- with `aperto_dopo` (opened later) the opening month counts, and it must be after that of the scenario;
- with `in_costruzione` (under construction) the source must be of that date or later: works seen earlier may have finished in time. If it draws on older documents, the note says so and whoever approves takes it into account;
- an https source, the exact sentence and the day a person approved the row (`checked_at`) are required. Without them the row has no effect, and the summary says why;
- with `partial=si`, that is, a part already active, the site stays in the estimate. With `non_noto` (not known) it goes out, and the card says so.

The site is worth zero, but its floor area stays in the calculation of factor k: the power it would have received goes to the unattributed share, with the reason `not_in_service`, and the other sites do not change. It is a choice: giving it to the others would raise them by up to 27% with no new data about them. The scenario on a site that is out of the estimate is not computed.

There are two rows, and they take effect from the first calculation after approval. In a simulation on the data published on 25 December 2026 they take 118.2 MW from **Noviglio** (opened in September 2026) and 10.4 MW from the second **Aruba building in Rome** (way 1269297685, under construction according to the ministry's opinion of 8 June 2026, which draws on Aruba documents from May 2025; the [construction site plan](https://va.mite.gov.it/File/Documento/1278522) shows that it is Data Center B; the [works schedule](https://va.mite.gov.it/File/Documento/1278520) put fit-out and plant installation between 9 June 2025 and 22 May 2026, across the scenario date. We do not know whether the works finished on time). The unattributed share goes from 22.8 to 151.4 MW, a quarter of the national total. The total goes from 1.36 to 1.37 Mt, because that share uses the national average intensity.

A second limit stays off: the maximum calibration factor per site (`CALIBRATION["max_site_factor"]` in `pipeline/config.py`). With k = 3.42, a limit of 1.5 would leave about half of the national power unattributed to mapped sites. There is no data yet to justify a value, because the factor k mixes two causes that today's data cannot separate: assumed densities that are too low and sites missing from OSM. The value must be chosen and documented before switching it on.

### Proposals read by a model

Finding and reading sources is the slow part of the declared power table. An assistant such as Claude can read a document and propose the row (issues #20 and #91). It does so in a conversation, through the MCP server, under the rules of [Where AI comes in, and where it does not](servizi.md#where-ai-comes-in-and-where-it-does-not). Example requests are in the [guide](https://agentengineering.it/dc-monitor/en/guida/).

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

## Personal mode: intensity by zone and by hour (issue #73)

Electricity generation by source and by bidding zone, published by Terna on the ENTSO-E Transparency Platform, cannot be republished without Terna's consent (see the [ENTSO-E](../dati/entsoe.md) page and issue #14). ENTSO-E's terms of use, however, allow using it "for any purpose whatsoever" with the source cited. For those who use the application on their own computer, with no commercial purpose and without publishing the results, there is therefore a personal mode (`pipeline/zonal.py`).

- It is switched on with `DC_MONITOR_PERSONAL_DATA=1` and a personal token in `ENTSOE_API_TOKEN`. The token is obtained by registering on https://transparency.entsoe.eu and writing to transparency@entsoe.eu with "RESTful API access" as subject; according to the help centre it arrives within three working days.
- For each of the seven Italian zones the pipeline reads actual generation per type for the last full year (document A75), one request per zone. It computes the intensity hour by hour with ISPRA's per-source factors (Rapporti 430/2026, table 1.8, year 2024): coal 862.4, natural gas 370.6, petroleum products 497.2, biomass 188.8 g CO2/kWh. The ENTSO-E type "coal-derived gas" (B03) uses the petroleum products factor: in Italy it is almost entirely the syngas from the Sarroch gasification plant, which ISPRA counts among petroleum products (table 1.1), not among steelworks gases (1326.8). Waste uses the non-renewable waste factor, 1592.5, which overestimates. Hydro, solar, wind, geothermal and storage count zero direct emissions.
- It is the intensity of what the zone produces, not of what it consumes: exchanges between zones and imports are not considered. For a data center with constant load the simple mean of the year's hours is used.
- Regions and zones come from GME's document on the electricity market zones (18 October 2023), in `data_reference/zones_IT.csv`; for Sicily, Sardinia and Calabria the match is inferred from the zone name. EIC codes come from the ENTSO-E list.
- The values go into `data/personal/zonal_IT.json`, separate from the public files. They never enter the summary, the sites GeoJSON, the ODbL ZIP or the results package: a test checks this. If the site does not already have the published average of its zone, the card shows a "Zone intensity (personal use)" row with the warning not to publish it. The estimate remains the regional one.
- A public instance, including the GitHub Pages site, must not include `data/personal/`, and must set `DC_MONITOR_PUBLIC_INSTANCE=1`: with that variable the API does not serve personal data even if the file exists. With the same variable, or inside GitHub Actions, personal mode does not start, even if the token is there.

Acceptance test of 23 December 2026, with the maintainer's token. The tests use the structure of a real response with synthetic quantities, in `tests/fixtures/entsoe_a75_sintetico.xml`: generation data are not republished. The service gives values every 15 minutes, sometimes in several blocks for the same source, and once answered 527, a gateway interruption, succeeding on retry. One year of one zone weighs 16 to 41 MB; the seven zones take about five minutes.

The service uses the A03 curve: a point holds until the next one, and values equal to the previous one are missing from the response. The reader restores them.

2025 intensity per zone, weighted by generation: NORD 233.4, CNOR 133.9, CSUD 188.3, SUD 173.5, CALA 273.5, SICI 162.8, SARD 392.2 g CO2/kWh. For comparison, ISPRA's factors for 2024 electricity production in some regions: Lombardy 235, Tuscany 167, Lazio 219, Apulia 228, Calabria 239, Sicily 237, Sardinia 429. The order of magnitude matches, with different years and methods. Before the B03 factor was corrected Sardinia came out at 686, and the comparison with ISPRA revealed the error. Until 24 December 2026 the repeated values of the A03 curve were not restored: some hours appeared to have no fossil sources and the means were wrong, above all in CNOR (162.7 instead of 135.7) and Sicily (174.4 instead of 182.2). With the fix, on the same data, no hour is left without fossil sources.

Published means (issue #81). The site is public and non-commercial: on 23 December 2026 the maintainer decided to publish only a few aggregate figures computed by us, that is the yearly mean and the monthly means of each zone. Hourly series and generation data stay in `data/personal/`. The means are in `data_reference/zonal_IT_2025.json`, generated locally with `python -m pipeline.zonal --year 2025` (the token is needed) and read by the pipeline even without a token, for example in the workflow that builds the GitHub Pages site. Each site gets the `ci_zone` property with zone and yearly mean, and the card shows it next to the estimate, which stays the regional one. The summary has the `carbon_intensity_zones` block and the ENTSO-E source in the list of sources. The ODbL ZIP contains neither: a test checks this. 2025 yearly means at constant load: NORD 232, CNOR 136, CSUD 195, SUD 185, CALA 238, SICI 182, SARD 412 g CO2/kWh. The risk must be stated: Terna's legal notes authorise reproduction only for personal, non-commercial use. The site is non-commercial but public, so only aggregates are published, and they will be removed if Terna asks.

## The assumptions, all in one file

They are in `pipeline/config.py` and are declared choices, not measured data. They should be replaced with real values where operators publish them.

- IT power density: 0.3 / 0.8 / 1.5 kW per m² of gross floor area (low / central / high).
- Load factor, that is average load over nameplate power: 0.35 / 0.5 / 0.7. The sources are [below](#where-the-load-factor-comes-from).
- PUE: 1.2 / 1.5 / 1.8.
- Power of a site mapped as a point: 0.1 / 0.5 / 2 MW.
- Built coverage of a campus: 30%.
- Maximum distance to attach a generator to a site: 300 m from the perimeter.
- Personal mode: ISPRA 2024 factors per source (coal 862.4, gas 370.6, petroleum and syngas 497.2, biomass 188.8, waste 1592.5 g CO2/kWh; other sources zero), simple mean of the hours, exchanges between zones excluded.
- Public snapshot: beyond a 10% change in the number of sites or 15% in total emissions, compared with the published data, a person has to read it.
- NO2 layer on the map: scale from 0 to 200 µmol/m², 0.05° pixels (about 5 km), minimum quality 75, at least 3 valid orbits in the month to colour a pixel, transparent up to 30 µmol/m² and fully opaque from 120 µmol/m², twelve months per run.
- Range of a site limited by a maximum (issue #197): the maximum is the high value, low and central go down in the same proportion.
- Declared value types that can limit a site's estimate, if the source gives them as a maximum and a person has verified that they apply: full build-out, permitted; for a total electrical power also installed. Sensitivity scenario: Noviglio at 48 MW, outside the main estimate. Maximum calibration factor per site: none, until a value is chosen. A site not yet in service on 31 December 2025 is worth zero, and its power stays unattributed.
- Recent months to re-read at every update of the check, if read in an earlier month: 3, the current one included. Maximum size of a downloaded results package: 50 MB. Start of the observed period in scheduled runs: July 2018.
- Output above which a plant is a grid power station and not on-site generation: 100 MW.
- Maximum age of OpenStreetMap data read from an Overpass server (`OVERPASS_MAX_AGE_DAYS`): 2 days.
- Critical issues (issue #82): air already loaded above 100 µmol/m² of tropospheric NO2, 12-month mean with at least 6 valid months, 0.1° cell containing the site; blind spot: every point, and footprints below 1000 m² from 5 MW of estimated power.
- Worker (`WORKER`, issue #89): queue checked every 30 seconds when idle, at most 5 attempts per job, waiting 1, 6, 24 and 48 hours; yearly jobs from 1 October.
- MCP server (`MCP`, issue #90): a list of sites has 50 rows unless more are asked for, at most 200; at most 50 jobs, 60 runs in the history and 15 operators in the summary; the comparison between two runs reports changed sites with the same threshold as the analysis (25%).
- Reading a source (`ASSISTED`, issue #91): documents up to 5 MB, 60,000 characters per answer (the rest with a new request), at most 3 redirects, 60 seconds in all, 8 documents kept in memory. The same place lists the expressions that mean "IT power" (`it_phrases`), for example "carico IT" or "IT load": if the quoted sentence contains none, the proposal is "ambigua".
- Range around a declared yearly consumption (`DECLARED["energy_range"]`, issue #126): ±10%, for the distance between the year of the figure and that of the scenario and for small differences of perimeter.
- Ground-level air (`AIR_STATIONS`, issue #126): the nearest NO2 station within 10 km is attached; the yearly mean is published only with at least 75% of the hours of the year valid.
- Built surface around uncheckable sites (`BUILT`, issue #183): a 50 m circle around the point or the centre of the footprint; an area with no building within 1 km counts as not covered by the height map; after 3 errors in a row on one map it is left alone. It does not enter the estimate.
- Images before and after the works (`VIEWS`, issue #185), for Italy only: a 1 km box at 10 m per pixel; sites with a footprint of at least 1500 m²; season from May to September; one single day, the most recent with at least 98% of the box free of clouds, shadows or snow; colours brightened 2.8 times; after 3 errors in a row the service is left alone; at most 60 KB per image. The estimate does not read them.
- What is missing on OpenStreetMap (`OSM_GAPS`, issue #183): a building within 50 m of the point is a candidate to check, chosen among those Overpass finds within 200 m, because Overpass measures the distance from the walls; at most 5 buildings per task. It does not enter the estimate.
- Year of the regional ISPRA factors (`REGIONAL_CI`): 2024, to be updated together with `data_reference/regional_ci_IT.csv`.

### Where the load factor comes from

Until December 2026 it was 0.4 / 0.6 / 0.8, without a source. The maintainer chose 0.35 / 0.5 / 0.7 on 26 December 2026 (issue #163), after a comparison with the figures below, read on the same day. It is still an assumption. Unless stated otherwise, the ratio is our own calculation: total energy / PUE / (IT power × hours in the year).

- **Italy, 2025 period: 0.52.** 42 centres, 131,900 kW of IT power, 863,562,045 kWh, PUE 1.43. In the 2024 period it was 0.42, with 33 centres, 113,348 kW, 634,857,393 kWh and PUE 1.52. Source: [European Commission dashboard](https://link.europa.eu/q7x39t) on data centres, updated on 26 November 2026, © European Union, CC BY 4.0.
- **Fifteen countries of the Union, 2025 period: 0.42.** 1,053 centres, 5,568,841 kW of IT power, 27,021,740,983 kWh, PUE 1.31. France alone gives 0.45. Same source.
- **French colocation, 2024: 0.36.** About 600 MW and 1.9 TWh of IT equipment alone, for 23 operators. Source: [Arcep, Pour un numérique soutenable 2026](https://www.arcep.fr/fileadmin/user_upload/observatoire/enquete-pns/edition-2026/enquete-annuelle-pour-un-numerique-soutenable_edition2026_mai2026.pdf), cited figures.
- **Germany, 2026: 0.52.** 3,300 MW and 15 billion kWh of IT equipment alone: these are Borderstep estimates, not declarations. Source: [Bitkom study 2026](https://www.bitkom.org/sites/main/files/2026-12/bitkom-studie-rechenzentren-in-deutschland-2026.pdf), cited figures.
- **CINECA, Casalecchio di Reno, 2025: 0.72.** 1,850 kW of IT power, 15,724,746 kWh, PUE 1.3502. Source: [CINECA's report](https://cineca.amministrazionetrasparente.cineca.it/archiviofile/cineca/Informazioni%20ambientali/2026_CINECA_Direttiva%20Efficienza%20Energetica%202023-1791.pdf), cited figures.
- **Another assumption, for comparison: 0.5-0.6** for commercial centres, in the [report by the University of Padua and WWF](https://www.wwf.it/uploads/WWF-Report-Data-Center-2026.pdf).

The central value is close to the most recent Italian figure, the low one to French colocation, the high one to CINECA. Four cautions apply:

- the 42 Italian centres are about 22% of the 609 MW and may not represent the others;
- the figures are declared by the operators: in its [first report](https://op.europa.eu/o/opportal-service/download-handler?identifier=83be4c3e-5c79-11f0-a9d0-01aa75ed71a1&format=PDF&language=en&productionSystem=cellar) the Commission considered 70.1% of the centres reliable;
- the [European regulation](https://eur-lex.europa.eu/eli/reg_del/2024/1364/oj) counts the nominal power of the installed equipment or, where it cannot be determined, the maximum the centre can handle. We have not found the exact definition of the Politecnico total: the two kinds of power may not coincide;
- 609 MW is the power at the end of 2025. Newly opened centres fill up gradually, and a full year at that load may be an overestimate.

The PUE stays at 1.5, although the Italian centres in the dashboard declare 1.43.

## First result: the Italian total

With 609 MW of IT capacity, the central assumptions and the 2025 intensity of the Italian grid:

    609 MW × 0.5 × 1.5 × 8760 h = 4.00 TWh/year
    4.00 TWh × 284.78 g/kWh    = 1.14 Mt CO2/year   (range 0.64 – 1.91)

This number, with the national average alone, does not depend on OSM. With the regional intensity the total depends on where the sites are: with the 71 OSM sites of 13 December 2026 and the load factor of the time (0.4 / 0.6 / 0.8) it was 1.36 Mt CO2/year (range 0.73 – 2.17), CINECA's declared consumption included, with the unattributed share at the national average. About two thirds of the mapped sites' power is in Lombardy, where the factor is slightly below the average.

## Region, province and municipality of each site

To say whom to ask for a figure one must know which authority each site falls under (issue #113). `pipeline/places.py` asks OpenStreetMap, through the administrative areas that contain the point: it works in every country and needs no boundary files. The place is in the site's `place` field, with name and official code (ISO 3166-2, ISTAT, INSEE and similar), and does not enter the estimate.

- The `admin_level` values are in `PLACES` in `pipeline/config.py`: 4 for the region, 6 for the province, 8 for the municipality. A country with different levels is added there. A city that is also a region, such as Berlin, counts as a municipality.
- Tried on 25 December 2026: all 72 Italian sites in 2.6 seconds, 80 French sites in 4.5, and one point each in Germany, Spain, the United Kingdom, Ireland and the Netherlands. In Ireland OpenStreetMap has no regional level: the "What's missing" page uses the county instead. In other countries the levels must be checked before use.
- If OpenStreetMap does not answer, the places of the previous run stay, for the sites that have not moved, and the calculation goes on. With `--overpass-json` and `--osm-geojson`, which work offline, the place is not read.
- `python -m pipeline.places --country IT --data FOLDER` adds the places to data already calculated, without redoing the estimate or the verification. If the reading fails it writes nothing.

## Cited public data and ground-level air

Next to the estimate each site carries the figures that others have already published (issue #126). Only an eligible declared consumption enters the estimate; the other fields do not.

- **Declared consumption** (`declared_energy`): total yearly consumption and PUE published by the operator, for example under article 16 of Decree-Law 131/2024. The data are in `data_reference/declared_energy.csv`, with the sentence of the source and the read date. A consumption is eligible only if its year is that of the scenario or the one before, the perimeter is that of the site and a person has written `verificato` in `scope_check`. An eligible consumption takes the place of the energy calculated from power, load and PUE, with a ±10% range, and emissions are recalculated with the grid intensity: they remain an estimate. Power, calibration and confidence of the site do not change, and the totals add up the energy used for each site. A site refuted by the satellite stays at zero. Today the only row is CINECA's in Casalecchio di Reno: 15,725 MWh in 2025, PUE 1.3502, read on 25 December 2026. The point on OpenStreetMap is called "Leonardo", which is however at the Bologna Technopole: on 25 December 2026 the maintainer decided that the point, drawn in Casalecchio, marks that centre. For 2024 the source left room F out and for 2025 it does not say whether it is included: the true consumption may be higher.
- **Cited operator and opening** (`cited`): from press releases, newspapers and directories, in `data_reference/calibration_sites.csv`. The operator written on OpenStreetMap stays first; a link inferred by us is marked `probabile`.
- **Nearest station** (`air_station`): the yearly NO2 mean measured at ground level by ARPA Lombardia, licence CC0 1.0, read at every run with network access. The station measures the air at that point, traffic and heating included: it does not say how much a data center emits. Only the hours ARPA marks as valid (`VA`) count. Outside Lombardy and the sites close to its border the field is missing. If the service does not answer the calculation goes on, and the summary says `performed: false`.
- **Searches made** (`source_searches` in the summary): where a figure was looked for and with what outcome, from `data_reference/source_searches.csv`. "Not found" says where we looked, not that the figure is not there.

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

## What is missing on OpenStreetMap

For each site `pipeline/osm_gaps.py` writes what is missing (issue #183), in the `osm_missing` field: the building outline, the name, the operator, the number of floors. Floors are not asked for a campus perimeter, where that tag does not belong. Generators are not listed: it may be true that there are none.

- **Buildings to check** (`osm_candidates`): for sites mapped as a point, the buildings already drawn that contain the point or lie within 50 m. Being close does not prove they are the data center, and the estimate does not read them. Trial of 27 December 2026: of the 24 Italian points, 19 fall inside a drawn building, 4 have one nearby and 1 has none.
- **MapRoulette file**: at every run the pipeline writes `osm_tasks_XX.geojson`, one task for each site with something missing. A person can load it into [MapRoulette](https://maproulette.org). It contains OpenStreetMap data only: values declared or cited by other sources stay out, because the mapper checks licence and source.
- **No automatic writing.** The OpenStreetMap rules on [automated edits](https://wiki.openstreetmap.org/wiki/Automated_Edits_code_of_conduct), read on 27 December 2026, require a discussion with the community first. Here a person decides and writes.
- **Items close by themselves.** When someone completes a site, the next run reads the new data and removes the item from the page and from the file.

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

On the Overpass data of 13 December 2026, calibrated on 609 MW and with the load factor of the time (0.4 / 0.6 / 0.8):

- Lombardy holds 32 of the 71 sites and 70% of the estimated emissions, followed by Emilia-Romagna (11%) and Piedmont (6%); no site falls outside the regions;
- the top ten sites make up 62% of the total;
- the 31 sites without an operator in OSM carry 47% of the power: the aggregate by operator says little until that information is there;
- with calibration, density, campus coverage and point power change the total little and the breakdown a lot: the share of the top ten ranges from 57% to 64% with density and from 53% to 65% with point power. Load factor and PUE move the total from 0.91 to 1.81 Mt and from 1.09 to 1.63 Mt;
- without calibration density is the assumption that weighs most: the total ranges from 0.18 to 0.73 Mt;
- the checks flag a 14.5-hectare footprint, the already known Noviglio campus, and two groups of buildings 3-23 m from each other, to be verified in OSM.

## Limits to know before publishing numbers

OSM coverage is uneven: many data centers are not mapped, or are mapped as generic industrial buildings. With calibration the national total stays correct, but the power of the missing sites is attributed to the ones present.

Power density varies by an order of magnitude between a colocation hall and an AI campus. The per-site value therefore has a very wide range and must always be shown with its reliability label.

The grid factor is an annual average, corrected by region in Italy. It does not distinguish market zones, hours of the day, or who buys renewable energy.

Public Overpass instances are meant for light use. A reply with OpenStreetMap data more than 2 days old (`OVERPASS_MAX_AGE_DAYS`) is refused and the next server is tried; if the date is missing it is accepted with a warning: on 24 December 2026 a fallback server returned a copy frozen at 28 July. Recurring worldwide coverage needs its own instance or an extract processed with osmium and read with `--osm-geojson`.

The tile servers of openstreetmap.org are not suited to a site with traffic: in production the map uses self-hosted vector tiles (see [Map background](interfaccia.md#map-background)).

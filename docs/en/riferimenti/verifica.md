# Checks, critical issues and tests

What the satellite checks, with which thresholds, and what has been tried on real data. No check confirms the estimated emissions of a site.

## The satellite check status

It is switched on with `--verify` and gives one of four outcomes per site.

**Consistent.** The footprint is built and, where the signal is measurable, NO2 has not increased after opening.

**Underestimated.** NO2 around the site increased after opening. It hints at on-site combustion, turbines or generators, which the grid-based estimate does not include.

**Refuted.** The footprint is still vegetated land. The site's estimate is set to zero and its power does not enter the allocation.

**Not checkable.** The site is mapped as a point, has a footprint below 1000 m², is a campus with vegetation, or there are no useful observations.

The two checks work as follows.

The **building** check reads the monthly Sentinel-2 NDVI series inside the footprint. A month counts only if at least half of the polygon's pixels are free of clouds, shadows or snow (`s2_min_valid_fraction` = 0.5): in Noviglio January 2026 had 10 valid pixels out of 1797 and must not move the construction date. A mean NDVI over the last year above 0.40 means vegetation, so the site is refuted. A **campus** is the exception (issue #199): its outline is a plot of land that the model assumes to be only 30% built, so greenery is expected and the site stays not checkable. The price is that a campus that is still all field is no longer flagged. Below 0.25 means a built surface or bare soil, so it is compatible. The last vegetated month of the series dates the removal of vegetation, used as the opening date.

The **NO2** check compares the ratio between the value on the site and the regional background in the 24 months before opening with the same ratio afterwards, skipping the first 6 months. An increase of at least 20% is an anomaly. Comparing the same place removes the effect of a nearby city, which would make the absolute value misleading. It runs only on sites above 20 estimated MW and only if the opening date falls within the observed period. After the start-up, 24 months are considered (`no2_after_months`), and only that window is requested from Sentinel-5P, because each year of daily data takes about 75 seconds of processing. The monthly mean is computed from the daily values and counts only with at least 5 observed days (`no2_min_days`). The opening date is the documented entry into service, when there is one; otherwise vegetation removal.

Three limits must be stated clearly. NDVI does not tell a finished building from a construction site or a yard: the check can refute, not certify that the data center is running. Without a documented entry-into-service date, the opening date is really the start of construction. The NDVI thresholds are calibrated on real cases; the NO2 ones are not, because there is no on-site combustion case to test them against (see below).

### The images before and after

When the check finds the month in which the vegetation was removed, `pipeline/views.py` reads two Sentinel-2 images of the same 1 km box (issue #185): one from the last May–September season that ended before that month, one from the last complete season. Each is a single clear day, with its date. They help to understand the site: they change neither the verification status nor the estimate, and they do not say what is inside the building.

The trial of 27 December 2026 covered the 13 sites with works seen by the satellite. All of them had a clear day before and one after. The change is visible at 11 sites; it cannot be made out at the two with a footprint under 1500 m², which are therefore left out. An image already read is kept, and the recent one is renewed once a year. If the service does not answer, the previous one stays.

### Where Sentinel-2 cannot see

A point without an outline and a footprint below 1000 m² cannot be checked with Sentinel-2. For these sites `pipeline/built.py` reads two ready-made Copernicus maps, within 50 m (issue #183). The result is in the `built` field, on its own: it changes neither the check status nor the estimate.

- **Land cover 2020**, worldwide: it says whether something built was there. Roads and car parks count too. According to the validation report, in Europe only 55.3% of the pixels marked as built really are.
- **Building height 2021**, some cities only: it says whether the map shows a building. The provider states that it is not yet validated. If there is no building within 1 km, the area counts as not covered.

The outcomes are `presente` (present), `assente` (absent), `non_coperto` (not covered) and `non_letto` (not read). "Present" does not mean that the building is the data center. "Absent" is an invitation to check the position on OpenStreetMap, or points to a building more recent than the map. The two maps are fixed editions: a successful reading stays valid until the site moves. If the service does not answer the outcome is `non_letto`, never "absent", and the calculation goes on.

Trial of 27 December 2026 on 12 known places: 4 fields read as cropland, 8 car parks and warehouses as built. The height map shows no building on 3 of the 4 car parks.

There is no equivalent source for the air. Below 20 MW estimated, no open Copernicus data separates a data center from its surroundings: what remains is the nearest ground station, declared data and the registers of generators.

### Threshold calibration (issue #4)

On 23 December 2026 the thresholds were compared with two sets of real cases, using the series read from Copernicus and recorded in `tests/fixtures/`. `python -m scripts.calibrate_rules` repeats the comparison without network.

- **Sites with a known history.** `data_reference/calibration_sites.csv` collects 59 figures on 24 Italian sites: start of works, entry into service, power, previous land use and, since issue #126, operator. Each figure has its source and a verbatim quote. The most important quotes were rechecked on the page, including ECMWF's statement on the start of works in Bologna in December 2018 and the inauguration of Noviglio on 22 September 2026.
- **Negative controls.** Twelve OSM polygons that are not data centers, south of Milan, chosen with a fixed rule (the first four by identifier in each class): four fields, four car parks, four warehouses.

Outcome of the **building** check, on 14 known sites with an observable footprint: 13 classified as expected.

- Where the date can be derived, vegetation removal always precedes entry into service, by 11–39 months. Noviglio: works since November 2023, in service since September 2026.
- Sites built before the series (Eni Ferrera, Stack Siziano) show as already built. Those on already sealed areas or in existing buildings (ECMWF Bologna, Data4 Cornaredo) show as built but not dated, as expected.
- The only case that does not fit is Avalon 3 in Milan. Works started in October 2021, but the plot had NDVI 0.07 already in 2018: the check cannot date construction on an area already without vegetation.
- Among the negative controls no field shows as built. Three show as vegetated, one with NDVI 0.39 stays "not checkable". Seven car parks and warehouses out of eight show as built, the remaining car park is "not checkable". This is the known limit: the check sees the surface, not what is inside, and the site's identity comes from OpenStreetMap.
- The thresholds stay at 0.40 and 0.25. On the known sites they give the same outcomes across the whole range 0.35–0.40 by 0.25–0.30. The 34 Italian sites observed have recent NDVI up to 0.22. Lowering the vegetated threshold to 0.35 would also classify the fourth field, but four fields are few and a false "refuted" zeroes a real site's estimate.

Outcome of the **NO2** check, on 9 sites with a documented entry into service: the site/background ratio after start-up changes between −8% and +3%, and no site exceeds the 20% threshold. This is what to expect from grid-powered data centers. The range from −8% to +3% is the signal's noise, and the threshold is more than twice that. No reference site, however, has documented on-site generation after 2018: whether the check can see real combustion remains unproven, and the threshold remains an assumption.

One correction came from the calibration. The NO2 comparison used vegetation removal, that is the start of works, as the opening date. It now uses the entry-into-service date documented in `calibration_sites.csv`, when there is one. In Noviglio the previous comparison set before against during construction. Now the site shows as "not checkable" until, after start-up, there are enough months to compare.

A secondary point remains to be checked: OSM polygon w1115952168 in Bologna loses its vegetation in December 2018, the same month ECMWF works began, but no source says it is part of that site.

## Critical issues on the map (issue #82)

The critical-issue signals, in the site card and in the list filters, show where the estimate or the environment needs attention. The signals are computed in `pipeline/criticality.py` with pure functions, after the verification, and they do not change the estimate. None measures a site's emissions: each points to a missing piece of data, and the [criticality page](../algoritmi/criticita.md) explains for each who has it and what can be done.

- **Underestimated**: the verification status of the same name, i.e. NO2 rising after opening.
- **Refuted**: the verification status of the same name, i.e. a footprint still vegetated.
- **Combustion without a check**: combustion generators mapped in OSM, or estimated power above the NO2 threshold (20 MW), and no successful NO2 comparison.
- **Air already loaded**: the mean of the last twelve months of Sentinel-5P tropospheric NO2 in the 0.1° cell containing the site (about 11 × 8 km), above 100 µmol/m². It is environmental context: it says how loaded the local air is, not how much NO2 the data centre produces.
- **Blind spot**: a site Sentinel-2 cannot check. A point always is, because its size is unknown and it gets the same assumed power as every other point, except where a source states the installed one; a footprint below 1000 m², when the estimated power reaches 5 MW. A large site without an outcome, because of clouds, mixed surface or an unavailable service, is not a blind spot: the card gives the reason.

«Air already loaded» colours the circles on the map when "Air of the area" is chosen; the site card lists all signals in the order above, each linking to its paragraph on that page. Air NO2 is read only with CDSE credentials, with one request per cell (sites in the same cell share it, several cells in parallel) and the observation registry as for the verification; later runs ask only for new months. With only the results package, the «air already loaded» signal is missing.

The 100 µmol/m² threshold is an assumption to be calibrated. In the first run over Italy (23 December 2026, 67 sites) the means range from 18 to 116 µmol/m², median 77: with 70 half the sites lit up, with 100 the most loaded third remains, the core of the Milan area. In that run: 4 sites with combustion without a check (between 22 and 48 MW, Noviglio included), none underestimated or refuted. Reading the air cost about twenty requests and less than one processing unit, out of 10,000 free per month, because some cells were already in the registry.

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

Decision of 23 December 2026: the project is for personal use, so no instance publishes the package and no signature is planned. Each installation with its own Copernicus credentials writes it and uses it locally. The mechanism stays ready: a public instance could serve it from its own API. At that point a signature should be added, so that whoever downloads it can check who produced it. The Copernicus terms, read on 23 December 2026, allow redistributing derived data with the attribution "Contains modified Copernicus Sentinel data [Year]", which the package carries (see [NO2 layer on the map](interfaccia.md#no2-layer-on-the-map)).

## State of the checks

Verified with automated tests on geometries and series of known value: area calculation, reassembly of multipolygons, removal of double counting, emissions arithmetic, calibration, check-status rules, zeroing of refuted sites, API and security headers. The page was checked in a browser on synthetic data, on desktop and mobile, including the fact that names taken from OSM cannot inject HTML.

**Verified against Overpass on 13 December 2026.** The query for Italy written with regular expressions on tag values timed out on `overpass-api.de` after 136 seconds, while the other two instances returned non-JSON pages. Rewritten with exact comparisons (`telecom`, `building` and `industrial` equal to `data_center` or `data_centre`), it answered in 42 seconds. The response is recorded in `tests/fixtures/overpass_IT_2026-12-13.json` and a test uses it.

The result on those data, of 13 December (today's figures are on the map):

- 77 OSM elements: 48 ways, 26 nodes, 3 relations.
- 71 sites kept: 43 buildings, 5 campuses, 23 points. 3 points falling inside an already counted polygon were dropped; no campus with mapped buildings and no nested building. The 3 relations were being lost, because the query of the time did not ask for their members: fixed on 27 December 2026 (issue #192).
- 20 sites without a name and 31 without an operator in OSM.
- Geometry alone gives 181.9 MW of IT power. The calibration factor `k` is 3.35: to reach the national 609 MW the powers must be more than tripled. The most likely cause is the incomplete coverage of OSM rather than the assumed densities, but the current data do not allow the two to be separated (see #5 and #21).
- The national total does not change: 1.37 Mt CO2 per year, range 0.73–2.19.

Known limits that emerged from checking the ten largest sites, noted and not corrected in the code because they are not reading errors:

- The largest site is a 14.5-hectare campus at Noviglio, mapped as land only: it is worth 116 estimated MW with the 30% built coverage. The value depends entirely on that assumption: the only public figure found, 48 MW+ of IT load, is a 2022 project target and does not replace the estimate (see [Declared power](calcolo.md#declared-power)).
- Three of the ten largest buildings have neither name nor operator: they are tagged `building=data_center` but cannot be checked from OSM alone.
- After calibration a 1582 m² building on 5 floors receives 21 MW: the number of floors counts as much as the footprint.

**Verified against Copernicus on 22 December 2026 (issue #3).** First real run of `--verify` on Italy, from July 2018 to December 2026, with the responses recorded in `tests/fixtures/cdse_*.json` and used by the tests. `python -m scripts.probe_cdse` repeats the test on one site. The service behaved differently from what the documentation suggested, and the code was corrected:

- With a monthly interval Sentinel-5P uses a single acquisition per month: half of the months came out empty because of clouds. Daily intervals are now requested and the monthly mean is computed in the pipeline. In 2024 in Noviglio all 12 months have a value, with 12–28 valid days each.
- With the `timeliness: OFFL` filter the Sentinel-5P catalogue starts in July 2022: earlier years are under `RPRO`, the reprocessing. The filter was removed.
- A Sentinel-5P request over 4.5 years got a 504 response: requests are split into stretches of one calendar year. The service answers 429 when the limit is exceeded: the request is repeated.
- Months without data have `"mean": "NaN"` written as a string. The token lasts 30 minutes and the check longer: it now renews itself.
- Sentinel-2 also counts the pixels outside the polygon as "no data"; the polygon's pixels are in `geometryPixelCount`.

Observed values: tropospheric NO2 between 4·10⁻⁵ and 1.9·10⁻⁴ mol/m² around Noviglio, higher in winter, the expected order of magnitude.

Measured costs, in the `x-processingunits-spent` header: about 2.4 processing units for one year of daily Sentinel-5P data on a box, and about 1.6 for five years of Sentinel-2 on a 14-hectare polygon. The first complete check of Italy cost 78 units and 38 requests. The second, with the Sentinel-2 series already cached and Sentinel-5P extended to the years from 2018, cost 65 units, 34 requests and 19 minutes. The complete recalculation of Italy with verification, on 24 December 2026, took about an hour. The free Copernicus Data Space quota is 10,000 units and 10,000 requests a month, with 300 a minute (https://documentation.dataspace.copernicus.eu/Quotas.html, read on 22 December 2026). The summary reports the use of each run in `verification.cdse_usage`. The series read stay in the PostGIS archive or, without an archive, in `data/cache/cdse/`, and a new run asks only for the missing months (issue #56).

Outcome on 72 sites: 34 consistent, 38 not checkable, none refuted or underestimated.

- Sentinel-2: 24 sites are points without a footprint and 14 have a footprint below 1000 m². Of the remaining 34, 21 were already built in July 2018 and 13 show vegetation removal between December 2018 and May 2025.
- Noviglio: farmland until October 2023, NDVI between 0.1 and 0.2 since November 2023. This is consistent with the start of works announced for 2023, but does not tell a construction site from a finished building.
- Sentinel-5P: the check was possible on 3 sites, above 20 MW and opened within the period. Change in the site/background ratio: +1% in Noviglio, −1% and +1% for two Stack Infrastructure buildings. No anomaly, as expected for grid-powered sites: at the scale of a TROPOMI pixel the data center cannot be told from the background. The other 4 sites above 20 MW were already built at the start of the series.

A first real reading attempt on 12 December 2026, made from a browser, had failed on all three public instances: `overpass-api.de` replied with a message permanently blocking requests, the other two with an internal server error. All three answered HTTP 200, which is why the pipeline now checks the content of the response rather than the status code alone. If the block happens again from your terminal, the reliable route is the Geofabrik extract of Italy filtered with osmium and read with `--osm-geojson` (see [Input from an OSM extract with osmium](installazione.md#input-from-an-osm-extract-with-osmium)).

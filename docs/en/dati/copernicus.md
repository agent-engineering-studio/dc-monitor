# Copernicus: Sentinel-2 and Sentinel-5P

Copernicus is the European Union's Earth observation programme. Sentinel-2 photographs the ground, and tells us whether there is vegetation where the map shows a data centre. Sentinel-5P observes nitrogen dioxide (NO₂) in the air. The satellite does not see the emissions of a data centre powered by the grid: it can refute an estimate or flag it as incomplete.

![Copernicus logo](../../immagini/copernicus.png)

The Copernicus trade mark is owned by the European Union, and the European Commission manages the programme. We show it to say where the data come from, under the [licence on the use of the trade marks](https://eu-space.europa.eu/copyright-and-licences), read on 27 December 2026. dc-monitor is an independent project: the European Union has not endorsed or certified it. The MIT licence of the code and the ODbL licence of the data do not cover the logo.

## In brief

- **Published by**: Copernicus Data Space Ecosystem.
- **Address**: https://dataspace.copernicus.eu/
- **Registration**: an account is needed, see [keys](chiavi.md).
- **Key**: identifier and secret of a client, in the variables `CDSE_CLIENT_ID` and `CDSE_CLIENT_SECRET`.
- **Cost**: the free quota is 10,000 processing units and 10,000 requests a month, at 300 a minute (read on 22 December 2026 at https://documentation.dataspace.copernicus.eu/Quotas.html). A processing unit is how the service counts consumption.
- **Licence**: free and open data, terms at https://dataspace.copernicus.eu/terms-and-conditions. Attribution: «Contains modified Copernicus Sentinel data [Year]».
- **How often it changes**: observations arrive all the time. Monthly series are used here.
- **Read on**: in the sources of each run. In the published snapshot the last month observed is {{s:verification.last_month|mese}}.

## What it is for here

- **Sentinel-2** reads the NDVI, a vegetation index, inside the outline taken from [OpenStreetMap](openstreetmap.md). Above {{s:verification.rules.ndvi_vegetated|2}} it is vegetated land and the estimate for the site is set to zero, unless only the land is mapped: there greenery proves nothing. Below {{s:verification.rules.ndvi_built|2}} it is built or bare ground.
- **Sentinel-5P** compares NO₂ over the site with that of the surroundings, before and after opening. A rise flags possible on-site combustion. It applies only from {{s:verification.rules.no2_min_it_mw|0}} MW estimated.

The statuses are consistent, underestimated, refuted and not checkable. In the snapshot: {{s:verification.by_status.coerente|0}} consistent, {{s:verification.by_status.non verificabile|0}} not checkable, {{s:verification.by_status.sottostimato|0}} underestimated, {{s:verification.by_status.smentito|0}} refuted. See [how it works](../come-funziona.md). On the map they read "building seen", "NO₂ rising", "building not seen" and "not checkable".

## How to get it

1. Register and create the OAuth client (an access for programs), following the steps in [keys](chiavi.md).
2. Put the two variables in the environment.
3. Run the verification, with the NO₂ layer of the map:

        python -m pipeline.run --country IT --national-mw {{s:national_it_mw_reference|cmd}} --verify --verify-from 2018-07-01 --verify-to YYYY-MM-01 --no2-layer

4. The output is `observations_IT.json` (charts), `verification_IT.json` (results bundle), `no2_IT.json` and one PNG image per month in `no2/`.

**Without credentials** you can use a bundle written by someone who has them, with `--verify` and `--verification-bundle`, or with `DC_MONITOR_VERIFICATION_URL` (https addresses only). The project publishes no bundle today: ask whoever runs the verification.

    python -m pipeline.run --country IT --national-mw {{s:national_it_mw_reference|cmd}} --verify --verification-bundle verification_IT.json

## How the project uses it

The modules are [sentinel2.py](https://github.com/agent-engineering-studio/dc-monitor/blob/main/pipeline/sentinel2.py), [s5p.py](https://github.com/agent-engineering-studio/dc-monitor/blob/main/pipeline/s5p.py), [verify.py](https://github.com/agent-engineering-studio/dc-monitor/blob/main/pipeline/verify.py), [no2_layer.py](https://github.com/agent-engineering-studio/dc-monitor/blob/main/pipeline/no2_layer.py) and [verification_bundle.py](https://github.com/agent-engineering-studio/dc-monitor/blob/main/pipeline/verification_bundle.py).

- **Statistical API** (returns numbers): monthly Sentinel-2 NDVI, without clouds, shadows and snow. Daily Sentinel-5P NO₂, with minimum quality 75, from which the monthly mean is computed.
- **Process API** (returns images): one PNG a month over the country, and two Sentinel-2 images for the sites with works seen by the satellite. The browser never talks to Copernicus.
- **Processing units**: the published verification made {{s:verification.cdse_usage.requests|0}} requests and spent {{s:verification.cdse_usage.processing_units|0}} units. The NO₂ layer spent {{s:no2_layer.cdse_usage.processing_units|0}}.
- **Register of months**: the months already requested are kept, in files or in PostGIS. Only missing ones are requested, and recent ones (a window of {{c:VERIFY_UPDATE.refresh_months|0}} months) are read again if read in an earlier month.
- **Bundle**: it carries observations, not verdicts. It has a SHA-256 fingerprint that detects a damaged file, not a forgery.
- **Air**: the mean NO₂ around a site gives the circles on the map their colour when "Air of the area" is chosen, and is shown in the card of every site.

## If it is missing

- Without `--verify` the estimate is made anyway, without verification statuses.
- With `--verify`, with neither credentials nor bundle, the command stops with an error. The scheduled monthly run instead skips the verification and records it in the log.
- If Sentinel-2 does not reply for a site, the building check is not checkable, with the reason. If Sentinel-5P does not reply, the air comparison is missing: the site can stay "consistent" for the building alone, and the card says so.
- With the bundle alone the «air already loaded» signal is missing.
- Without credentials no NO₂ images are written.

## Limits

- NDVI cannot tell a data centre from a warehouse or a building site.
- An NO₂ pixel covers about 3.5 × 5.5 km: it includes traffic and industry.
- The NO₂ threshold is an assumption: no case of on-site combustion has put it to the test.

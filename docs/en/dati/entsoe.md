# ENTSO-E: intensity by bidding zone

ENTSO-E is the association of European electricity grid operators. On its transparency platform, Terna, the Italian grid operator, publishes how much electricity is produced, source by source, in each Italian bidding zone. The project derives from it the CO₂ (carbon dioxide) per kilowatt-hour of each zone.

## In brief

- **Published by**: ENTSO-E Transparency Platform, with Terna data.
- **Address**: https://transparency.entsoe.eu (for programs: https://web-api.tp.entsoe.eu/api)
- **Registration**: an account is needed, and access for programs must be requested separately. See [keys](chiavi.md).
- **Key**: a personal token, in the variable `ENTSOE_API_TOKEN`.
- **Cost**: no payment.
- **Licence**: the terms of use allow use «for any purpose whatsoever» citing the source, but ask for the owner's consent if its rights are at risk. Generation by source is not among the data reusable under CC BY 4.0. Notes: https://transparencyplatform.zendesk.com/hc/en-us/articles/40921911218961
- **How often it changes**: the platform receives data all the time. The means published by the project are yearly, today for {{s:carbon_intensity_zones.year|cmd}}.
- **Read on**: 23 December 2026.

## What it is for here

It is extra information next to the estimate. The card of each site shows the mean intensity of its zone. The estimate stays the regional one from [Ember](ember.md) and [ISPRA](ispra.md).

Published annual means for {{s:carbon_intensity_zones.year|cmd}}, in g of CO₂ per kWh:

- NORD (north): {{s:carbon_intensity_zones.zones.NORD.mean_g_kwh|1}}
- CNOR (centre-north): {{s:carbon_intensity_zones.zones.CNOR.mean_g_kwh|1}}
- CSUD (centre-south): {{s:carbon_intensity_zones.zones.CSUD.mean_g_kwh|1}}
- SUD (south): {{s:carbon_intensity_zones.zones.SUD.mean_g_kwh|1}}
- CALA (Calabria): {{s:carbon_intensity_zones.zones.CALA.mean_g_kwh|1}}
- SICI (Sicily): {{s:carbon_intensity_zones.zones.SICI.mean_g_kwh|1}}
- SARD (Sardinia): {{s:carbon_intensity_zones.zones.SARD.mean_g_kwh|1}}

These are the project's calculations with ISPRA factors by source. How regions map to zones is in [boundaries](confini.md).

**What is public.** The annual mean and the monthly means of each zone. **What is not.** Hourly series and generation data. The means are not in the ODbL ZIP.

## How to get it

1. Nothing is needed for the published means: they are in [data_reference/zonal_IT_2025.json](https://github.com/agent-engineering-studio/dc-monitor/blob/main/data_reference/zonal_IT_2025.json), and the pipeline reads them without a token.
2. To recalculate them, get the token with the steps in [keys](chiavi.md) and put it in the environment.
3. Rewrite the reference file:

        python -m pipeline.zonal --year 2025

4. For **personal mode**, also set `DC_MONITOR_PERSONAL_DATA=1` and run the pipeline for Italy. The result, with hourly values, goes into `personal/zonal_IT.json`, in the data folder.

## How the project uses it

The module is [pipeline/zonal.py](https://github.com/agent-engineering-studio/dc-monitor/blob/main/pipeline/zonal.py).

- It reads document A75, actual generation per type: one request per zone, for one year.
- It counts production, not consumption: pumping is excluded.
- Hour by hour, it multiplies each source by its factor and divides by total production. Hydro, solar, wind, geothermal, nuclear and storage count zero direct emissions.
- The annual mean is the simple mean of the hours, as for a constant consumption.
- **Curve A03**: the service does not repeat a value equal to the previous one. The module rebuilds it, up to the next point. Until 24 December 2026 it did not, and some published means were wrong.
- Personal mode is for your own use. It does not start with `DC_MONITOR_PUBLIC_INSTANCE=1` or inside GitHub Actions. With the first variable the application does not serve personal data.
- Once a year the worker, in personal mode, writes the means as a proposal. A person moves them into the reference file.

## If it is missing

- Without a token and without personal mode the estimate is identical.
- If the means file is missing, the summary says they are not published and the cards do not show them.
- In personal mode, a zone that cannot be read ends up among the errors; the others stay.
- With `python -m pipeline.zonal`, if even one zone fails the reference file is not written.

## What we ask

Of Terna: publish generation by source and by zone under an open licence. Of ENTSO-E: add generation by source to the freely reusable data. Then anyone could redo the calculation hour by hour.

## Limits

- It is the intensity of what the zone **produces**, not of what it consumes: exchanges between zones and imports do not count.
- The factor for waste is cautious and overestimates.
- Terna's legal notes allow reproduction only for personal, non-commercial use. The site is non-commercial but public: the maintainer publishes only aggregates, and will remove them if Terna asks.
- Personal data may be visible to anyone who reaches your computer over the network: do not use the mode on an open server.

# The data sources

dc-monitor uses only data that can be cited, and states licence and reading date for each. Here you find what each one is for. Each page explains where to get it, whether you need to register and what happens if it is missing.

## To make the estimate

- **[OpenStreetMap](openstreetmap.md):** where the data centres are and how big they are. No key. Without it, the calculation does not start.
- **[Ember](ember.md):** how much CO₂ the power grid produces for each kWh. No key.
- **[ISPRA](ispra.md):** how that value changes between Italian regions. No key: the file is already in the project.
- **[National power](potenza-nazionale.md):** the total power of Italian data centres, which sets the sum of the estimates. No key: the value is already in the project.
- **[Declared power](potenze-dichiarate.md):** what operators have said about their sites. No key: file already in the project.
- **[Boundaries and zones](confini.md):** in which region and bidding zone each site falls. No key: files already in the project.

## To check it

- **[Copernicus](copernicus.md):** the observations of the Sentinel-2 and Sentinel-5P satellites. It needs a **free key**. Without it the estimate is still made, but no site is checked.
- **[Known sites](siti-noti.md):** lists used to measure what is missing in OpenStreetMap and to tune the thresholds of the check. No key.

## To give context

- **[ENTSO-E](entsoe.md):** the mean intensity of each bidding zone. It does not enter the estimate. The published means are already in the project; computing them again needs a **free key**.
- **[Declared consumption and searches made](dati-citati.md):** the consumption operators have already published, and where we looked for the rest. No key: files already in the project.
- **[ARPA Lombardia](arpa-lombardia.md):** the air measured at ground level by the nearest station. No key.
- **[Map background](sfondo-mappa.md):** roads, coasts and names under the circles. No key.

## How they combine

    power of a site = floor area × power density × calibration
                      (OpenStreetMap)  (assumption)  (national power)

    CO₂ of a site   = power × hours × load × PUE × grid intensity
                                      (assumptions)  (Ember × ISPRA for the region)

The assumptions are declared choices, not measurements: power density {{s:assumptions.density_kw_m2.low}}, {{s:assumptions.density_kw_m2.central}} and {{s:assumptions.density_kw_m2.high}} kW per m² (low, central, high), load factor {{s:assumptions.load_factor.low}}, {{s:assumptions.load_factor.central}} and {{s:assumptions.load_factor.high}}, PUE {{s:assumptions.pue.low}}, {{s:assumptions.pue.central}} and {{s:assumptions.pue.high}}. PUE is the ratio between all the energy of the site and that of the computers alone: it says how much cooling and equipment weigh.

## Dates and licences

The data published today were computed on {{s:generated_at|data}}, with OpenStreetMap as of {{s:osm_timestamp|data}} and Copernicus observations up to {{s:verification.last_month|mese}}. The attribution each source requires is in the [data licence](../licenza-dati.md).

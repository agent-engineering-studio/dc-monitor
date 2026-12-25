# Ember: grid intensity

Ember is a think tank that collects electricity data for the whole world. The figure we use says how many grams of CO₂ (carbon dioxide) are emitted on average for each kilowatt-hour produced in a country. This is the carbon intensity of the grid.

## In brief

- **Published by**: Ember (Yearly Electricity Data). The project reads it from the Our World in Data energy dataset on GitHub.
- **Address**: https://github.com/owid/energy-data
- **Registration**: not needed.
- **Key**: none.
- **Cost**: no payment, it is a public file.
- **Licence**: CC BY 4.0, crediting Ember and Our World in Data.
- **How often it changes**: it is a yearly figure. The worker downloads the file again once a year, from 1 October.
- **Read on**: the date of the downloaded file, written among the sources at every run and shown in the map footer.

## What it is for here

A data centre pollutes mainly through the electricity it uses. The project estimates the yearly energy of each site and multiplies it by the grid intensity. The result is an estimate of emissions, not a measurement.

For Italy the national value used in the published snapshot is {{s:carbon_intensity_g_kwh|2}} g of CO₂ per kWh. It is the figure for the most recent year in the file. The [ISPRA factors](ispra.md) then correct it region by region. The rest of the calculation is in [how it works](../come-funziona.md), and the power comes from [OpenStreetMap](openstreetmap.md) and from the [national total](potenza-nazionale.md).

## How to get it

1. No registration and no key are needed.
2. Run the pipeline:

        python -m pipeline.run --country IT --national-mw {{s:national_it_mw_reference|cmd}}

3. If the file is not there yet, the pipeline downloads it from https://raw.githubusercontent.com/owid/energy-data/master/owid-energy-data.csv
4. The file stays in `cache/owid-energy-data.csv`, in the results folder. The value used goes into `summary_IT.json`, in the fields `carbon_intensity_g_kwh` and `carbon_intensity_year`.

To update it by hand in an installation with the worker:

    make job KIND=ember

## How the project uses it

The module is [pipeline/carbon.py](https://github.com/agent-engineering-studio/dc-monitor/blob/main/pipeline/carbon.py).

- The two-letter country code becomes the three-letter one (for Italy, `ITA`).
- The columns read are `iso_code`, `year` and `carbon_intensity_elec`.
- Among the rows of the country that have a value, the most recent year is taken.
- There is a single value for the whole year. It is a «location-based» calculation, based on the local grid: it does not look at the renewable energy contracts of an individual operator.
- The yearly update writes the new file next to the old one. It replaces it only if it has the expected columns and at least one value.

## If it is missing

- If the file is not cached and the download fails, the run for the country stops with an error. There is no fallback value.
- If the file exists but has no values for that country, the pipeline does not invent one: it stops. In a multi-country run that country is reported as skipped.
- If the file is already cached, the pipeline does not download it again. It stays until the yearly job updates it, or until you delete it.
- If the yearly update fails, the previous file stays.

## Limits

- It is a national yearly average. It does not distinguish hours of the day or seasons.
- It does not say which electricity actually reaches a site.
- Countries with very different grids (United States, Canada, Australia, Brazil, China, India, Russia) are skipped in multi-country runs: a national average would be misleading.
- For the Italian bidding zones see [ENTSO-E](entsoe.md): it is extra information, the estimate does not use it.

# Open data register

The register gathers, region by region, the open data on data centers that we have built. A public administration can download them, put them in its own portal and add the missing ones.

For now it holds **Lombardy**. The other regions will follow.

## What is already there

- [sites.csv](https://agentengineering.it/dc-monitor/mappa/opendata/IT/IT-25/sites.csv) and [sites.geojson](https://agentengineering.it/dc-monitor/mappa/opendata/IT/IT-25/sites.geojson): the sites with everything we know. Power, energy and emissions are estimates with their range, unless a column says the figure is declared.
- [sources.csv](https://agentengineering.it/dc-monitor/mappa/opendata/IT/IT-25/sources.csv): the source of each cited value.
- [missing.csv](https://agentengineering.it/dc-monitor/mappa/opendata/IT/IT-25/missing.csv): what is missing for each site, where we looked and whom to ask.
- [fields.csv](https://agentengineering.it/dc-monitor/mappa/opendata/IT/IT-25/fields.csv): the meaning of each column, in Italian and in English.

The values in words, such as the reliability, are in Italian.

## What can be completed

[template.csv](https://agentengineering.it/dc-monitor/mappa/opendata/IT/IT-25/template.csv) has one row per site. The first five columns are already written and serve to recognise it. The others are empty: operator, address, year, installed power, energy use, PUE, water, generators, floor area, opening date and source. They are the items of the sheet in the [Word template](https://agentengineering.it/dc-monitor/mappa/templates/data-request.docx).

Three rules:

- empty means "not known", never zero;
- numbers without a thousands separator, with a point for decimals; dates as YYYY-MM-DD;
- one row per data center and per year, with the same `site_id` across years.

What we know from other sources is not already written in the file, because the body would republish it as its own data: it is in `sites.csv`, with the source in `sources.csv`.

## How to open the files

The CSV files are in UTF-8, with commas between columns and a point for decimals. With a double click, Excel set to Italian may misread them.

- **LibreOffice:** when opening choose UTF-8, comma as separator, English as language, and text as the type of `municipality_code`, which otherwise loses its leading zero. Keep the format when saving.
- **Excel:** use Data > From Text/CSV with UTF-8 as origin and comma as delimiter. Import `municipality_code` as text and the numbers with an English locale. After saving check the file: it may hold semicolons between columns and commas in decimals.

## How to publish it on a CKAN portal

1. Create a dataset and upload the completed file as a CSV resource.
2. Set an open licence such as CC BY 4.0, yearly frequency, environment and energy as themes, and your body as the holder.
3. Every year add the new rows at the same address, without removing the old ones.
4. [Tell us the address](https://github.com/agent-engineering-studio/dc-monitor/issues). A figure enters the estimate only with its source and after a person has checked it.

For the files that are already there, [catalog.ttl](https://agentengineering.it/dc-monitor/mappa/opendata/IT/IT-25/catalog.ttl) is the description in the Italian profile for public catalogues, [DCAT-AP_IT](https://docs.italia.it/italia/daf/linee-guida-cataloghi-dati-dcat-ap-it/it/stabile/index.html). It has every mandatory property of the profile; it has not been tried on a real portal yet.

## Licences

**Our files** derive from OpenStreetMap and are under ODbL 1.0: whoever changes and republishes them uses the same licence and cites the [sources](../licenza-dati.md).

**The data a body adds** are its own, and the body chooses the licence. For new open data of Italian public administrations, requirement 20 of the [AgID guidelines](https://www.agid.gov.it/sites/default/files/repository_files/lg-open-data_v.1.0_1.pdf) asks for CC BY in its latest version, today 4.0.

In the file to complete only the first five columns come from OpenStreetMap, and they must be credited. According to the [OpenStreetMap Foundation](https://osmfoundation.org/wiki/Licence/Community_Guidelines/Substantial_-_Guideline) a one-off extract of fewer than 100 features is not substantial; repeated extracts, however, add up. This is community guidance, not legal advice: when in doubt the body can replace name and municipality with its own.

## Where the files are

The addresses above do not change. The same files, with every past version, are [in the repository](https://github.com/agent-engineering-studio/dc-monitor/tree/main/pages/data/opendata). They update by themselves when new data are published, with the same checks as the map: `pipeline/opendata.py` composes them.

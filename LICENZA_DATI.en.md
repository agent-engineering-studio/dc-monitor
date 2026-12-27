# Data licence

[Italiano](LICENZA_DATI.md) · **English**

The code of dc-monitor is released under the MIT licence (file `LICENSE`). The data the project produces have a different licence, because they derive from sources with licences of their own.

The Italian version of this document is the reference one. This translation is provided for convenience.

## Data produced

The site files (`sites_XX.geojson`, the CSV and the downloadable package) are a database derived from OpenStreetMap. The Open Database License requires a derived database that is made public to be released under the same licence: these files are therefore published under **ODbL 1.0** (https://opendatacommons.org/licenses/odbl/1-0/). They may be used, modified and redistributed, including for commercial purposes, as long as the source is credited and the licence is kept.

The averages by bidding zone are an exception (`ci_zone` in the sites, `carbon_intensity_zones` in the summary): they derive from ENTSO-E and Terna data, are not under ODbL and are not in the ZIP package.

The national summary (`summary_XX.json`) is published under the same licence, for simplicity and because it contains counts derived from OpenStreetMap.

The maps and images produced by the site are Produced Works under the ODbL: they require the attribution "© OpenStreetMap contributors", always visible on the map.

## Sources and required attributions

- OpenStreetMap, ODbL 1.0: "© OpenStreetMap contributors", with a link to https://www.openstreetmap.org/copyright.
- Ember, Yearly Electricity Data, read from the Our World in Data energy dataset, CC BY 4.0: credit to Ember and to Our World in Data.
- Data Center Observatory of the Politecnico di Milano: a single value, the national IT power total, cited with its source.
- Reference list for OSM coverage: Wikidata, CC0 1.0. PeeringDB is not used: its terms forbid republishing its data without permission.
- Region boundaries for the aggregates of the analysis: Natural Earth, Admin 1 1:10m, version 5.1.2, public domain; optional attribution "Made with Natural Earth".
- ARPA Lombardia, air quality stations and hourly measurements (NO2), from the Open Data Regione Lombardia portal: CC0 1.0.
- Declared powers, consumption, operators and opening dates: single figures cited with their source, given site by site.
- Copernicus Sentinel-2 and Sentinel-5P, only when the satellite check is run: "Contains modified Copernicus Sentinel data [years]".
- Copernicus Land Monitoring Service, Land Cover 2020 and Building Height 2021 (Urban Atlas), only when the satellite check is run: full, open and free access, with attribution. "European Union's Copernicus Land Monitoring Service information [year], European Environment Agency (EEA); processed by dc-monitor".
- Map background: Protomaps vector tiles derived from OpenStreetMap (ODbL 1.0), extracted from the build of 12 December 2026; attribution "Protomaps © OpenStreetMap contributors".
- MapLibre GL JS, pmtiles and @protomaps/basemaps: three-clause BSD. Noto Sans fonts: SIL Open Font License. Background icons: derived from tangrams/icons, MIT. Licences and versions in `web/vendor/*/LICENSE*` and `web/vendor/*/VERSIONE`.

Every run of the pipeline writes the sources actually used, with licence and read date, into the summary and into the sites file. The downloadable package contains a file `LICENZA.txt` with the same information.

## Disclaimer

These assessments were written for the project and are not legal advice: before a widely distributed publication they should be checked by someone with expertise in the field.

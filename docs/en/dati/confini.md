# Regional boundaries and bidding zones

To know which region a data centre is in, you need boundaries. To know which electricity market zone that region is in, you need a second list. They are two small datasets, already inside the project.

## In brief

- **Published by**: Natural Earth for the boundaries. GME (the Italian energy market operator) for the zones, with ENTSO-E zone codes.
- **Address**: https://www.naturalearthdata.com/ and https://gme.mercatoelettrico.org/portals/0/Documents/it-IT/20231018_ME_Zone.pdf
- **Registration**: not needed.
- **Key**: none.
- **Cost**: no payment.
- **Licence**: Natural Earth is public domain («Made with Natural Earth», attribution optional). We have found no stated licence for the GME document.
- **How often it changes**: rarely. The project uses Natural Earth version 5.1.2 and the GME document of 18 October 2023.
- **Read on**: boundaries on 16 December 2026, zones on 23 December 2026.

## What it is for here

- **Boundaries**: they give each site a region. From this come the regional factor of [ISPRA](ispra.md) and the sum of estimates by region. They also define the box of the [Copernicus](copernicus.md) NO₂ images.
- **Zones**: they link each region to one of the seven Italian zones, to show the [ENTSO-E](entsoe.md) zone mean.

The position of the sites comes from [OpenStreetMap](openstreetmap.md). The calculation is explained in [how it works](../come-funziona.md).

## How to get it

1. The two files are already in the repository: [pipeline/boundaries/regions_IT.geojson](https://github.com/agent-engineering-studio/dc-monitor/blob/main/pipeline/boundaries/regions_IT.geojson) and [data_reference/zones_IT.csv](https://github.com/agent-engineering-studio/dc-monitor/blob/main/data_reference/zones_IT.csv). Nothing has to be done to use them.
2. To rebuild the boundaries, download the «Admin 1» file at 1:10 million scale from https://raw.githubusercontent.com/nvkelso/natural-earth-vector/v5.1.2/geojson/ne_10m_admin_1_states_provinces.geojson
3. Extract the country:

        python -m pipeline.boundaries.genera ne_10m_admin_1_states_provinces.geojson IT

4. Zones are updated by hand: open the GME document and the list of codes at https://transparencyplatform.zendesk.com/hc/en-us/articles/15885757676308, then edit the CSV.

## How the project uses it

The modules are [boundaries/genera.py](https://github.com/agent-engineering-studio/dc-monitor/blob/main/pipeline/boundaries/genera.py), [analysis.py](https://github.com/agent-engineering-studio/dc-monitor/blob/main/pipeline/analysis.py) and [zonal.py](https://github.com/agent-engineering-studio/dc-monitor/blob/main/pipeline/zonal.py).

- For France the file `regions_FR.geojson` holds 101 départements, grouped into 18 regions. The command corrects the codes that in Natural Earth are not the ISO ones, such as those of Corsica and the overseas territories.
- For Italy the file holds 110 Natural Earth provinces, grouped into 20 regions with the international code (for example `IT-25`). The region name comes from the `pycountry` library.
- Coordinates are rounded to 4 decimals, about 10 metres.
- A site is in a region if its centre point falls inside the outline.
- The zone file has four fields: `region_code`, `region`, `zone` and `eic`, the zone code.
- The zones are: NORD, CNOR, CSUD, SUD, CALA, SICI and SARD. Tuscany and Marche are in CNOR; Lazio, Abruzzo, Campania and Umbria in CSUD; Molise, Apulia and Basilicata in SUD; the northern regions in NORD.
- The GME document does not list the regions of CALA, SICI and SARD: the match with Calabria, Sicily and Sardinia is inferred from the name.

## If it is missing

- Without the boundary file of a country there is no regional intensity: all sites use the national average, and there are no zone means. In the aggregates the sites are not attributed to any region. The NO₂ box is derived from the sites.
- A site on the coast or on a border may fall outside every region: it keeps the national average.
- If `zones_IT.csv` is missing while the zone means file exists, the run for Italy stops with an error.
- Today the repository holds the boundaries of Italy and France.

## Limits

- At 1:10 million scale, coast and borders are approximate by a few hundred metres.
- A site near a border may end up in the neighbouring region.
- Market zones can be redefined: the file reflects the 2023 document.

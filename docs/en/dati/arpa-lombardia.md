# ARPA Lombardia: air at ground level

ARPA Lombardia is the environmental protection agency of the Italian region of Lombardy. Its stations measure every hour the air people breathe. For each site the project looks for the nearest station that measures NO₂ (nitrogen dioxide).

## In brief

- **Published by**: ARPA Lombardia, on the Open Data Regione Lombardia portal.
- **Address**: [stations](https://www.dati.lombardia.it/d/ib47-atvt) and [hourly measurements since 2018](https://www.dati.lombardia.it/d/g2hp-ar79).
- **Registration**: not needed.
- **Key**: none.
- **Cost**: no payment.
- **Licence**: CC0 1.0.
- **How often it changes**: measurements arrive every day; here the mean of a whole year is used.
- **Read on**: at every calculation; the date is in the summary.

## What it is for here

It tells what the air of the area is like. **It does not tell how much the data centre emits**: that measurement includes traffic, heating and industry. In Ferrera Erbognone, for example, the station is 1.9 km from the site, near a refinery and a power plant: in 2025 the mean is 14.4 µg/m³.

## How to get it

Run the pipeline with network access: it reads stations and means on its own, in two requests. With an OpenStreetMap file already saved it does not use the network and the field is missing.

## How the project uses it

The module is [pipeline/air_stations.py](https://github.com/agent-engineering-studio/dc-monitor/blob/main/pipeline/air_stations.py).

- It takes only the active stations that measure NO₂.
- It attaches the nearest one to each site, if it is within {{c:AIR_STATIONS.max_km|0}} km.
- It computes the mean only from the hours ARPA marks as valid, and publishes it only if they are at least {{c:AIR_STATIONS.min_valid|%}} of the year.

The result is in the site's `air_station` field.

## If it is missing

The calculation goes on and the estimate does not change. In the summary `air_stations.performed` is `false`.

## Limits

- For now only the Lombardy network is read: the other regions publish in different ways.
- A station a few kilometres away may stand next to a busy road, and the site may not.

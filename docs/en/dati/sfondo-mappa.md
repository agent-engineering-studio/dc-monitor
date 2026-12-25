# Map background

Under the data centre circles there is a grey map with roads, towns and borders. It says nothing about emissions: it helps you find your way. It comes from Protomaps, which turns OpenStreetMap data into a single file.

## In brief

- **Published by**: Protomaps, with [OpenStreetMap](openstreetmap.md) data.
- **Address**: https://protomaps.com; the daily versions are at https://maps.protomaps.com/builds/
- **Registration**: not needed.
- **Key**: none.
- **Cost**: the project command downloads the file with no payment and no account.
- **Licence**: ODbL 1.0 for the data, with the attribution «Protomaps © OpenStreetMap contributors». Style under the three-clause BSD licence, Noto Sans fonts under the SIL Open Font License, icons MIT.
- **How often it changes**: the version is fixed in the project. It changes only if someone updates it.
- **Read on**: version of 12 December 2026.

## What it is for here

It is the background, and enters no calculation. The PMTiles format packs the map tiles (the squares the browser draws) into one file. The page reads only the pieces it needs. Everything comes from the same origin as the site: the browser contacts no other domain.

On top of the background are the sites and, on request, the [Copernicus](copernicus.md) NO₂ images. How to read the map is explained in [how it works](../come-funziona.md).

## How to get it

1. You need Docker, a program that runs applications in containers.
2. Download the background, giving the date of a recent version, for example yesterday's. Protomaps keeps only the versions of the last few days: the project's default, of 12 December 2026, can no longer be downloaded.

        make tiles PROTOMAPS_BUILD=YYYYMMDD

3. The command extracts Italy up to detail level 12, about 585 MB, into `tiles/basemap.pmtiles` in the data folder. The file does not go into the repository.
4. Area, detail and version are changed with `BBOX`, `MAXZOOM` and `PROTOMAPS_BUILD`:

        make tiles PROTOMAPS_BUILD=YYYYMMDD MAXZOOM=13

## How the project uses it

It is read by [api/main.py](https://github.com/agent-engineering-studio/dc-monitor/blob/main/api/main.py), [web/app.js](https://github.com/agent-engineering-studio/dc-monitor/blob/main/web/app.js) and [scripts/build_pages.py](https://github.com/agent-engineering-studio/dc-monitor/blob/main/scripts/build_pages.py).

The variable `DC_MONITOR_BASEMAP` chooses the background:

- `auto`, the default: use the file if present, otherwise the public OpenStreetMap tiles;
- `pmtiles`: use the file;
- `osm`: use the public tiles of tile.openstreetmap.org, suited to development only.

The public site on GitHub Pages uses a lighter extract, up to level 10, about 116 MB. It is attached to the repository release `basemap-20261212-z10`, from which the publishing workflow downloads it. Beyond that level the map enlarges the same drawings, with less detail. With the system dark theme the background turns dark too. The language of the labels follows that of the page.

## If it is missing

- In the application in `auto` mode, without the file the background comes from tile.openstreetmap.org. The server allows that address only in this mode.
- In `pmtiles` mode without the file, or in the static map built without `--tiles`, the sites remain without a background.
- If the publishing workflow cannot download the file, the build stops.
- The estimate and the data do not change in any case.

## Limits

- It is a snapshot at one date: a new road does not appear until the version is changed.
- The full-detail file is too large for GitHub Pages.
- At zoom 13 the file is 1.2 GB, at zoom 14 2.3 GB.
- The included fonts cover only the Latin alphabet. Other names use the system font.
- The public OpenStreetMap servers give no guarantees and may block heavy users.

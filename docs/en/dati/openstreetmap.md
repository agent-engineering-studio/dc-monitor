# OpenStreetMap

OpenStreetMap is a map of the world written by volunteers and free to use. Here it tells us where data centres are and how large they are. Everything starts from it, and it is incomplete: a data centre that nobody has drawn does not appear.

## In brief

- **Published by**: the OpenStreetMap contributors. The project reads the data through Overpass, a service that answers queries about the map.
- **Address**: https://www.openstreetmap.org/copyright (licence) and https://overpass-api.de/api/interpreter (first server queried).
- **Registration**: not needed to read. You need an account to correct the map.
- **Key**: none.
- **Cost**: no payment. Public Overpass servers are meant for light use.
- **Licence**: ODbL 1.0, with the attribution «© OpenStreetMap contributors».
- **How often it changes**: the map is edited all the time. The worker and the scheduled run read it again once a month.
- **Read on**: {{s:osm_timestamp|data}} (date of the OpenStreetMap data in the published snapshot).

## What it is for here

From the shape of each site the project derives an estimated IT power, meaning the power of the computers. It then shares out the [national total](potenza-nazionale.md) across the sites and multiplies by the grid intensity ([Ember](ember.md), corrected with [ISPRA](ispra.md)). The result is an estimate of emissions, not a measurement. The outline of a site also feeds the [Copernicus](copernicus.md) check. The whole chain is described in [how it works](../come-funziona.md).

In the published snapshot Italy has {{s:sites|0}} sites: {{s:sites_by_kind.building|0}} buildings, {{s:sites_by_kind.campus|0}} campuses and {{s:sites_by_kind.point|0}} points.

## How to get it

1. Install the project, as the [guide](../guida.md) explains. No key is needed.
2. Run the reading and the estimate:

        python -m pipeline.run --country IT --national-mw {{s:national_it_mw_reference|cmd}}

3. The pipeline queries Overpass and writes `sites_IT.geojson`, `summary_IT.json` and `analysis_IT.json` in the data folder.

Alternatively, start from a country extract:

1. Download the file from Geofabrik, for example https://download.geofabrik.de/europe/italy-latest.osm.pbf.
2. Filter the data centres with the osmium program:

        osmium tags-filter italy-latest.osm.pbf nwr/telecom=data_center,data_centre nwr/building=data_center,data_centre nwr/industrial=data_center,data_centre -o dc_IT.osm.pbf
        osmium export dc_IT.osm.pbf --geometry-types=point,polygon -a type,id -o dc_IT.geojson

3. Pass the file to the pipeline, with the date of the extract in `--osm-date`:

        python -m pipeline.run --country IT --national-mw {{s:national_it_mw_reference|cmd}} --osm-geojson dc_IT.geojson --osm-date YYYY-MM-DD

## How the project uses it

The module is [pipeline/osm.py](https://github.com/agent-engineering-studio/dc-monitor/blob/main/pipeline/osm.py).

- **Tags read**: `telecom`, `building` and `industrial` equal to `data_center` or `data_centre`. For a site it also reads `name`, `operator` (or `owner`) and `building:levels`, the number of floors.
- **Geometries**: a node is a point. A polygon with the `building` tag is a building, without it is a campus. The area comes from the outline, holes are subtracted. An open line is discarded.
- **Double counting**: a point inside a polygon is removed. A campus with mapped data centre buildings gives way to the buildings. A building inside another one is removed. In the published snapshot the points removed number {{s:dropped_duplicates.point_in_polygon|0}}.
- **Generators and plants**: the same query reads `power=generator` and `power=plant` within {{c:ONSITE_MAX_DISTANCE_M|0}} m of data centres. A plant with at least {{c:GRID_PLANT_MIN_MW|0}} MW declared is noted as a grid power station next door, not as on-site generation.
- **Age of the data**: a reply with data older than {{c:OVERPASS_MAX_AGE_DAYS|0}} days is rejected and another server is used. If the date is missing, it is accepted with a warning.
- **Refused requests**: Overpass can reply successfully even when it fails. The module checks the content, retries and uses two backup servers.

## What gets written

The worker can add the `operator` tag where it is missing and the project holds exactly one cited operator with a certain link. It overwrites no tag, touches no geometry and never writes the same object twice. It is **off** until there is a token and the community discussion the [automated edits code of conduct](https://wiki.openstreetmap.org/wiki/Automated_Edits_code_of_conduct) asks for first.

To switch it on, in the `.env` file: `DC_MONITOR_OSM_CLIENT_ID` and `DC_MONITOR_OSM_CLIENT_SECRET` of the OAuth 2 application registered on openstreetmap.org, then `make run` or `make mac-start`. If the token is missing, the command shows an address to open with the bot's account, asks for the code and writes `DC_MONITOR_OSM_TOKEN` to the `.env` file; later starts ask nothing. `make osm-login` repeats the authorisation. `DC_MONITOR_OSM_DISCUSSION` comes last. `python -m pipeline.osm_bot --country IT` lists what would change.

## If it is missing

If no Overpass server replies with valid data, the run stops with an error and writes no new sites. What was there before stays. If Overpass replies but finds no data centres, a warning appears and the country map is empty. A missing OSM identifier in an extract leaves the site without a link to the map.

## Limits

- Coverage is uneven. With calibration, the power of the missing sites ends up on the ones present. The page on [known sites](siti-noti.md) explains how we try to find out.
- A site mapped as a point has no size: it gets an assumed power.
- Generators in OpenStreetMap are few. Their absence does not prove there are none.
- The osmium extract filtered as above contains no generators or plants.
- The Geofabrik route has been tried only on a synthetic file, not on a real extract.

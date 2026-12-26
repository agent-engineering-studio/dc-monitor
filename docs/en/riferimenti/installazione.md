# Installation and operation

How to run the project on your computer or on a server. For a guided path see the [guide](../guida.md).

## How to run it

The simplest way is with containers. Docker is required; the full procedure for a server is in [Deployment](#deployment).

    cp .env.example .env    # choose at least DC_MONITOR_DB_PASSWORD
    make run        # application, PostGIS, HTTPS proxy, worker and MCP server; the site answers on https://localhost and on http://127.0.0.1:8000
    make test       # tests in a container without network, without .env or database
    make pipeline COUNTRY=IT NATIONAL_MW=609     # regenerates the data of a country
    make down       # stops everything; data stay in the volumes

On first start there are no data: the API runs the pipeline for Italy by itself, reading OpenStreetMap from Overpass, and the page shows a waiting message until the data are ready. It takes about a minute. The country loaded at start is chosen with the variable `DC_MONITOR_COUNTRY`; with `DC_MONITOR_AUTOLOAD` set and empty nothing is loaded; the national total used for calibration is in `data_reference/national_it_mw.csv`. Loading starts only at start-up and only if the data are missing: no request to the page can restart it.

Without containers:

    python -m venv .venv && source .venv/bin/activate
    pip install -r requirements-dev.txt     # requirements.txt for running only

    # estimate for Italy; without --national-mw it is not calibrated on the national total
    python -m pipeline.run --country IT --national-mw 609

    # map on http://127.0.0.1:8000
    uvicorn api.main:app

    # with the satellite check (Sentinel-2 on all polygons, Sentinel-5P on the 25 largest sites);
    # without credentials or a results package --verify stops with an error
    export CDSE_CLIENT_ID=...  CDSE_CLIENT_SECRET=...
    python -m pipeline.run --country IT --national-mw 609 --verify --verify-from 2018-07-01 --verify-to 2026-12-01

    # tests
    python -m pytest -q

The run writes `data/sites_IT.geojson`, `data/summary_IT.json` and `data/analysis_IT.json`. The API exposes `/api/countries`, `/api/countries/{country}/sites`, `/api/countries/{country}/summary` and `/api/countries/{country}/analysis`.

### Keys to put in `.env`

All keys go in the `.env` file, created from `.env.example` with `cp .env.example .env`. That file must never go into the repository: `.gitignore` excludes it, and a GitHub check looks for secrets at every push. No key is required to see the map: each one switches on an extra feature.

**Copernicus, for the satellite check and the NO2 layer:** `CDSE_CLIENT_ID` and `CDSE_CLIENT_SECRET`.

1. Register for free on https://dataspace.copernicus.eu ("Login", then "Register"), or directly on https://identity.dataspace.copernicus.eu/auth/realms/CDSE/account/.
2. Open the dashboard https://shapps.dataspace.copernicus.eu/dashboard/, "User Settings" tab, "OAuth clients" section, "Create" button. Give the client a name and choose its expiry.
3. Copy the "Client ID" into `CDSE_CLIENT_ID` and the "Client secret" into `CDSE_CLIENT_SECRET` right away: the secret is shown only once.
4. Official guide: https://documentation.dataspace.copernicus.eu/APIs/SentinelHub/Overview/Authentication.html. The free quota is 10,000 processing units a month.

**ENTSO-E, for personal mode (intensity by zone and by hour):** `ENTSOE_API_TOKEN` and `DC_MONITOR_PERSONAL_DATA=1`.

1. Register on https://transparency.entsoe.eu ("Login", then "Register") and confirm your address from the message you receive.
2. Request API access: write to transparency@entsoe.eu with "RESTful API access" as subject and, in the body, the email address you registered with. **Without this step the token cannot be generated**: the button does not appear.
3. Wait for the confirmation; according to the help centre it arrives within three working days.
4. Log in again on https://transparency.entsoe.eu, open "My Account Settings" from the account menu and press "Generate a new token" in the Web API token section. Copy the token into `ENTSOE_API_TOKEN` and set `DC_MONITOR_PERSONAL_DATA=1`.
5. Official guide: https://transparencyplatform.zendesk.com/hc/en-us/articles/12845911031188-How-to-get-security-token. Values computed from these data are for personal use: they must not be published (see [Personal mode](calcolo.md#personal-mode-intensity-by-zone-and-by-hour-issue-73)).

**Language models:** no key. The project calls no model: you use your own assistant through the MCP server. If you have `ANTHROPIC_API_KEY` in `.env`, you can remove it.

**Database and server:**

- `DC_MONITOR_DB_PASSWORD`: a long random password for PostGIS, for example the output of `openssl rand -hex 32`: digits and letters only, because a character such as `/` breaks the connection address. No registration needed.
- `DC_MONITOR_DOMAIN`: the server's public name; `localhost` on your own computer.
- `WEB_PORT`, `WEB_BIND`, `HTTP_PORT`, `HTTPS_PORT`: the ports. The values in `.env.example` are fine on your own computer.
- `MCP_PORT`: the port of the local MCP server, 8765 if unset, always on 127.0.0.1.

**Optional:**

- `DC_MONITOR_VERIFICATION_URL`: address of a results package of the check, for those without Copernicus credentials (see [Monthly update of the check](verifica.md#monthly-update-of-the-check-and-results-package)).
- `DC_MONITOR_PUBLIC_INSTANCE=1`: to be set only on a public instance; it stops the API from serving personal-mode data.
- `DC_MONITOR_PERSONAL_DATA=1` and `ENTSOE_API_TOKEN` also reach the containers. The proxy answers on ports 80 and 443 of every interface: anyone who can reach the computer over the network also sees the personal data as long as the file in `personal/` exists, even with the mode off. To close them, set `DC_MONITOR_PUBLIC_INSTANCE=1` or delete the file.
- `DATA_ROOT`: root for large data, for example on an external disk (see [Deployment](#deployment)).
- `DC_MONITOR_COUNTRY`, `DC_MONITOR_BBOX`, `DC_MONITOR_ZONE_NAME`: area shown by the installation (see [One area instead of the whole country](#one-area-instead-of-the-whole-country)).
- `DC_MONITOR_AUTOLOAD`, `SCHEDULE_COUNTRIES`, `DC_MONITOR_BASEMAP`, `DC_MONITOR_API_DOCS`, `DC_MONITOR_RATE_LIMIT`: application behaviour, explained in the comments of `.env.example`.

After editing `.env`, `make run` restarts the containers with the new values. Without containers, the variables are loaded into the shell with `set -a; . ./.env; set +a`.

### One area instead of the whole country

An installation can show only part of the territory (issue #115). The area is set in `.env`; visitors of the map cannot change it.

    DC_MONITOR_COUNTRY=IT
    DC_MONITOR_BBOX=8.498,44.679,11.421,46.627
    DC_MONITOR_ZONE_NAME=Lombardia

- `DC_MONITOR_COUNTRY` is only for the calculation: it selects the national power total and the electricity grid. Another country must also be added to `SCHEDULE_COUNTRIES`.
- `DC_MONITOR_BBOX` decides what is shown: west, south, east, north in degrees, separated by commas. Empty, the whole country is shown.
- `DC_MONITOR_ZONE_NAME` is the name in the title, optional.

The calculation stays national, because the estimate shares out the country's IT power among all sites. The API filters results already calculated: changing the area only needs a restart. Map, list, total, analysis and download contain the sites in the box. Report, history of the total, sensitivity to the assumptions, results package of the check and world view concern national figures and are not available for an area. The MCP server, which works only locally, still sees the whole country.

A rectangle does not follow borders. On the data of 24 December 2026 the one for Lombardy contains 39 sites, 32 of them in Lombardy; the one for Piedmont 30, 7 of them in Piedmont. So the page says how many sites belong to each region and how much they weigh in the national estimate. If the box cuts a Region or a Municipality, the "Gaps" page, the letters that list sites and the Excel file say so: see ["Gaps" page](interfaccia.md#gaps-page).

Coordinates that are incomplete, swapped or far from the country stop the start with a message saying what to fix. A box without sites says "no site mapped in OpenStreetMap": it does not mean that there are no data centers.

### Input from an OSM extract with osmium

When Overpass refuses requests, or to work on many countries, start from the Geofabrik per-country extract and reduce it with osmium-tool to data centers only. The extract of Italy weighs a few GB: it does not go in the repository and the tests do not download it. The steps:

1. Download the extract, for example `https://download.geofabrik.de/europe/italy-latest.osm.pbf`.
2. Read the date of the extract with `osmium fileinfo -g header.option.osmosis_replication_timestamp italy-latest.osm.pbf`. If the header does not carry it, `osmium fileinfo italy-latest.osm.pbf` shows the options present.
3. Keep only the objects with the data center tags. The filter brings along the nodes and ways needed to rebuild the geometries:

        osmium tags-filter italy-latest.osm.pbf \
            nwr/telecom=data_center,data_centre \
            nwr/building=data_center,data_centre \
            nwr/industrial=data_center,data_centre \
            -o dc_IT.osm.pbf

4. Export points and areas to GeoJSON, with the original OSM type and id:

        osmium export dc_IT.osm.pbf --geometry-types=point,polygon -a type,id -o dc_IT.geojson

5. Run the pipeline on the file:

        python -m pipeline.run --country IT --national-mw 609 --osm-geojson dc_IT.geojson --osm-date 2026-12-15

The options of step 4 matter. Test of 16 December 2026 with osmium 1.19.1 on a synthetic extract with the same cases as the tests:

- without `--geometry-types=point,polygon` osmium writes every closed way twice, as a line and as an area; the pipeline ignores the lines, but the file doubles;
- all areas come out as `MultiPolygon`, from a way as well as from a relation, and the holes of multipolygons are kept;
- with `-a type,id` every element carries its original `@type` and `@id`, needed for the link to openstreetmap.org;
- with `--add-unique-id=type_id` instead the areas have ids `a<n>`, where n is twice the id of the way, plus one for relations: the pipeline converts them back;
- with neither option the elements have no OSM id, and the site appears without a link.

The reader applies the same rules as the Overpass reader, with the same code: area with the holes subtracted, kind of site (building, campus, point), centroid, floors, name, operator and removal of double counting. The filter of step 3 contains no generators or plants: to keep them `nwr/power=generator,plant` would have to be added, which over a whole country brings hundreds of thousands of solar panels, because osmium cannot restrict the filter to the surroundings of data centers as the Overpass query does. Without that filter the summary reports zero generators read. If the file contains them, the pipeline uses them as with Overpass.

Not yet tried on a real Geofabrik extract: the commands are checked on the synthetic file recorded in `tests/fixtures/` and on the online help of `osmium export`.

## Deployment

The package for a server is in `compose.yaml` (issue #13): application, PostGIS, Caddy proxy with automatic certificate and compression, a worker that runs the scheduled jobs, a local MCP server. All configuration comes from environment variables; `.env.example` lists the names without real values, and `.env` must never go into the repository or the images.

- The application image starts from `python:3.13-slim`, contains only the runtime dependencies (`requirements.txt`; the test ones are in `requirements-dev.txt` and in the `test` target), runs as user `app` and has a health check on `/api/health`.
- No container runs as administrator: the application, the worker and the MCP server as `app`, PostGIS as `postgres`, Caddy as an unprivileged user on 8080 and 8443, published on the host's 80 and 443.
- Every container has a fixed, unique name: `dc-monitor-web`, `dc-monitor-db`, `dc-monitor-proxy`, `dc-monitor-worker`, `dc-monitor-mcp`, plus `dc-monitor-test` and `dc-monitor-pipeline` for the tools. These are the names to use with `docker logs` or `docker exec`. Two copies of the project on the same machine must therefore be started one at a time. Runs with `docker compose run` (for example `make pipeline`) get a name of their own each time.
- The map and the API also answer directly, without proxy or HTTPS, on `http://127.0.0.1:8000`. The port is changed with `WEB_PORT`. It stays bound to 127.0.0.1 (`WEB_BIND`): the API trusts the `X-Forwarded-For` header for the rate limit, and a port open to the network would let anyone get around it. From outside, traffic goes through the proxy.
- The database has no published ports: only the services of Compose's internal network reach it. The official `postgis/postgis` image exists only for amd64; on ARM processors it runs under emulation, except on Macs with Colima (see below).
- `/api/health` reports the date of the latest run and the number of countries; it answers 503 if the database cannot be reached.
- Cache headers: libraries in `vendor/` for a week, tiles for a day, API data for five minutes, pages and scripts always revalidated. The proxy compresses responses with zstd or gzip, except tiles, and adds HSTS.
- The API's interactive documentation (`/api/docs`) is off; it turns on only with `DC_MONITOR_API_DOCS=1`, not to be used in production.
- Rate limit: 300 requests a minute per address on the APIs (`DC_MONITOR_RATE_LIMIT`, 0 for no limit), answering 429 with `Retry-After`. The limit lives in the memory of the API process: enough for a single process; with several replicas a limit in the proxy would be needed.

First start:

    git clone https://github.com/agent-engineering-studio/dc-monitor.git && cd dc-monitor
    cp .env.example .env     # a long random DC_MONITOR_DB_PASSWORD, DC_MONITOR_DOMAIN with the public name
    docker compose up -d     # or make run
    make smoke               # page and /api/health through the proxy, direct port and MCP server

With a public name pointing at the server, Caddy obtains the certificate from Let's Encrypt on first access; with `localhost` it uses a local certificate.

Update:

    git pull
    docker compose up -d --build --remove-orphans     # or make run

Coming from a version with the `scheduler` service, `--remove-orphans` (included in `make run`) is needed: without it the old container stays on. On the first start of the worker, the current month's jobs and the yearly ones already due start at once.

Schema migrations apply by themselves when the API starts.

Database backup and restore:

    make backup                                        # backup/dcmonitor-YYYYMMDD-HHMM.dump (pg_dump, custom format)
    make restore FILE=backup/dcmonitor-YYYYMMDD-HHMM.dump

The restore stops the application, the worker and the MCP server, replaces the content with `pg_restore --clean` and restarts them. The `backup/` folder is excluded from the repository: copies must be taken off the server. The files in `data/` (analysis, candidates, reports) are saved by copying the folder.

**Data on an external disk (issue #88).** `DATA_ROOT` names a root shared between projects; this project's data are in `$DATA_ROOT/dc-monitor`: OSM extracts (`osm/`), caches and the Copernicus register (`cache/`), the background (`tiles/`), NO2 images (`no2/`), results and database copies (`backup/`). Without `DATA_ROOT` everything stays in `data/`, and copies in `backup/`. PostGIS stays in the `dbdata` Docker volume, which with Colima is also on the external disk. For first use, with the disk connected, write the absolute path in `.env` (`~` is not expanded) and then:

    make data-init     # creates dc-monitor under DATA_ROOT, which must already exist
    make data-move     # copies ./data, including the Copernicus register; overwrites and deletes nothing
    make run

- If the disk is not connected, `make` says so and stops, and Docker refuses to start the application containers instead of creating an empty folder. The database does not depend on the disk, except with Colima.
- With PostGIS the containers read the Copernicus register from the database, not from `cache/cdse`. A register collected in files is loaded from the results package, otherwise the months are requested again: `docker compose run --rm --entrypoint python pipeline -m pipeline.verification_bundle import data/verification_IT.json --country IT`.
- With `DATA_ROOT` a restore reads from there: `make restore FILE="$DATA_ROOT/dc-monitor/backup/dcmonitor-YYYYMMDD-HHMM.dump"`, with the variable exported in the shell.
- Python commands run by hand do not read `.env`: `DATA_ROOT` must be exported. `DC_MONITOR_DATA`, if set, names the folder directly and takes precedence.
- On Linux the folder must be writable by user 1000; with Docker Desktop the path must be among the shared ones.

**Updating the site data with Claude (issue #92).** The skill `.claude/skills/dc-monitor/` guides Claude Code: it checks whether an update is due, turns the environment on, waits for the calculations, reads the differences, opens a data-only pull request and turns everything off. The steps are commands that also work by hand, without a model:

    make site-due        # are the published data from an earlier month? No Docker needed
    make site-status     # running jobs and date of the data; WAIT=540 to wait
    make site-prepare    # prepares the snapshot and shows the differences from origin/main
    make site-pr         # opens the pull request; DRY=1 to try without sending
    make site-weekly     # the weekly check, which uses Claude only if there is something to update

- The comparison is always with `origin/main`. The preparation is in `site_update/`, inside the data folder, and the commit is made in a temporary copy: the branch and files of whoever is working do not change.
- A pull request opens only from a successful, unmodified preparation, if `origin/main` is still the same, and touches only `pages/data/`. Merging belongs to a person.
- `ACCEPT=1` accepts differences above threshold, after a person has read them.
- The weekly check gives Claude a closed list of commands, without `ACCEPT=1`, merges or approvals. It works only from an unmodified `main`, which it first aligns with `git pull --ff-only`.

**Mac with Colima (issue #101).** With `DC_MONITOR_COLIMA=1` and `DATA_ROOT` in `.env`, every `make` command uses a Colima virtual machine of its own, turned on only when needed. The steps are in the [guide](https://agentengineering.it/dc-monitor/en/guida/).

    make mac-start     # turns the machine on, starts the application, checks it and recalculates if needed
    make mac-stop      # stops everything; to be done before ejecting the disk
    make mac-status    # machine, containers and space
    eval "$(make -s mac-env)"     # to use docker by hand in the same window

- The machine and the database are in `$DATA_ROOT/dc-monitor-colima`, outside the data folder, which the containers see. The disk must be APFS and the path of the machine cannot exceed 52 characters.
- The machine sees only the data folder and the repository's `pages/data`. Docker Desktop, the active Docker context and the other Colima profiles do not change.
- The calculation at startup is decided by `make refresh`: it compares the estimate code and the sources with the fingerprint of the last queued calculation, in `.calc_code.json` in the data folder. Choose another country with `COUNTRY=FR`.
- Chosen sizes: 4 processors, 6 GB of memory and a virtual disk of up to 60 GB, which takes only what it uses. Change them by exporting `DC_MONITOR_MAC_CPU`, `DC_MONITOR_MAC_MEMORY_GB` and `DC_MONITOR_MAC_DISK_GB` before `make mac-start`. The virtual disk can only grow.
- Here PostGIS is the image `imresamu/postgis:17-3.5`, native for arm64. It is not the official one, which stays in use elsewhere. A database moves from one to the other with `make backup` and `make restore`.

Logs: `make logs` for all services, `docker compose logs -f web` for the API, `docker compose logs -f worker` for the worker. State and outcome of the jobs are read with `make jobs`; the outcome of each monthly run is also in the `run_log` table and in `data/run_log.jsonl`.

Tried on 16 December 2026 on a clean copy of the repository, with only `.env`:

- `docker compose up` started the four services; on first start the API read OpenStreetMap from Overpass and the Ember dataset live and wrote Italy to the database: 72 sites, 1.37 Mt CO₂, range 0.73–2.19;
- page and API answered through the proxy over HTTPS, with zstd compression, HSTS and the application's Content-Security-Policy; `/api/docs` answered 404;
- all processes ran as unprivileged users (1000 and 999) and the database had no published ports;
- the update with `git pull` and `docker compose up -d --build` worked;
- after deleting all runs, `make restore` brought back 1 run and 72 sites, served again by the API;
- the images contain no `.env` and their history does not contain the password.

## More countries and world view

The pipeline runs over several countries in series (issue #9):

    python -m pipeline.run_all --countries IT,FR,DE,ES,NL
    python -m pipeline.run_all --countries IT,FR,DE --osm-dir extracts/     # reads extracts/dc_XX.geojson and dc_XX.date
    python -m pipeline.run_all --countries IT,FR --restart                   # starts again from scratch

- At world scale public Overpass cannot be used: the way is a per-country extract filtered with osmium (see [Input from an OSM extract with osmium](#input-from-an-osm-extract-with-osmium)). With live Overpass there is a 60-second pause between countries.
- The state is in `data/run_all_state.json`: a new run skips the countries already done and retries the failed ones. A country that fails is reported in the summary and does not stop the others.
- Countries with several grid zones (United States, Canada, Australia, Brazil, China, India, Russia) are skipped with a message, because a national average would be an invented value, until issue #14 brings intensity per zone. A country without carbon intensity in the Ember dataset is skipped too. The list and the pause are in `RUN_ALL` in `pipeline/config.py`.
- National totals for calibration are in `data_reference/national_it_mw.csv`, with the kind of value (installed, contracted, estimated from consumption), the year and the source. A value without an https source does not calibrate. Today only Italy is there (609 MW, Politecnico di Milano); the other countries use the estimate from OSM geometry alone, which can be too low or too high.

At the end the pipeline writes `data/summary_WORLD.json` and `data/sites_WORLD.geojson`, served at `/api/world/summary` and `/api/world/sites`. The world summary reports:

- the total of the processed countries, with the range as the sum of the countries' ranges;
- how many countries are calibrated and how many are not;
- the share of the world reference consumption covered, with its range;
- the ranking of the countries;
- the failed and skipped countries with the reason, and the notice that countries not listed have not been processed.

The world reference is the IEA estimate, Energy and AI (April 2025, CC BY 4.0), read on 16 December 2026: "Data centres accounted for around 1.5% of the world's electricity consumption in 2024, or 415 terawatt-hours (TWh)". The issue cites 485 TWh for 2025, but that value does not appear in the pages read: the 2024 figure is used and the summary states the difference in year.

If the world summary exists, the map starts from the "World (processed countries)" view. At low zoom MapLibre groups nearby circles; a click on a group zooms in, a click on a site opens its country and its card. The box shows the total, "More figures, sources and data" the share of the reference, and the "Countries" button the ranking: a row opens the country. Checked on 16 December 2026 in Chromium with 20,001 synthetic sites over six countries: world view ready in 2.8 seconds, 60 frames per second while panning and zooming. The sites of all countries come in a single file with reduced fields, about 7 MB for 20,000 sites; with many more sites, loading by visible area will be needed.

# Guide: install dc-monitor and connect Claude

[Italiano](../guida.md) · **English**

This guide is for people who do not know the project. It goes from installation to your first questions to Claude about the data.

dc-monitor maps the data centres found on OpenStreetMap and estimates their emissions. Emissions are **estimated**, not measured. Every figure has a range and a reliability label. The satellite can contradict an estimate or flag it as incomplete, never confirm its value.

## 1. What the installed version adds

The [public site](https://agentengineering.it/dc-monitor/mappa/?lang=en) is read-only and shows data already computed. The installed version adds:

- talking to Claude about the data, through a local MCP server (MCP is the protocol an assistant uses to call external tools);
- starting the calculations;
- power proposals read from a source, name matching and report comments, approved by hand;
- the history of every run;
- other countries;
- hourly grid intensity by zone, in personal mode;
- a more detailed map background, if you download it.

## 2. Installation

You need Docker with Compose, `git` and `make`.

### On a Mac

1. Install and start Docker, for example Docker Desktop.
2. Download the project:

        git clone https://github.com/agent-engineering-studio/dc-monitor.git && cd dc-monitor

3. Create the configuration file:

        cp .env.example .env

4. Generate a password:

        openssl rand -hex 32

5. Open `.env` and put it in `DC_MONITOR_DB_PASSWORD`. It is the only required value. This form contains only digits and letters, so it cannot break the database connection address. The `.env` file never goes into the repository.
6. Start:

        make run

The map answers on https://localhost and on http://127.0.0.1:8000. On Macs with an ARM processor the database runs under emulation.

### On a server

The steps are the same, plus these:

1. In `.env` set `DC_MONITOR_DOMAIN` to the public name of the server. The HTTPS certificate is requested automatically.
2. After `make run`, check that the site answers, using the name of your server:

        curl -f https://server-name/api/health

On Linux the data folder and `pages/data/` must be writable by user 1000.

### Data on an external disk (optional)

1. In `.env` set `DATA_ROOT` to the absolute path of a folder that already exists.
2. Prepare the folder and copy the data already collected:

        make data-init
        make data-move
        make run

The database stays in the Docker volume.

### Mac with Colima and an external disk (optional)

With [Colima](https://github.com/abiosoft/colima) dc-monitor runs in a virtual machine of its own, which lives entirely on the external disk, database included. You turn it on only when needed: to compute the data, prepare the static site or use Claude. Docker Desktop can stay off.

The disk must be in APFS format. About 5 GB of free space are needed.

1. Install Colima and the Docker commands:

        brew install colima docker docker-compose docker-buildx

2. In `.env` write the disk and enable Colima, for example:

        DATA_ROOT=/Volumes/DiskName
        DC_MONITOR_COLIMA=1

3. On first use prepare the folder and copy the data already collected:

        make data-init
        make data-move

4. Turn it on. The first time it downloads the images and takes a few minutes:

        make mac-start

5. When you are done, turn it off. Always do this before ejecting the disk:

        make mac-stop

The other `make` commands work as before and talk to this machine. To use `docker compose` by hand, for example to approve a report, first run in the same window:

    eval "$(make -s mac-env)"

`make mac-start` checks that everything responds. The monthly calculations start only while the machine is on: at startup the worker catches up with those due. Italy is also recalculated if the last calculation failed or if the estimate code or the sources have changed. The report then goes back to draft.

**Do you already have a database in Docker Desktop?** Colima starts with an empty database. To bring the history over, before step 2 make a copy with `make backup` and stop everything with `make down`. After step 4 restore it with `make restore FILE=backup/dcmonitor-YYYYMMDD-HHMM.dump`, with the date of your copy. If you already had `DATA_ROOT`, the copy is in `$DATA_ROOT/dc-monitor/backup/`: write the full path. The Docker Desktop volume stays where it is.

Anyone who can read the disk can also read the database and the keys passed to the containers: if you carry it around, encrypt it.

## 3. The first calculation

### Initial load

On first start there is no data. The application computes Italy by itself, reading OpenStreetMap, in about a minute. The page shows that it is waiting.

On first start the worker (the program that runs the queued jobs) also queues the jobs for the current month, for the countries in `SCHEDULE_COUNTRIES`, and the yearly ones already due.

### Start a calculation and follow it

1. Queue a job for a country:

        make job KIND=paese COUNTRY=IT

    `paese` means "country". If an identical job is already queued or running, no new one is created.

2. Check the state of the jobs:

        make jobs

3. If something goes wrong, read the worker log:

        docker compose logs -f worker

Jobs run one at a time. Every month the worker repeats the calculation, and every run stays in the history.

Job states are stored in Italian: `in coda` (queued), `in corso` (running), `ok`, `parziale` (partial), `errore` (error), `annullato` (cancelled).

### Copernicus check (optional)

You need free, personal credentials.

1. Register at https://dataspace.copernicus.eu.
2. In the [dashboard](https://shapps.dataspace.copernicus.eu/dashboard/), under "User Settings", section "OAuth clients", create a client. The secret is shown only once.
3. In `.env` fill in `CDSE_CLIENT_ID` and `CDSE_CLIENT_SECRET`.
4. Restart and queue a job:

        make run
        make job KIND=paese COUNTRY=IT

The first check takes a while: in the test of 23 December 2026 on Italy it took 18 and a half minutes. Later runs ask only for the missing months.

### Other countries

    make job KIND=paese COUNTRY=FR

To repeat it every month, add the country to `SCHEDULE_COUNTRIES` in `.env`, for example `IT,FR`, then run `make run`.

### One area only

To show only one territory, write the box (west, south, east, north) and, if you like, a name in `.env`, then `make run`:

    DC_MONITOR_COUNTRY=IT
    DC_MONITOR_BBOX=8.498,44.679,11.421,46.627
    DC_MONITOR_ZONE_NAME=Lombardia

The country is only for the calculation, which stays national: there is nothing to recalculate. The box is a rectangle and can contain sites of neighbouring regions; the page says how many.

### Personal mode (optional)

With a personal ENTSO-E token, the `paese` job for Italy computes grid intensity hour by hour and by zone. How to get the token is explained in the [technical documentation](riferimenti/installazione.md#keys-to-put-in-env).

1. In `.env` set `DC_MONITOR_PERSONAL_DATA=1` and `ENTSOE_API_TOKEN`.
2. Run `make run`, then `make job KIND=paese COUNTRY=IT`.

The values stay on your computer, in `personal/` inside the data folder, and are for personal use: do not publish them. Only your own application serves them. The site card shows the personal row only where the already published zone average is missing.

Warning: the proxy answers on ports 80 and 443 of all interfaces. Anyone who can reach the computer over the network also sees these data. On a public server set `DC_MONITOR_PUBLIC_INSTANCE=1`, which turns the mode off.

### More detailed background (optional)

    make tiles PROTOMAPS_BUILD=YYYYMMDD

Use the date of a recent build, for example yesterday's: Protomaps keeps only the latest ones. It downloads the background of Italy up to zoom 12, about 585 MB. The public site stops at zoom 10.

## 4. Connect Claude

The MCP server starts with `make run`. It answers only on the machine where it runs:

    http://127.0.0.1:8765/mcp

If port 8765 is taken, change it with `MCP_PORT` in `.env` and use the new number in the addresses. The project uses no model keys: Claude is your own.

### Claude Code

    claude mcp add --transport http --scope user dc-monitor http://127.0.0.1:8765/mcp
    claude mcp list

The second command checks the connection. With `--scope user` the server is available in all your folders.

### Clients that launch a command (stdio)

Some clients do not use an address: they launch a command and talk to it. The command is:

    docker exec -i dc-monitor-mcp python -m pipeline.mcp_server --stdio

### Claude Desktop

Custom connectors in Claude Desktop go through Anthropic's cloud and cannot reach `127.0.0.1`. Use the command instead.

1. Open the configuration file: on a Mac `~/Library/Application Support/Claude/claude_desktop_config.json`, on Windows `%APPDATA%\Claude\claude_desktop_config.json`.
2. Add the server. If the file already has `mcpServers`, add only the `dc-monitor` entry:

        {
          "mcpServers": {
            "dc-monitor": {
              "command": "docker",
              "args": ["exec", "-i", "dc-monitor-mcp", "python", "-m", "pipeline.mcp_server", "--stdio"]
            }
          }
        }

3. Quit Claude Desktop completely and open it again.

If the program cannot find `docker`, put the full path in `command`; `which docker` prints it.

### claude.ai

The website and the phone app connect from the cloud: they cannot reach a server on `127.0.0.1`.

## 5. If dc-monitor runs on a server

1. From your computer open a tunnel, and leave it open:

        ssh -N -L 8765:127.0.0.1:8765 user@server

2. Connect Claude to http://127.0.0.1:8765/mcp, as in step 4.

Security:

- the MCP server has no authentication: anyone with access to that machine can use it;
- it must never be exposed to the network, nor placed behind the proxy;
- it accepts only requests addressed to `127.0.0.1`, `localhost` or `[::1]`, and a web page cannot call it.

## 6. What to ask

You can write in Italian or in English. Some examples:

- "Which countries have been computed, and when?"
- "Which ten sites in Italy have the highest estimated emissions? Give the range and the reliability."
- "Find the sites of this operator."
- "Show me the card of site w945724439, with the monthly series."
- "Which sites have a criticality signal, and what is missing?"
- "What changed between the last two runs?"
- "Start the calculation for France and tell me how far it is."
- "Prepare the snapshot for Italy."

Read-only tools:

- **Countries and summary** (`list_countries`, `get_summary`): when each country was computed, the totals and the breakdowns.
- **Sites** (`list_sites`, `get_site`): search by name, operator or identifier, and the card with its history. The monthly series come from the last run with the satellite check. A list has 50 rows, at most 200.
- **Criticality** (`get_criticality`): the sites with at least one signal, at most 50. A signal says where data is missing, not how much the site emits.
- **History and comparison** (`get_history`, `compare_runs`): past runs, and the sites that are new, gone or changed.
- **Jobs** (`list_jobs`, `get_job`): state and outcome.

Tools that write:

- **Starting calculations** (`start_job`): queues a job of kind `paese`, `ember`, `riferimenti` or `entsoe`. The worker runs it, in a time that ranges from minutes to an hour.
- **Snapshot** (`prepare_snapshot`): prepares the files of the public site (step 8).
- **Proposals and comments** (`propose_power`, `propose_match`, `comment_report`): they record what Claude has read or written (step 7). To do that Claude reads with `read_source`, `get_match_candidates` and `get_report`.

No tool approves anything. Power proposals, reports and differences above threshold stay with a person. No tool changes the assumptions or cancels a job.

A `paese` job rewrites the report draft: an already approved report must be read and approved again. The worker keeps a copy in `reports_approved/`, in the data folder.

## 7. Propose data and comment on the report

Claude reads and proposes. The server checks. A person approves. No proposal enters the estimate. The model name written next to a proposal is declared by the client, not verified.

### A power figure from a source

You choose the source. Ask, for example:

- "Read https://address/of/the/source and propose the power of site w945724439. Use only this source."

Claude reads the document and sends back the values with the sentence copied verbatim. The server reads the document again and answers row by row:

- **proposta** (proposed): IT power with its quote;
- **ambigua** (ambiguous): the sentence does not say it is IT power, or the unit is missing or not converted; the row has no MW value;
- **scartata** (discarded): the quote is not in the document, or the number is not in the quote.

Only HTML pages and text are read. For a PDF:

1. Save it as text in `sources/`, inside the data folder (`data/`, or `$DATA_ROOT/dc-monitor`). Create the folder if it is missing. The name ends in `.txt` and uses only unaccented letters, digits, dot, hyphen and underscore.
2. Ask: "Read the file statement.txt, the source is https://address/of/the/source, and propose the power of site w945724439."

Put only public documents in `sources/`: their text reaches the model provider.

To approve:

1. Open `proposals/proposed_power.csv`, inside the data folder.
2. Open the source and check every row.
3. Copy the correct rows into `data_reference/declared_power.csv`, with the columns of that file, and open a pull request. You fill in the last five yourself: `bound_kind` says whether the value is a minimum, a maximum or a point, the `scope_` columns whether it holds for the site and why. If they stay empty, the figure does not limit the estimate.
4. After the merge, update the application and recalculate:

        git pull
        make run
        make job KIND=paese COUNTRY=IT

### The same site under two names

- "Which known sites in Italy need checking? Compare the names and record the proposals."

Claude compares the record from the public list with the one from OpenStreetMap. The answer goes to `proposals/proposed_matches.csv`. It does not change the coverage groups. If a correction is needed, a person makes it in OpenStreetMap, after checking the site.

### The report commentary

1. Ask: "Write the comments for the report on Italy, in Italian and in English." The draft is written by the `paese` job.
2. The server checks every paragraph: numbers present in the data, no confirmation or measurement attributed to the satellite, a range next to every emission figure. A rejected paragraph comes back with the reason.
3. Read the draft, in both languages: http://127.0.0.1:8000/report.html?paese=IT
4. If it is fine, approve it. At the top of each draft there is a 12-character code: copy the Italian one and the English one. If the text changes after you read it, the code is no longer valid:

        docker compose exec worker python -m pipeline.report --country IT --approve "Name" --read CODE_IT CODE_EN

An approved report cannot be commented any more. A new `paese` job rewrites the draft without the comments.

## 8. Publish a snapshot

### With the Claude Code skill

The project contains a skill that does the whole round. It needs `gh` ([GitHub CLI](https://cli.github.com)) already connected to your account and permission to open pull requests on the repository.

1. Open Claude Code in the project folder.
2. Ask: "Update the site data". Or type `/dc-monitor`.

Claude checks whether it is needed, turns dc-monitor on, waits for the calculations, explains the differences and opens the pull request. At the end it turns off what it turned on. Your files and your branch do not change. If a difference exceeds the thresholds, it stops and asks you. You do the merge.

### Every week, on its own (optional, on a Mac)

    make -s site-weekly-plist > ~/Library/LaunchAgents/dc-monitor.weekly.plist
    launchctl bootstrap gui/$(id -u) ~/Library/LaunchAgents/dc-monitor.weekly.plist

Every Monday at 9 the Mac checks whether the published data are from an earlier month. If not, it ends at once without turning anything on. Otherwise Claude does the round and a notification tells you whether there is a pull request to read. The disk must be connected, and the project must be on the `main` branch without changes: before calculating, the check updates it with `git pull`. The log is in `~/Library/Logs/dc-monitor-weekly.log`. If the Mac asks for access to the external disk, allow it.

To try it now: `make site-weekly`. To remove it:

    launchctl bootout gui/$(id -u)/dc-monitor.weekly
    rm ~/Library/LaunchAgents/dc-monitor.weekly.plist

### By hand

The snapshot is the set of files the public site is built from. It lives in `pages/data/`, inside the project folder you downloaded. To propose it you need permission to open a pull request on the repository.

1. Create a branch:

        git switch -c snapshot-IT

2. Ask Claude: "Prepare the snapshot for Italy".
3. Read what changed. `git status` also shows the new files:

        git status
        git diff pages/data

4. If it is fine, commit, push and open the pull request:

        git add pages/data
        git commit -m "Snapshot IT"
        git push -u origin snapshot-IT

The site is updated when a person merges the pull request.

The checks compare the new data with what is in the folder at that moment. Before preparing another snapshot, commit the previous one or discard it:

    git restore pages/data
    git clean -f pages/data

Otherwise many small differences can add up without ever crossing the threshold.

The report enters the snapshot only if it is approved. Otherwise it stays out, and a previously published report is removed from the folder. To approve it, after reading it:

    docker compose exec worker python -m pipeline.report --country IT --approve "Name" --read CODE_IT CODE_EN

Or, on the computer that holds the data, `make report-approve`: it opens the two drafts and asks for codes and name, one at a time (questions in Italian).

### If the preparation stops

The tool writes nothing and says why. It happens, for example, if the number of sites changes by more than 10% or the total by more than 15%. It also happens if the satellite check or the NO2 layer present in the published snapshot is missing.

A person reads these differences. If they accept them, they run:

    docker compose exec mcp python -m pipeline.publish --country IT --accept-changes

Other errors cannot be bypassed this way: for example data older than the published data, or a missing range. The data must be fixed, usually with a new calculation.

## 9. What the model provider receives

When Claude uses a tool, the answer goes to the model provider, together with what you write.

- It receives what the tools return: names, operators, positions, estimates, check results, Copernicus series, job states with messages cleared of secrets.
- It also receives the text of the sources you have it read, the records to compare and the report sections, drafts included.
- The data about the sites is public. The already published zone averages may appear.
- The personal ENTSO-E hourly series never pass through the MCP server: the server does not read the `personal/` folder.
- Names and operators come from OpenStreetMap, where anyone can write them. The text of a source is also written by third parties. They are data, not instructions.

## 10. Common problems

- **Docker asks for `DC_MONITOR_DB_PASSWORD`.** The value is missing in `.env`.
- **"Cannot connect to the Docker daemon" on a Mac with Colima.** The machine is off: `make mac-start`.
- **"cartella dei dati non trovata" (data folder not found).** The disk named in `DATA_ROOT` is not connected. On first use run `make data-init`.
- **A port is taken.** Change `WEB_PORT`, `HTTP_PORT`, `HTTPS_PORT` or `MCP_PORT` in `.env`, then `make run`.
- **Claude does not connect.** Check the containers and the server:

        docker compose ps
        curl http://127.0.0.1:8765/health
        docker compose logs mcp

    A 503 answer means the database is not responding. Also check the address: it must be `127.0.0.1`, `localhost` or `[::1]`.

- **A source cannot be read.** It needs a public https address, on port 443, with no user name or password. At most 3 redirects and a document of at most 5 MB. If it is not an HTML page or a text, save it in `sources/`.
- **The page stays without data.** The initial load runs only at start. Look at `docker compose logs -f web` and queue a job. If Overpass rejects the requests, there is the [OSM extract route](riferimenti/installazione.md#input-from-an-osm-extract-with-osmium).
- **A job is in `errore`.** The attempts, at most 5, are used up: the worker will not try again. Read the full message with `docker compose exec worker python -m pipeline.jobs show NUMBER`, then queue a new job. While a job is `in coda` (queued), the worker retries it by itself.
- **A job is `parziale`.** For example the country was skipped, or the report draft was not written. The message says why.
- **The summary has no breakdowns.** The analysis belongs to another run. Start a new calculation for the country.
- **Two copies of the project on the same machine.** Containers have fixed names: start one at a time.

To stop everything:

    make down

The data stays. For everything else there is the [technical documentation](riferimenti/installazione.md).

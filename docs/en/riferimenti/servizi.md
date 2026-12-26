# Archive, jobs, reports and publishing

The parts that store the data, update them and bring them to the site.

## PostGIS archive and history

With a PostGIS database the pipeline keeps every run instead of overwriting the files (issue #10). The connection string comes only from the environment, in the `DC_MONITOR_DATABASE_URL` variable; without it, everything works on files as before. With Docker Compose the database is already connected, and `make pipeline COUNTRY=IT NATIONAL_MW=609` writes both there and to the files. With a PostGIS of your own:

    export DC_MONITOR_DATABASE_URL=postgresql://USER:PASSWORD@HOST:5432/dcmonitor
    python -m pipeline.run --country IT --national-mw 609                  # writes to the database
    python -m pipeline.run --country IT --national-mw 609 --export-files   # and also sites_IT.geojson and summary_IT.json

The schema is in `db/migrations/`, SQL files applied in order and recorded in `schema_migrations`: a migration already applied is not run again. The tables:

- `run`: one run per country, with assumptions, check rules, sources with their dates and the full summary. Every stored estimate can be reproduced;
- `site`: the OSM site with footprint, centroid, kind, name, operator, first and last run in which it appears. Spatial indexes on footprint and centroid;
- `estimate`: power, energy and emissions with range and reliability, per site and run;
- `verification`: status and outcome of the two satellite checks, per site and run;
- `observation` and `observation_month`: the monthly NDVI and NO2 series read from Copernicus and the months already requested from the service, with the read date. A new run asks only for the missing months (see [Monthly update of the check](verifica.md#monthly-update-of-the-check-and-results-package)). Migration `002_observation_month` replaced `observation_period`, carrying its periods over as months;
- `run_log`: the log of scheduled runs.

The access layer is `pipeline/store.py`, with `asyncpg`, no ORM and always parameterised queries. With the database the API reads sites and summaries from the latest run and adds:

- `/api/countries/{country}/history`: the country total at every run;
- `/api/sites/{id}/history`: a site's estimate with range, reliability and check status at every run;
- `/api/sites?bbox=west,south,east,north`: the sites of each country's latest run inside a box, for the world map. It works without a database too, reading the files.

The map shows the change since the previous run, taken from the database or from the previous sites file: a row in "More figures, sources and data" counts new sites, check status changes and sites gone from OSM; changed sites have a blue ring; a list filter isolates them and the card says what changed. On the first run no site is "new".

The archive tests run against a PostGIS started in a container, never against a remote service: they start only with `DC_MONITOR_TEST_DATABASE_URL`, create a database with a random name and drop it at the end. In continuous integration PostGIS is a service of the test job. Locally, on a Mac with an ARM processor, the official `postgis/postgis` image must be started with `--platform linux/amd64`.

The schema may still change: every change goes through a new migration.

## Worker and job queue (issue #89)

With the database, rounds are scheduled and run by `pipeline/worker.py`: in Docker Compose it is the `worker` service, which replaces `scheduler`. Jobs are kept in a queue in PostGIS (table `job`, migration `004_job`) and one runs at a time: a PostgreSQL advisory lock stops a second worker from working on the same database.

The kinds of job (names as in the code):

- `paese`, every month from day 1 at 3 UTC, one for each country in `SCHEDULE_COUNTRIES`: OpenStreetMap, Copernicus check (by credentials or [results package](verifica.md#monthly-update-of-the-check-and-results-package)), NO2 images (only with credentials), analysis and report draft. The outcome also goes into the `run_log` table and into `run_log.jsonl`, in the data folder;
- `ember`, every year from 1 October: downloads the carbon intensity dataset again; if the new file lacks the expected data, the previous one stays;
- `riferimenti`, every year from 1 October: checks whether `data_reference/regional_ci_IT.csv` (ISPRA factors) and the ENTSO-E means by zone cover the last full year, and says what to update. It changes nothing;
- `entsoe`, every year from 1 October and only in personal mode: computes the means of the last full year and writes them as a proposal in `<data>/proposals/zonal_IT_<year>.json`. If a zone cannot be read, it proposes nothing.

The worker never approves a report and never writes to `data_reference/`: a person checks the proposed means and takes them there, and the ISPRA factors are updated by hand, together with `REGIONAL_CI` in `pipeline/config.py`. Every `paese` job that gets as far as writing the draft replaces the report on the previous data, which must be read and approved again. If it had been approved, the worker first keeps a copy in `<data>/reports_approved/`; the `python -m pipeline.report` command run by hand does not.

If the machine is off on the planned day, the job starts when it is switched on again, as long as the period lasts: the month for `paese`, the year for the yearly jobs. Periods already closed are not recovered. The same period is not scheduled twice, whatever the outcome was.

The states, as the code writes them, are `in coda` (queued), `in corso` (running), `ok`, `parziale` (partial), `errore` (error) and `annullato` (cancelled), with a message and the result. `parziale` means for example a skipped country, or updated data without the report draft. Only an `errore` is retried: up to 5 attempts, waiting 1, 6, 24 and 48 hours. On an orderly stop the running job goes back to the queue and the attempt does not count; only an abrupt interruption counts.

Only one pipeline at a time runs on a country: the site's first load, `make pipeline` and the worker wait for each other.

With Compose running, the queue is used like this:

    make jobs                              # the latest jobs
    make job KIND=paese COUNTRY=IT         # queues a job (KIND: paese, ember, riferimenti, entsoe)

With `DC_MONITOR_DATABASE_URL` set, the module is used directly:

    python -m pipeline.jobs add --kind paese --country IT
    python -m pipeline.jobs list
    python -m pipeline.jobs show 12        # detail, with message and result
    python -m pipeline.jobs cancel 12      # only while still queued

The queue and the pipeline work without any language model: the report draft written by the worker uses only the fixed texts.

Without a database there is still `python -m pipeline.scheduler --countries IT,FR`: one round a month, on the first day at 3 UTC (`SCHEDULE` in `pipeline/config.py`), with the outcome in `data/run_log.jsonl`. With `--once` it does a single round, for example from cron.

## Local MCP server (issue #90)

The `mcp` service in Docker Compose (`pipeline/mcp_server.py`) lets an assistant such as Claude use the project data, through the MCP protocol. It starts with `make run` and answers on `http://127.0.0.1:8765/mcp` (port `MCP_PORT`). Installation, connecting Claude and example questions are in the [guide](https://agentengineering.it/dc-monitor/en/guida/).

- It reads the PostGIS database; from the data folder the files `analysis_XX.json`, `observations_XX.json`, the reports and the documents in `sources/`; the list `data_reference/known_sites.csv`. It never reads `personal/`: what a tool returns reaches the model provider, and only public data may go to the provider.
- The read tools give countries, summaries, sites, critical issues, history, comparison between runs and job states. Every answer about the data says that estimates are not measurements.
- Three read tools serve the proposals: `read_source` (a source chosen by the user), `get_match_candidates` (the known sites to check) and `get_report` (sections and comments of a report).
- Five tools write: `start_job` queues a job for the worker; `prepare_snapshot` prepares the snapshot in `pages/data/` with `pipeline/publish.py`, never accepting differences above threshold; `propose_power` and `propose_match` add rows in `proposals/`; `comment_report` puts the comments into the report draft.
- The data folder is mounted writable. The server writes there only the files `proposals/*.csv` and, for the comments, `report_XX*`.
- `read_source` opens a connection to the given address, within limits: https on port 443 only, no credentials in the address, public IP addresses only, at most 3 redirects, HTML pages and text only.
- No tool approves reports or proposals, accepts differences, changes assumptions or cancels jobs.
- There is no authentication. The port stays bound to 127.0.0.1 and the proxy does not route to it. On a server, use an SSH tunnel.

## Where AI comes in, and where it does not

The rule is that the model proposes and a person approves. A language model can produce a plausible and wrong number, so it decides nothing: the estimation engine in `pipeline/estimate.py` stays deterministic and no value produced by a model enters it without a cited source and a person's approval.

The project calls no model. It has no key and no provider of its own. The model is the one in the MCP client, for example Claude, chosen by whoever uses the application. The pipeline and the worker produce their files without it, and the estimate does not use it.

A proposal goes like this (issue #91):

- a tool passes the client the document, the instructions and the schema of the answer;
- the client sends the proposal back with another tool;
- the server redoes all the checks on the document it holds itself, never on a text passed by the client;
- a person reads the source and approves. No proposal enters the estimate.

The checks are in `pipeline/ai.py` and in the modules that use it:

- every answer must match a schema and quote the document verbatim; outside the schema, or with a quote that is not there, it is discarded;
- for power figures the number must appear in the quote (see [Proposals read by a model](calcolo.md#proposals-read-by-a-model));
- for the report the three checks on numbers, claims and ranges apply (see [Country report](#country-report)).

Every proposal carries its provenance. The model name is the one declared by the client: the server cannot verify it, and the provenance says so. The checks cover what the model sends back, not what it does with other tools: using only the given source is an instruction, not a block.

What reaches the model provider: what the tools return, including the text of the documents read, plus what the user writes. It must be public data only: put only public documents in `sources/`. The text of a document is written by third parties: it is data, not instructions.

Tests use no network. On 24 December 2026 reading and proposing were tried on a real source, the Compass Datacenters page already cited in `declared_power.csv`, first with a script in place of the model, then with Claude Code connected to the server: proposal recorded and report comments accepted in both languages, left as drafts.

## Country report

The report is a per-country document to read, print and cite (issue #23):

    python -m pipeline.report --country IT                      # writes data/report_IT.json, .md and .en.md
    python -m pipeline.report --country IT --approve "Name" --read CODE_IT CODE_EN      # after a person has read it
    make report-approve                                         # the same, one question at a time (in Italian)

The structure is fixed: summary, key figures with range, breakdown, sensitivity to the assumptions, satellite check, limits, sources with licence and read date. Prose and lists, no tables. Every number comes from the fixed texts, built from `summary_XX.json` and `analysis_XX.json`. The percentages in the breakdown all have the same basis as the map: the estimated emissions of the whole country, including the part not attributed to any site, which has its own line.

The pipeline and the worker write the draft with the fixed texts only. You can ask Claude for the commentary, through the MCP server: `get_report` passes it the sections and `comment_report` receives a paragraph for summary, breakdown, sensitivity and limits. The server applies three checks to each paragraph, pure functions in `pipeline/report.py`, and refuses formatting, addresses and sentences that imitate an approval:

- every number in the paragraph must appear in the data provided;
- no sentence attributes to the satellite a confirmation or a measurement of emissions: the forbidden expressions are in `REPORT` in `pipeline/config.py`;
- every emission value has its range in the same sentence.

A paragraph that fails comes back with the reason, and the report keeps the previous text. The model's paragraphs are marked with the model name, declared by the client and not verified, and with the date. `comment_report` refuses an already approved report, or data different from those read. Without comments the report is complete with the fixed texts only, and the numbers are the same. A new `paese` job rewrites the draft, without the comments.

The report starts as a draft. The page `report.html?paese=IT` shows it with the "DRAFT" notice and the API serves it with `X-Robots-Tag: noindex`. It becomes publishable only with `--approve` and the two codes written in the drafts, Italian and English: if the text has changed since it was read, the codes are no longer valid and the approval is refused. The command records who read it and when. The approval holds for that content: a regenerated report goes back to draft. The map links to it in the footer only once approved. The PDF comes from the browser's print, with no new dependencies, and the page loads nothing from other domains. Before publishing a report that names operators, the precautions of issue #8 apply.

## Site on GitHub Pages

The project site is https://agentengineering.it/dc-monitor/ (issue #69). It has two parts, built and published by `.github/workflows/pages.yml` on every push to `main`.

- **Documentation**, built with Zensical (`zensical.toml`, dependency in `requirements-docs.txt`). The wiki pages (issue #110) live in `docs/`, in Italian and English. Snapshot figures and assumptions appear in them as placeholders, with the syntax described in `scripts/wiki.py`, which fills them: a test catches a wrong placeholder, while a value missing from the snapshot becomes "(not available)". The examples about a single site come from `docs/esempio.json`, a fixed, dated extract. These reference pages live in `docs/riferimenti/`. The README, manifesto and data licence are not rewritten: `python -m scripts.build_pages docs` copies them into `build/docs` and points links to other repository files at GitHub.
- **Read-only map**, on the home page and under `/dc-monitor/mappa/`. `python -m scripts.build_pages home` puts the map at the root of the site, after the other two steps, without copying its files. It is the `web/` pages plus the API responses saved as files. `python -m scripts.build_pages map` asks the real API, in memory, for every response on the snapshot data: the figures are the pipeline's, with no second piece of code copying them. The static page carries `<meta name="dc-monitor-static">` and reads the files instead of the API (`web/api.js`). The Content-Security-Policy, which Pages cannot send as a header, sits in a `<meta>`.

The map data is the snapshot in `pages/data/`: sites, summary, analysis, NO2 layer and the Copernicus series behind the site card charts for Italy, with read dates in the summary. The results package is not published ([decision of 23 December 2026](verifica.md#monthly-update-of-the-check-and-results-package)): the script skips it even if it is in the folder. To refresh it, run the pipeline with the check and the NO2 layer, then the command that prepares the snapshot:

    python -m pipeline.run --country IT --national-mw 609 --out /tmp/dc --verify --verify-from 2018-07-01 --verify-to YYYY-MM-01 --no2-layer
    python -m pipeline.publish --country IT --from /tmp/dc --to pages/data

**Exit check (issue #85).** `pipeline/publish.py` is the only passage between whoever computes the data and the site. It copies only from a closed list: sites, summary, analysis, chart series, candidates, the NO2 layer with the images its index cites, and the report approved in both languages. Everything else stays out, including `data/personal/` and the check results package. If a check fails it writes nothing:

- every site and every total has its ordered range, and every site its reliability label;
- summary, analysis and sites come from the same run, and are not older than the published data, including the date of the OpenStreetMap data;
- no file contains the value of a secret present in the environment;
- compared with the published snapshot, sites do not change by more than 10% or the total by more than 15%, and neither the check nor the NO2 layer disappears. Otherwise a person reads the differences and repeats the command with `--accept-changes`. The thresholds are in `PUBLISH` in `pipeline/config.py`.

The command also writes `manifest_IT.json`, with the data date, the code version and the SHA-256 digest of every file, and `history_IT.json`, the history of published snapshots: one entry per publication, not per local run. The API serves it when there is no PostGIS. `python -m pipeline.publish --country IT --check pages/data` checks a snapshot already written, and a test does so on every pull request.

The background is an extract of Italy up to zoom 10 (about 116 MB), cut from the `make tiles` file with `pmtiles extract --maxzoom=10` and published as an asset of the `basemap-20261212-z10` release. The 585 MB file does not fit on Pages. Beyond zoom 10 the map enlarges the same tiles, with less detail.

**No computation in the workflow (issue #86).** The workflow builds the site from the snapshot only: it calls neither Copernicus nor OpenStreetMap, has no secrets and no scheduled run. Before building it checks the snapshot with `--check` and stops if it is not in order: the previous site stays online. The data are updated when a person merges a pull request with a new snapshot. The results package is not published (#72): the site carries the outcomes, the chart series and the NO2 images, with the attribution "Contains modified Copernicus Sentinel data".

The static version has the history of publications, which the card draws from two entries on. The report appears only if a person has approved it, linked from the map footer. A box, in the static version only (issue #87), gives the data date and points to the instructions for installing the full version. The page treats whatever is missing as absent.
